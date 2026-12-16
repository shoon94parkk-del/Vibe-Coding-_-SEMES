import socket

HOST = "127.0.0.1"
PORT = 5000


def main():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind((HOST, PORT))
        server.listen()
        print(f"Server listening on {HOST}:{PORT}", flush=True)

        while True:
            conn, addr = server.accept()
            with conn:
                try:
                    chunks = []
                    while True:
                        data = conn.recv(4096)
                        if not data:
                            break
                        chunks.append(data)

                    message = b"".join(chunks).decode("utf-8")
                    response = message.upper()
                    conn.sendall(response.encode("utf-8"))
                    print(f"{addr}: {message} -> {response}")
                except (OSError, UnicodeError) as exc:
                    print(f"Client error: {exc}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nServer stopped.")