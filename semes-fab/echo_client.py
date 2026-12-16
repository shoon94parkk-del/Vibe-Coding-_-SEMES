import socket

HOST = "127.0.0.1"
PORT = 5000


def main():
    with socket.create_connection((HOST, PORT)) as client:
        client.sendall("hello".encode("utf-8"))
        client.shutdown(socket.SHUT_WR)

        chunks = []
        while True:
            data = client.recv(4096)
            if not data:
                break
            chunks.append(data)

        response = b"".join(chunks).decode("utf-8")
        print(response)


if __name__ == "__main__":
    main()