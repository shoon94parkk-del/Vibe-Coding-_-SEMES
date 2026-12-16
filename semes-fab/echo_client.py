"""에코 서버에 같은 연결로 hello, temp?, bye를 보낸다."""

import socket
import sys

HOST = "127.0.0.1"
PORT = 5000
COMMANDS = ("hello", "temp?", "bye")


def receive_line(client, buffer):
    while b"\n" not in buffer:
        chunk = client.recv(4096)
        if not chunk:
            raise ConnectionError("응답 줄이 끝나기 전에 연결이 끊겼습니다.")
        buffer += chunk
    line, _end, remaining = buffer.partition(b"\n")
    return line.rstrip(b"\r").decode("utf-8"), remaining


def main():
    try:
        with socket.create_connection((HOST, PORT), timeout=5.0) as client:
            buffer = b""
            for command in COMMANDS:
                client.sendall((command + "\n").encode("utf-8"))
                response, buffer = receive_line(client, buffer)
                print(response, flush=True)
        return 0
    except (OSError, UnicodeError) as exc:
        print(f"통신 오류: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
