import socket
import ssl
import threading
import hashlib

HOST = 'localhost'
PORT = 16666
CERTFILE = 'server.crt'
KEYFILE  = 'server.key'

USERNAME_LIB = ("user1", "user2", "JerryTu", "user3", "root", "cba")
PASSWD = {
    "user1":   "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
    "user2":   "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
    "user3":   "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
    "root":    "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
    "cba":     "fb09fe22f028f9a8d1f7c341d3090d6d221f819e1aa3bec534b6c44784e57bb7",
    "JerryTu": "65e84be33532fb784c48129675f9eff3a682b27168c0ea744b2cf58ee02337c5",
}

# Per-user inbox: list of "Sender: text" strings.
# A lock guards all mutations to avoid races between threads.
queue_lock   = threading.Lock()
message_queue = {u: [] for u in USERNAME_LIB}


def send(conn: ssl.SSLSocket, text: str) -> None:
    """Length-prefix framing: 4-byte big-endian length + payload."""
    data = text.encode('utf-8')
    conn.sendall(len(data).to_bytes(4, 'big') + data)


def recv(conn: ssl.SSLSocket) -> str | None:
    """Read one length-prefixed message; return None on disconnect."""
    header = _recvn(conn, 4)
    if header is None:
        return None
    length = int.from_bytes(header, 'big')
    body = _recvn(conn, length)
    return body.decode('utf-8') if body is not None else None


def _recvn(conn: ssl.SSLSocket, n: int) -> bytes | None:
    """Read exactly n bytes, or return None if the connection closes."""
    buf = b''
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def handle_client(conn: ssl.SSLSocket, addr):
    # ── Authentication ────────────────────────────────────────────────
    name = recv(conn)
    if name is None:
        conn.close()
        return

    if name not in USERNAME_LIB:
        send(conn, 'ERR:No such user.')
        conn.close()
        print(f"Rejected {addr}: unknown user '{name}'")
        return
    send(conn, 'OK')

    pw = recv(conn)
    if pw is None:
        conn.close()
        return

    if hashlib.sha256(pw.encode('utf-8')).hexdigest() != PASSWD[name]:
        send(conn, 'ERR:Wrong password.')
        conn.close()
        print(f"Rejected {name}: wrong password")
        return
    send(conn, 'OK')
    print(f"{name} logged in from {addr}")

    # ── Choose conversation partner ───────────────────────────────────
    talkto = None
    while True:
        target = recv(conn)
        if target is None:
            print(f"{name} disconnected during target selection.")
            conn.close()
            return
        if target not in USERNAME_LIB:
            send(conn, 'ERR:No such user.')
        else:
            send(conn, 'OK')
            talkto = target
            break

    print(f"{name} is talking to {talkto}")

    # ── Message loop ──────────────────────────────────────────────────
    while True:
        data = recv(conn)
        if data is None:
            print(f"{name} disconnected.")
            break

        # Queue the inbound message for the recipient (unless it's the
        # empty-poll sentinel).
        if data != '\x00POLL\x00':
            with queue_lock:
                message_queue[talkto].append(f"{name}: {data}")
            print(f"  {name} → {talkto}: {data!r}")

        # Deliver any messages waiting for this user.
        with queue_lock:
            pending = list(message_queue[name])
            message_queue[name].clear()

        # Reply: number of messages, then each one.
        send(conn, str(len(pending)))
        for msg in pending:
            send(conn, msg)

    conn.close()


# ── TLS context ───────────────────────────────────────────────────────────────
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(certfile=CERTFILE, keyfile=KEYFILE)

raw_server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
raw_server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
raw_server.bind((HOST, PORT))
raw_server.listen(16)
print(f"TLS server listening on {HOST}:{PORT} …")

server = ctx.wrap_socket(raw_server, server_side=True)

try:
    while True:
        conn, addr = server.accept()
        print(f"Connection from {addr}")
        threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
except KeyboardInterrupt:
    print("\nShutting down.")
finally:
    server.close()
