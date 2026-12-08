# mytftp - Python TFTP Client

소켓 API와 파이썬으로 구현한 TFTP(RFC 1350) 클라이언트입니다.
TFTP 서버(tftpd-hpa)와 통신하여 파일을 다운로드(get)하거나 업로드(put)합니다.

## 기능

- 파일 다운로드 (`get`) / 업로드 (`put`)
- 서버 주소를 IP 주소 또는 도메인네임으로 지정
- `-p` 옵션으로 서버 포트 지정 (기본값 69)
- 타임아웃과 재전송 (1초 대기, 최대 5번 재전송)
  - RRQ, WRQ에 서버 응답이 없으면 요청을 다시 보내고, 5번 실패하면 오류 출력
  - 전송 중 DATA/ACK가 사라지면 마지막 메시지 재전송
- 오류 처리
  - `File not found`: 서버에 없는 파일을 get 할 때, 없는 로컬 파일을 put 할 때
  - `File already exists`: 같은 이름의 로컬 파일이 있을 때 get, 서버에 이미 있는 파일을 put 할 때
  - 그 밖에 서버가 보낸 ERROR 메시지 출력

## 실행 환경

- Python 3
- 추가 라이브러리 없음 (표준 라이브러리 `socket`, `argparse`, `struct`, `os`, `sys`만 사용)

## 사용법

```
$ mytftp host [-p port] [get|put] filename
```

실행 권한을 주고 이름을 `mytftp`로 쓰려면:

```
$ chmod 755 mytftp.py
$ cp mytftp.py mytftp
```

### 예시

```
$ ./mytftp 203.250.133.88 get tftp.conf
$ ./mytftp 203.250.133.88 put tftp.txt
$ ./mytftp genie.pcu.ac.kr -p 9988 put tftp.txt
```

### 실행 결과 예시

```
$ ./mytftp 203.250.133.88 get tftp.conf
Download completed: tftp.conf

$ ./mytftp 203.250.133.88 get nofile.txt
Error 1: File not found.
```

## 동작 원리

- **다운로드**: RRQ 전송 → DATA(블록 1) 수신 → ACK 1 전송 → ... → 512바이트보다 작은 DATA를 받으면 종료
- **업로드**: WRQ 전송 → ACK 0 수신 → DATA(블록 1) 전송 → ACK 1 수신 → ... → 512바이트보다 작은 DATA의 ACK를 받으면 종료
- 서버는 첫 응답부터 새 포트(TID)를 사용하므로, 이후 메시지는 그 주소로 주고받습니다.
- 전송 모드는 `octet`(바이너리)을 사용하여 파일 내용을 그대로 전송합니다.


- test_server.py: 연습용 TFTP 서버 (88 서버 없이 내 컴퓨터에서 테스트할 때 사용)
