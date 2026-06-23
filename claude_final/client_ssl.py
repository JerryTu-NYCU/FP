"""
Messaging client with TLS and non-blocking I/O.

Architecture
------------
- Main thread      : handles login/setup (sequential is fine here).
- Receiver thread  : sits in a blocking recv() loop; prints incoming
                     messages immediately, regardless of whether the
                     user is mid-sentence.
- Input thread     : reads lines from stdin and puts them on an
                     outbound queue.
- Sender thread    : drains the outbound queue, sends each line, and
                     requests delivery of any pending inbound messages
                     by sending the poll sentinel when idle.

This means a message arriving while you are typing will appear above
your current prompt line, and your in-progress text is preserved.
"""

import ssl
import socket
import sys
import threading
import queue
import time

SERVER_HOST = 'localhost'
SERVER_PORT = 16666
CA_CERT     = 'server.crt'          # self-signed cert acts as its own CA

POLL_INTERVAL = 0.5                  # seconds between idle polls
POLL_SENTINEL = '\x00POLL\x00'       # server ignores this as a message body


# ── Framing helpers ───────────────────────────────────────────────────────────

def send(conn: ssl.SSLSocket, text: str) -> None:
    data = text.encode('utf-8')
    conn.sendall(len(data).to_bytes(4, 'big') + data)


def recv(conn: ssl.SSLSocket) -> str | None:
    header = _recvn(conn, 4)
    if header is None:
        return None
    length = int.from_bytes(header, 'big')
    body = _recvn(conn, length)
    return body.decode('utf-8') if body is not None else None


def _recvn(conn: ssl.SSLSocket, n: int) -> bytes | None:
    buf = b''
    while len(buf) < n:
        try:
            chunk = conn.recv(n - len(buf))
        except OSError:
            return None
        if not chunk:
            return None
        buf += chunk
    return buf


# ── Terminal helpers ──────────────────────────────────────────────────────────

_input_lock = threading.Lock()   # serialise writes so prints don't interleave

def print_incoming(line: str) -> None:
    """Print a received message without clobbering the input prompt."""
    with _input_lock:
        # Move to a fresh line in case the user has typed a partial message.
        sys.stdout.write('\r' + ' ' * 80 + '\r')
        print(line)
        sys.stdout.flush()


# ── Authentication (sequential, called from main thread) ─────────────────────

def login(conn: ssl.SSLSocket) -> str | None:
    """Returns the username on success, None on failure."""
    name = input("Username: ").strip()
    send(conn, name)
    resp = recv(conn)
    if resp is None or resp.startswith('ERR:'):
        print(resp or "Connection closed.")
        return None

    pw = input("Password: ").strip()
    send(conn, pw)
    resp = recv(conn)
    if resp is None or resp.startswith('ERR:'):
        print(resp or "Connection closed.")
        return None

    return name


def choose_partner(conn: ssl.SSLSocket) -> str | None:
    """Returns the chosen username on success, None on connection loss."""
    while True:
        target = input("Talk to which user? ").strip()
        send(conn, target)
        resp = recv(conn)
        if resp is None:
            print("Connection closed.")
            return None
        if resp.startswith('ERR:'):
            print(resp[4:])
        else:
            return target


# ── Background threads ────────────────────────────────────────────────────────

def receiver_thread(conn: ssl.SSLSocket, stop: threading.Event) -> None:
    """
    Reads server replies: an integer N, then N message strings.
    Prints each message as soon as it arrives.
    """
    while not stop.is_set():
        count_str = recv(conn)
        if count_str is None:
            if not stop.is_set():
                print_incoming("\n[Server closed the connection]")
                stop.set()
            return
        try:
            count = int(count_str)
        except ValueError:
            continue
        for _ in range(count):
            msg = recv(conn)
            if msg is None:
                stop.set()
                return
            print_incoming(msg)


def input_thread(out_q: queue.Queue, stop: threading.Event,
                 username: str) -> None:
    """
    Reads lines from stdin and puts them onto out_q.
    Terminates when the user types EXIT or the stop event fires.
    """
    while not stop.is_set():
        try:
            line = input(f"{username}: ")
        except EOFError:
            stop.set()
            out_q.put(None)
            return
        if line.strip().upper() == 'EXIT':
            stop.set()
            out_q.put(None)
            return
        out_q.put(line.strip())


def sender_thread(conn: ssl.SSLSocket, out_q: queue.Queue,
                  stop: threading.Event) -> None:
    """
    Drains out_q and sends each message.  When idle, sends a poll
    sentinel every POLL_INTERVAL seconds so incoming messages are
    delivered promptly even if the user is not typing.
    """
    while not stop.is_set():
        try:
            msg = out_q.get(timeout=POLL_INTERVAL)
        except queue.Empty:
            # No outbound message — send a poll to collect any inbound ones.
            try:
                send(conn, POLL_SENTINEL)
            except OSError:
                stop.set()
            continue

        if msg is None:          # EXIT sentinel from input_thread
            break

        try:
            send(conn, msg if msg else POLL_SENTINEL)
        except OSError:
            stop.set()
            break


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(CA_CERT)
    # server_hostname must match the CN / SAN in the certificate
    ctx.check_hostname = True
    ctx.verify_mode    = ssl.CERT_REQUIRED

    raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    conn = ctx.wrap_socket(raw, server_hostname=SERVER_HOST)

    try:
        conn.connect((SERVER_HOST, SERVER_PORT))
    except Exception as e:
        print(f"Could not connect: {e}")
        sys.exit(1)

    print(f"Connected to {SERVER_HOST}:{SERVER_PORT} over TLS "
          f"({conn.version()})\n")

    # ── Login ──────────────────────────────────────────────────────────
    username = login(conn)
    if username is None:
        conn.close()
        sys.exit(1)

    partner = choose_partner(conn)
    if partner is None:
        conn.close()
        sys.exit(1)

    print(f"\nYou are now talking to {partner}. Type EXIT to quit.\n")

    # ── Start background threads ───────────────────────────────────────
    stop    = threading.Event()
    out_q   = queue.Queue()

    t_recv  = threading.Thread(target=receiver_thread,
                               args=(conn, stop), daemon=True)
    t_input = threading.Thread(target=input_thread,
                               args=(out_q, stop, username), daemon=True)
    t_send  = threading.Thread(target=sender_thread,
                               args=(conn, out_q, stop), daemon=True)

    t_recv.start()
    t_send.start()
    t_input.start()

    # Wait until any thread signals done.
    stop.wait()

    # Give threads a moment to finish their current recv/send.
    t_recv.join(timeout=2)
    t_send.join(timeout=2)

    conn.close()
    print("\nDisconnected.")


if __name__ == '__main__':
    main()
