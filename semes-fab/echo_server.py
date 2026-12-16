"""실습 1-1/1-2: 시각을 붙이고 한 연결에서 LF 명령 여러 개를 처리."""

from datetime import datetime
import socket

HOST = "127.0.0.1"
PORT = 5000


def serve_client(conn):
    conn.settimeout(5.0)
    buffer = b""
    while True:
        chunk = conn.recv(4096)
        if not chunk:
            return
        buffer += chunk
        if len(buffer) > 65536:
            raise ValueError("메시지가 너무 깁니다.")
        while b"\n" in buffer:
            line, _end, buffer = buffer.partition(b"\n")
            message = line.rstrip(b"\r").decode("utf-8")
            received_at = datetime.now().strftime("%H:%M:%S")
            response = f"[{received_at}] {message.upper()}\n"
            conn.sendall(response.encode("utf-8"))
            if message.lower() == "bye":
                return


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            server.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((HOST, PORT))
        server.listen()
        print(f"Server listening on {HOST}:{PORT}", flush=True)
        while True:
            conn, _address = server.accept()
            with conn:
                try:
                    serve_client(conn)
                except (OSError, UnicodeError, ValueError) as exc:
                    print(f"클라이언트 오류: {exc}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n에코 서버 종료.")
