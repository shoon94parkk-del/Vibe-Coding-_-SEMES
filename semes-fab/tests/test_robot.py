"""Corrected legacy behavior, JSON framing and safe motion commands."""
import json
import socket

import pytest

from drivers.base import ConnectionLost, DeviceError, ProtocolError
from drivers.robot import RobotDriver


class FakeSocket:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = b""
        self.closed = False
        self.timeouts = []

    def settimeout(self, timeout):
        self.timeouts.append(timeout)

    def sendall(self, data):
        self.sent += data

    def recv(self, size):
        item = self.chunks.pop(0) if self.chunks else b""
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed = True


def response(state="IDLE", position="LP1", alarm=None, **fields):
    values = {"ok": True, "state": state, "position": position,
              "wafer": False, "alarm": alarm}
    values.update(fields)
    return (json.dumps(values, ensure_ascii=False) + "\n").encode("utf-8")


def sent_commands(sock):
    return [json.loads(line) for line in sock.sent.decode("utf-8").splitlines()]


def test_default_timeout_is_one_second():
    driver = RobotDriver()
    assert driver.timeout == driver.connection.timeout == 1.0


def test_moving_is_mapped_to_run_with_robot_details():
    sock = FakeSocket([response("MOVING", moving_to="PM1")])
    driver = RobotDriver(sock=sock)
    assert driver.read_status() == {
        "equipment": "ROBOT-01", "state": "RUN", "temp": None, "pressure": None,
        "alarm_code": None, "alarm_text": None,
        "detail": "position=LP1 wafer=N moving_to=PM1",
    }
    assert sent_commands(sock) == [{"cmd": "status"}]


def test_alarm_is_cleared_when_the_device_returns_to_normal():
    alarm = {"code": "R201", "text": "Gripper vacuum fail"}
    sock = FakeSocket([response("ALARM", alarm=alarm) + response()])
    driver = RobotDriver(sock=sock)
    assert driver.read_status()["alarm_code"] == "R201"
    recovered = driver.read_status()
    assert recovered["state"] == "IDLE"
    assert recovered["alarm_code"] is None and recovered["alarm_text"] is None
    assert driver.last_alarm is None


def test_fragmented_json_and_split_utf8_are_reassembled_until_lf():
    alarm = {"code": "R201", "text": "가상 알람"}
    data = response("ALARM", alarm=alarm)
    split = data.index("가".encode("utf-8")) + 1
    sock = FakeSocket([data[:7], data[7:split], data[split:-1], data[-1:]])
    assert RobotDriver(sock=sock).read_status()["alarm_text"] == "가상 알람"


@pytest.mark.parametrize("error", ["BUSY", "ALARM", "BAD_POSITION", "SIMULATED"])
def test_device_error_names_are_preserved(error):
    sock = FakeSocket([(json.dumps({"ok": False, "error": error}) + "\n").encode()])
    driver = RobotDriver(sock=sock)
    with pytest.raises(DeviceError, match=error):
        driver.move("PM1")
    assert driver.sock is sock


@pytest.mark.parametrize("data", [
    b"not json\n", b"\xff\n", b"[]\n", b'{"ok": 1}\n',
    b'{"ok": false}\n', b'{"ok": true}\n',
    response(state="RUN"), response(wafer=1), response(position="UNKNOWN"),
])
def test_invalid_json_or_status_fields_are_protocol_errors(data):
    sock = FakeSocket([data])
    driver = RobotDriver(sock=sock)
    with pytest.raises(ProtocolError):
        driver.read_status()
    assert driver.sock is None and sock.closed


@pytest.mark.parametrize("chunks", [[b'{"ok":true', b""], [socket.timeout("late")]])
def test_eof_and_timeout_close_the_connection(chunks):
    sock = FakeSocket(chunks)
    driver = RobotDriver(sock=sock)
    with pytest.raises(ConnectionLost):
        driver.read_status()
    assert driver.sock is None and sock.closed


def test_move_is_not_replayed_after_lost_reply_and_next_status_reconnects():
    old = FakeSocket([b""])
    fresh = FakeSocket([response(position="PM1")])
    opened = []

    def connect(address, timeout):
        opened.append(address)
        return fresh

    driver = RobotDriver(sock=old, connect_fn=connect)
    with pytest.raises(ConnectionLost):
        driver.move("PM1")
    assert sent_commands(old) == [{"cmd": "move", "to": "PM1"}] and opened == []
    assert driver.read_status()["state"] == "IDLE"
    assert sent_commands(fresh) == [{"cmd": "status"}]
    assert opened == [("127.0.0.1", 5003)]


def test_move_and_wait_waits_for_idle_at_the_requested_destination():
    now = [0.0]
    waits = []

    def sleep(delay):
        waits.append(delay)
        now[0] += delay

    sock = FakeSocket([
        b'{"ok":true}\n', response("MOVING", moving_to="PM1"),
        response(position="PM1"),
    ])
    driver = RobotDriver(sock=sock, sleep_fn=sleep, clock_fn=lambda: now[0])
    assert driver.move_and_wait("PM1")["position"] == "PM1"
    assert waits == [0.2]
    assert sent_commands(sock) == [
        {"cmd": "move", "to": "PM1"}, {"cmd": "status"}, {"cmd": "status"},
    ]


def test_wait_stops_when_alarm_is_reported():
    alarm = {"code": "R201", "text": "Gripper vacuum fail"}
    driver = RobotDriver(sock=FakeSocket([response("ALARM", alarm=alarm)]))
    with pytest.raises(DeviceError, match="ALARM"):
        driver.wait_until_idle()


def test_motion_deadline_is_enforced_without_sleeping_in_the_test():
    now = [0.0]

    def sleep(delay):
        now[0] += delay

    sock = FakeSocket([response("MOVING"), response("MOVING")])
    driver = RobotDriver(sock=sock, sleep_fn=sleep, clock_fn=lambda: now[0])
    with pytest.raises(ConnectionLost, match="motion deadline"):
        driver.wait_until_idle(timeout=0.4, poll_interval=0.2)
    assert now[0] == pytest.approx(0.4)
    assert sock.closed and driver.sock is None


def test_move_rejects_invalid_station_before_sending():
    sock = FakeSocket([])
    with pytest.raises(DeviceError, match="BAD_POSITION"):
        RobotDriver(sock=sock).move("WRONG")
    assert sock.sent == b""


def test_reset_uses_one_json_command_and_requires_ok():
    sock = FakeSocket([b'{"ok":true}\n'])
    assert RobotDriver(sock=sock).reset_alarm() is True
    assert sent_commands(sock) == [{"cmd": "reset"}]


def test_motion_deadline_includes_new_connection_and_response():
    now = [0.0]
    connect_timeouts = []

    class SlowReply(FakeSocket):
        def recv(self, size):
            now[0] += 0.1
            return super().recv(size)

    sock = SlowReply([response()])

    def connect(address, timeout):
        connect_timeouts.append(timeout)
        now[0] += 0.15
        return sock

    driver = RobotDriver(connect_fn=connect, clock_fn=lambda: now[0])
    with pytest.raises(ConnectionLost, match="motion deadline"):
        driver.wait_until_idle(timeout=0.2)
    assert connect_timeouts == pytest.approx([0.2])
    assert sock.timeouts[-1] == pytest.approx(0.05)
    assert sock.closed and driver.sock is None


def test_motion_deadline_limits_connection_retry_backoff():
    now = [0.0]
    attempts, waits = [], []
    sock = FakeSocket([response()])

    def connect(address, timeout):
        attempts.append(timeout)
        if len(attempts) == 1:
            raise ConnectionRefusedError("offline")
        return sock

    def sleep(delay):
        waits.append(delay)
        now[0] += delay

    driver = RobotDriver(
        connect_fn=connect, sleep_fn=sleep, clock_fn=lambda: now[0],
    )
    with pytest.raises(ConnectionLost, match="motion deadline"):
        driver.wait_until_idle(timeout=0.2)
    assert attempts == pytest.approx([0.2])
    assert waits == pytest.approx([0.2])
    assert now[0] == pytest.approx(0.2)
    assert sock.sent == b"" and driver.sock is None


def test_motion_deadline_rejects_a_connection_returned_too_late():
    now = [0.0]
    sock = FakeSocket([response()])

    def late_connect(address, timeout):
        now[0] += 0.25
        return sock

    driver = RobotDriver(connect_fn=late_connect, clock_fn=lambda: now[0])
    with pytest.raises(ConnectionLost, match="motion deadline"):
        driver.wait_until_idle(timeout=0.2)
    assert sock.sent == b""
    assert sock.closed and driver.sock is None


def test_motion_deadline_is_checked_after_status_processing(monkeypatch):
    now = [0.0]
    sock = FakeSocket([])
    driver = RobotDriver(sock=sock, clock_fn=lambda: now[0])

    def slow_status(*, deadline=None):
        now[0] += 0.25
        return {"state": "IDLE", "position": "LP1", "wafer": False, "alarm": None}

    monkeypatch.setattr(driver, "get_status", slow_status)
    with pytest.raises(ConnectionLost, match="motion deadline"):
        driver.wait_until_idle(timeout=0.2)
    assert sock.closed and driver.sock is None
