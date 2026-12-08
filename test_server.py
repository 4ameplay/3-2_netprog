#!/usr/bin/python3
# 내 컴퓨터에서 mytftp.py를 시험해보기 위한 간단한 TFTP 서버 (과제 제출용 아님)
# 이 파일 옆에 tftp_root 폴더를 만들고, 그 폴더를 서버 폴더로 사용한다.
import socket
import struct
import os
import threading

PORT = 6969
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tftp_root')
os.makedirs(ROOT, exist_ok=True)

def send_error(sock, addr, code, msg):
    sock.sendto(struct.pack('>HH', 5, code) + msg.encode() + b'\0', addr)

def session(message, addr):
    opcode = struct.unpack('>H', message[:2])[0]
    filename = message[2:].split(b'\0')[0].decode()
    path = os.path.join(ROOT, os.path.basename(filename))
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)   # 새 포트(TID)
    sock.bind(('127.0.0.1', 0))
    sock.settimeout(1.0)

    if opcode == 1:   # RRQ (다운로드 요청)
        print('RRQ', filename)
        if not os.path.exists(path):
            send_error(sock, addr, 1, 'File not found')
            return
        data = open(path, 'rb').read()
        block = 1
        i = 0
        while True:
            chunk = data[i:i + 512]
            for _ in range(5):
                sock.sendto(struct.pack('>HH', 3, block) + chunk, addr)
                try:
                    ack, _ = sock.recvfrom(100)
                    if struct.unpack('>HH', ack[:4]) == (4, block):
                        break
                except socket.timeout:
                    pass
            if len(chunk) < 512:
                break
            block += 1
            i += 512

    elif opcode == 2:   # WRQ (업로드 요청)
        print('WRQ', filename)
        if os.path.exists(path):
            send_error(sock, addr, 6, 'File already exists')
            return
        received = b''
        expected = 1
        sock.sendto(struct.pack('>HH', 4, 0), addr)
        while True:
            try:
                msg, _ = sock.recvfrom(516)
            except socket.timeout:
                print('upload timeout')
                return
            block = struct.unpack('>H', msg[2:4])[0]
            sock.sendto(struct.pack('>HH', 4, block), addr)
            if block == expected:
                received += msg[4:]
                expected += 1
                if len(msg) - 4 < 512:
                    open(path, 'wb').write(received)
                    return

server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
server.bind(('127.0.0.1', PORT))
print('Test TFTP server running on port', PORT)
print('Server folder:', ROOT)
while True:
    message, addr = server.recvfrom(600)
    threading.Thread(target=session, args=(message, addr), daemon=True).start()
