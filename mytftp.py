#!/usr/bin/python3
# TFTP 클라이언트 (RFC 1350)
# 사용법: $ mytftp host [-p port] [get|put] filename

import socket
import argparse
import os
import sys
from struct import pack

DEFAULT_PORT = 69
BLOCK_SIZE = 512
TRANSFER_MODE = 'octet'      # 파일을 바이트 그대로 전송
TIME_OUT = 1.0               # 응답 대기 시간(초)
MAX_TRY = 5                  # 최대 재전송 횟수

OPCODE = {'RRQ': 1, 'WRQ': 2, 'DATA': 3, 'ACK': 4, 'ERROR': 5}
ERROR_CODE = {
    0: "Not defined, see error message (if any).",
    1: "File not found.",
    2: "Access violation.",
    3: "Disk full or allocation exceeded.",
    4: "Illegal TFTP operation.",
    5: "Unknown transfer ID.",
    6: "File already exists.",
    7: "No such user."
}


##################################################
# 메시지 만들기 / 보내기
##################################################
def send_request(sock, address, opcode, filename):
    # RRQ/WRQ: opcode(2) | filename | 0 | mode | 0
    format = f'>h{len(filename)}sB{len(TRANSFER_MODE)}sB'
    message = pack(format, opcode, bytes(filename, 'utf-8'), 0,
                   bytes(TRANSFER_MODE, 'utf-8'), 0)
    sock.sendto(message, address)


def send_ack(sock, address, block_number):
    # ACK: opcode(2) | block number(2)
    message = pack('>hH', OPCODE['ACK'], block_number)
    sock.sendto(message, address)


def send_data(sock, address, block_number, data):
    # DATA: opcode(2) | block number(2) | data(0~512)
    message = pack('>hH', OPCODE['DATA'], block_number) + data
    sock.sendto(message, address)


def get_opcode(message):
    return int.from_bytes(message[:2], 'big')


def get_block_number(message):
    return int.from_bytes(message[2:4], 'big')


def print_error(message):
    error_code = int.from_bytes(message[2:4], 'big')
    error_msg = message[4:-1].decode(errors='ignore')
    print(f'Error {error_code}: {ERROR_CODE.get(error_code, error_msg)}')


##################################################
# 메시지 받기 (타임아웃이 나면 마지막 메시지를 다시 보냄)
##################################################
def receive_message(sock, resend):
    trials = 0
    while True:
        try:
            return sock.recvfrom(516)
        except socket.timeout:
            trials += 1
            if trials > MAX_TRY:
                print(f'Error: No response from server after {MAX_TRY} tries.')
                return None, None
            print('timeout, retransmit')
            resend()


##################################################
# 파일 다운로드
##################################################
def do_download(server_address, filename):
    # 같은 이름의 파일이 이미 있으면 덮어쓰지 않음
    if os.path.exists(filename):
        print(f'Error 6: {ERROR_CODE[6]} ({filename})')
        return

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(TIME_OUT)

    # 다운로드 세션 시작: RRQ 전송
    send_request(sock, server_address, OPCODE['RRQ'], filename)

    file = None
    expected_block = 1
    last_ack = 0
    server_tid = None      # 서버가 새로 만든 포트 주소

    # 재전송 함수: 아직 데이터를 못 받았으면 RRQ, 받았으면 마지막 ACK
    def resend():
        if server_tid is None:
            send_request(sock, server_address, OPCODE['RRQ'], filename)
        else:
            send_ack(sock, server_tid, last_ack)

    while True:
        message, address = receive_message(sock, resend)
        if message is None:              # 서버 응답 없음
            break
        if server_tid is None:
            server_tid = address         # 첫 응답의 주소로 이후 통신
        elif address != server_tid:      # 다른 곳에서 온 메시지는 무시
            continue

        opcode = get_opcode(message)

        if opcode == OPCODE['DATA']:
            block_number = get_block_number(message)
            if block_number == expected_block:
                if file is None:         # 첫 DATA를 받았을 때 파일 생성
                    file = open(filename, 'wb')
                data = message[4:]
                file.write(data)
                send_ack(sock, server_tid, block_number)
                last_ack = block_number
                expected_block = (block_number + 1) % 65536
                if len(data) < BLOCK_SIZE:   # 마지막 블록
                    print(f'Download completed: {filename}')
                    break
            else:                        # 중복 블록이면 이전 ACK 재전송
                send_ack(sock, server_tid, last_ack)

        elif opcode == OPCODE['ERROR']:  # File not found 등
            print_error(message)
            break

        else:
            print(f'Error: unexpected message type: {opcode}')
            break

    if file:
        file.close()
    sock.close()


##################################################
# 파일 업로드
##################################################
def do_upload(server_address, filename):
    # 보낼 파일이 없으면 오류
    if not os.path.exists(filename):
        print(f'Error 1: {ERROR_CODE[1]} ({filename})')
        return

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(TIME_OUT)

    # 업로드 세션 시작: WRQ 전송 후 ACK 0 대기
    send_request(sock, server_address, OPCODE['WRQ'], filename)

    def resend_wrq():
        send_request(sock, server_address, OPCODE['WRQ'], filename)

    message, server_tid = receive_message(sock, resend_wrq)
    if message is None:
        sock.close()
        return
    opcode = get_opcode(message)
    if opcode == OPCODE['ERROR']:        # File already exists 등
        print_error(message)
        sock.close()
        return
    if opcode != OPCODE['ACK'] or get_block_number(message) != 0:
        print(f'Error: unexpected message type: {opcode}')
        sock.close()
        return

    file = open(filename, 'rb')
    block_number = 1

    while True:
        data = file.read(BLOCK_SIZE)
        send_data(sock, server_tid, block_number, data)

        def resend_data():
            send_data(sock, server_tid, block_number, data)

        # 이 블록의 ACK를 받을 때까지 기다림
        while True:
            message, address = receive_message(sock, resend_data)
            if message is None or address == server_tid:
                break
        if message is None:
            break

        opcode = get_opcode(message)
        if opcode == OPCODE['ACK'] and get_block_number(message) == block_number:
            if len(data) < BLOCK_SIZE:   # 마지막 블록까지 전송 완료
                print(f'Upload completed: {filename}')
                break
            block_number = (block_number + 1) % 65536
        elif opcode == OPCODE['ERROR']:
            print_error(message)
            break
        else:
            print(f'Error: unexpected message type: {opcode}')
            break

    file.close()
    sock.close()


#################################################
# 메인
#################################################
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='TFTP client program')
    parser.add_argument(dest="host", help="Server IP address or domain name", type=str)
    parser.add_argument(dest="operation", help="get or put a file", type=str)
    parser.add_argument(dest="filename", help="name of file to transfer", type=str)
    parser.add_argument("-p", "--port", dest="port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()

    # 도메인네임이면 IP 주소로 변환
    try:
        server_ip = socket.gethostbyname(args.host)
    except socket.gaierror:
        print(f'Error: unknown host {args.host}')
        sys.exit(1)

    server_address = (server_ip, args.port)

    if args.operation == 'get':
        do_download(server_address, args.filename)
    elif args.operation == 'put':
        do_upload(server_address, args.filename)
    else:
        print('Error: operation must be get or put')
        sys.exit(1)

    sys.exit(0)
