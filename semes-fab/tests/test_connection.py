"""Connection failures, request deadlines and replay protection without TCP."""
import socket
import threading

import pytest

from drivers.base import ConnectionLost, ProtocolError
from drivers.connection import ConnectionManager


class FakeSocket:
    def __init__(self, chunks=(), on_recv=None):
        self.chunks = list(chunks)
        self.sent = []
        self.timeouts = []
        self.closed = False
        self.on_recv = on_recv

    def settimeout(self, value):
        self.timeouts.append(value)

    def sendall(self, data):
        self.sent.append(data)

    def recv(self, size):
        if self.on_recv:
            self.on_recv()
        item = self.chunks.pop(0) if self.chunks else b""
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed = True


def test_second_connection_attempt_succeeds_without_real_sleep():
    attempts, waits = [], []
    ready = FakeSocket()

    def connect(address, timeout):
        attempts.append((address, timeout))
        if len(attempts) == 1:
            raise ConnectionRefusedError("not yet")
        return ready

    manager = ConnectionManager("127.0.0.1", 5003, connect_fn=connect, sleep_fn=waits.append)
    assert manager.connect() is ready
    assert manager.connect() is ready
    assert attempts == [(("127.0.0.1", 5003), 1.0)] * 2
    assert waits == [1.0]
    assert manager.connect_count == 2


def test_initial_attempt_plus_three_retries_waits_one_two_four_seconds():
    attempts, waits = [], []

    def refused(address, timeout):
        attempts.append(address)
        raise OSError("offline")

    manager = ConnectionManager("host", 5003, connect_fn=refused, sleep_fn=waits.append)
    with pytest.raises(ConnectionLost):
        manager.connect()
    assert len(attempts) == 4
    assert waits == [1.0, 2.0, 4.0]
    assert manager.sock is None


def test_lost_request_is_not_replayed_and_next_request_reconnects():
    broken = FakeSocket([b"part", b""])
    fresh = FakeSocket([b"fresh\n"])
    opened = []

    def connect(address, timeout):
        opened.append(address)
        return fresh

    manager = ConnectionManager("host", 5003, sock=broken, connect_fn=connect)
    with pytest.raises(ConnectionLost):
        manager.request_line(b"MOVE\n")
    assert broken.closed and manager.sock is None
    assert broken.sent == [b"MOVE\n"] and opened == []
    assert manager.request_line(b"STATUS\n") == b"fresh"
    assert fresh.sent == [b"STATUS\n"] and len(opened) == 1


def test_deadline_is_total_not_restarted_for_each_received_chunk():
    now = [0.0]

    def advance():
        now[0] += 0.6

    sock = FakeSocket([b"slow", b"\n"], on_recv=advance)
    manager = ConnectionManager("host", 5003, sock=sock, clock_fn=lambda: now[0])
    with pytest.raises(ConnectionLost, match="deadline"):
        manager.request_line(b"STATUS\n")
    assert sock.closed and manager.sock is None
    assert sock.timeouts == pytest.approx([1.0, 1.0, 0.4])


def test_coalesced_lines_are_preserved_between_requests():
    sock = FakeSocket([b"one\r", b"\ntwo\r\n"])
    manager = ConnectionManager("host", 5001, sock=sock)
    assert manager.request_line(b"A\r\n", b"\r\n") == b"one"
    assert manager.request_line(b"B\r\n", b"\r\n") == b"two"
    assert sock.sent == [b"A\r\n", b"B\r\n"]
    assert sock.chunks == []


def test_socket_timeout_is_normalized_and_discards_the_socket():
    sock = FakeSocket([socket.timeout("late")])
    manager = ConnectionManager("host", 5003, sock=sock)
    with pytest.raises(ConnectionLost):
        manager.request_line(b"status\n")
    assert sock.closed and manager.sock is None


def test_close_is_idempotent_even_if_socket_close_raises():
    class Unclosable(FakeSocket):
        def close(self):
            self.closed = True
            raise OSError("already closed")

    sock = Unclosable()
    manager = ConnectionManager("host", 5003, sock=sock)
    manager.close()
    manager.close()
    assert manager.sock is None and sock.closed


def test_stop_event_cancels_backoff_before_another_connection_attempt():
    event = threading.Event()
    attempts, waits = [], []

    def refused(address, timeout):
        attempts.append(address)
        raise OSError("offline")

    def stop_instead_of_sleep(delay):
        waits.append(delay)
        event.set()

    manager = ConnectionManager(
        "host", 5003, connect_fn=refused, sleep_fn=stop_instead_of_sleep,
        stop_event=event,
    )
    with pytest.raises(ConnectionLost, match="shutdown"):
        manager.connect()
    assert len(attempts) == 1 and waits == [1.0]


def test_oversized_unterminated_response_is_a_protocol_error():
    sock = FakeSocket([b"12345"])
    manager = ConnectionManager("host", 5001, sock=sock)
    with pytest.raises(ProtocolError):
        manager.request_line(b"TEMP?\r\n", b"\r\n", max_bytes=4)
    assert manager.sock is None and sock.closed


def test_concurrent_maximum_line_allows_only_a_partial_crlf_suffix():
    sock = FakeSocket([b"1234\r", b"\n"])
    manager = ConnectionManager("host", 5001, sock=sock)
    assert manager.request_line(b"TEMP?\r\n", b"\r\n", max_bytes=4) == b"1234"


@pytest.mark.parametrize("name", ["ChillerDriver", "CleanerDriver", "RobotDriver"])
def test_concurrent_injected_socket_guard_applies_to_all_drivers(name, monkeypatch):
    from drivers import connection
    from drivers.chiller import ChillerDriver
    from drivers.cleaner import CleanerDriver
    from drivers.robot import RobotDriver

    opened = []

    def unexpected_connect(address, timeout):
        opened.append(address)
        return FakeSocket()

    monkeypatch.setattr(connection.socket, "create_connection", unexpected_connect)
    classes = {cls.__name__: cls for cls in (ChillerDriver, CleanerDriver, RobotDriver)}
    driver = classes[name](sock=FakeSocket())
    driver.close()
    with pytest.raises(ConnectionLost):
        driver.connect()
    assert opened == [] and driver.sock is None
