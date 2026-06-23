import socket
import threading
import hashlib

HOST = 'localhost'
PORT = 16666

USERNAME_LIB = ("user1", "user2", "JerryTu", "user3", "root", "cba")
PASSWD = {"user1": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
          "user2": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
          "user3": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
          "root": "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
          "cba": "fb09fe22f028f9a8d1f7c341d3090d6d221f819e1aa3bec534b6c44784e57bb7",
          "JerryTu": "65e84be33532fb784c48129675f9eff3a682b27168c0ea744b2cf58ee02337c5"}

message_queue = {"user1": [],
                 "user2": [],
                 "user3": [],
                 "root": [],
                 "cba": [],
                 "JerryTu": []}


def stuff(conn, addr):
    global USERNAME_LIB
    global PASSWD
    global message_queue

    name = conn.recv(1024).decode('utf-8').strip()
    if name not in USERNAME_LIB:
        conn.sendall('No such user.'.encode('utf-8'))
        conn.close()
        print(f"disconnected {addr}: No such user.")
        return 1
    conn.sendall('OK'.encode('utf-8'))
    conn.sendall('OK'.encode('utf-8'))
    pw = conn.recv(1024).decode('utf-8').strip()
    if hashlib.sha256(pw.encode('utf-8')).hexdigest() != PASSWD[name]:
        conn.sendall('wrong password'.encode('utf-8'))
        conn.close()
        print(f"Disconnected {name}: incorrect password.")
        return 1
    conn.sendall('OK'.encode('utf-8'))
    conn.sendall('OK'.encode('utf-8'))
    print(f"{name} connected.")

    while True:
        data = conn.recv(1024)  # receives data
        # handle disconnection
        if not data:
            print(f"{name} disconnected.")
            break
        if data.decode('utf-8').strip() not in USERNAME_LIB:
            conn.sendall(b'who')
        else:
            conn.sendall(b'OK')
            break
    
    talkto = data.decode('utf-8').strip() # who are we talking to
    
    while True:
        data = conn.recv(1024)
        if not data:
            print(f"{name} disconnected.")
            break
        if data.decode('utf-8').strip() != 'LiterallyNo!thingIsSE!nt!':
            message_queue[talkto].append((name, data.decode('utf-8')))
        print(
            f"{name} to {talkto}: queue length is {len(message_queue[talkto])}")
        if len(message_queue[name]) != 0:
            conn.sendall(f"{len(message_queue[name])}".encode('utf-8'))
            for i in message_queue[name]:
                conn.recv(1024)
                conn.sendall(f'{i[0]}: {i[1]}'.encode("utf-8"))
            message_queue[name].clear()
        else:
            conn.sendall(f"{0}".encode('utf-8'))


server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

server.bind((HOST, PORT))

server.listen(6)
print(f"Server is listening on port {PORT}...")


while True:
    conn, addr = server.accept()
    print(f"Connected by {addr}")

    # 5. Handle the communication
    threading.Thread(target=stuff, args=(conn, addr)).start()

conn.close()
server.close()
