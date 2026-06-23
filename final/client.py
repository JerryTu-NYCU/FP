import socket


def mssg_client(site_ip, port):
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client.connect((site_ip, port))
    name = input("Username: ").strip()
    client.sendall(name.encode('utf-8'))
    resp = client.recv(1024)
    if not resp:
        print("connection terminated")
        client.close()
        return 1
    print(f"response: {resp.decode('utf-8')}\n" if resp.decode('utf-8') != 'OK' else '', end='')
    resp = client.recv(1024)
    if not resp:
        print("connection terminated")
        client.close()
        return 1
    print(f"response: {resp.decode('utf-8')}\n" if resp.decode('utf-8') != 'OK' else '', end='')
    client.sendall(input("Password: ").strip().encode('utf-8'))
    resp = client.recv(1024)
    if not resp:
        print("connection terminated")
        client.close()
        return 1
    print(f"response: {resp.decode('utf-8')}\n" if resp.decode('utf-8') != 'OK' else '', end='')
    resp = client.recv(1024)
    if not resp:
        print("connection terminated")
        client.close()
        return 1
    print(f"response: {resp.decode('utf-8')}\n" if resp.decode('utf-8') != 'OK' else '', end='')
    while True:
        message = input("Which user do you want to talk to?\n").strip()
        client.sendall(message.encode('utf-8'))
        resp = client.recv(1024)
        if not resp:
            print("connection terminated")
            client.close()
            return 1
        if resp.decode('utf-8').strip() != 'OK':
            print("No such user")
            continue
        else:
            break
    
    print(f"You are now talking to {message}")
    while True:
        message = input(name+': ').strip()
        if message == 'EXIT':
            client.close()
            return 0
        if message == '':
            message = 'LiterallyNo!thingIsSE!nt!'
        client.sendall(message.encode('utf-8'))
        resp = client.recv(1024)
        if not resp:
            print("connection terminated")
            client.close()
            return 1
        if resp.decode('utf-8') == '0':
            continue
        else:
            count = int(resp.decode('utf-8'))
            for i in range(count):
                client.sendall(b'next')
                resp = client.recv(1024)
                print(resp.decode('utf-8'))


mssg_client('localhost', 16666)
