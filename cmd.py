import socket
import sys

BOARD = ("192.168.50.2", 5006)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(1.0)

def send(c):
    s.sendto((c + "\n").encode(), BOARD)
    try:
        print(s.recv(256).decode().strip())
    except socket.timeout:
        print("(no reply - is the board running?)")

if len(sys.argv) > 1:
    send(" ".join(sys.argv[1:]))
else:
    print("z4 command shell - type help, quit to exit")
    while True:
        try:
            c = input("z4> ").strip()
        except EOFError:
            break
        if c in ("quit", "exit"):
            break
        if c:
            send(c)
