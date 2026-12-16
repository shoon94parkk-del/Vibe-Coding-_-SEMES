"""Query the chiller simulator over one persistent TCP connection."""

import socket
import sys


HOST = "127.0.0.1"
PORT = 5001
COMMANDS = ("TEMP?", "STATE?", "ALARM?")
SOCKET_TIMEOUT = 5.0  # Timeout for connecting and each socket operation.
LINE_END = b"\r\n"


def receive_line(client, buffer):
    """Read one complete CRLF-terminated response and retain any extra bytes."""
    while LINE_END not in buffer:
        chunk = client.recv(4096)
        if not chunk:
            raise ConnectionError("응답의 CRLF를 받기 전에 연결이 종료되었습니다.")
        buffer += chunk

    line, _separator, remaining = buffer.partition(LINE_END)
    return line.decode("ascii"), remaining


def main():
    try:
        with socket.create_connection((HOST, PORT), timeout=SOCKET_TIMEOUT) as client:
            buffer = b""
            for command in COMMANDS:
                client.sendall(command.encode("ascii") + LINE_END)
                response, buffer = receive_line(client, buffer)
                print(response, flush=True)
        return 0
    except (OSError, UnicodeError) as exc:
        print(f"통신 오류: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
