"""Characterization: intentionally record the UNMODIFIED legacy behavior.

These assertions describe existing defects as well as the transfer call flow.
The corrected behavior is tested separately in test_robot.py.
"""
import json

import pytest

from drivers import robot_legacy
from drivers.robot_legacy import LegacyRobotClient, RobotCommandError


class FakeSocket:
    def __init__(self, chunks=()):
        self.chunks = list(chunks)
        self.sent = b""
        self.timeout = None
        self.address = None
        self.closed = False

    def settimeout(self, timeout):
        self.timeout = timeout

    def connect(self, address):
        self.address = address

    def sendall(self, data):
        self.sent += data

    def recv(self, size):
        return self.chunks.pop(0) if self.chunks else b""

    def close(self):
        self.closed = True


def status(state="IDLE", alarm=None, position="LP1"):
    return (json.dumps({"ok": True, "state": state, "position": position,
                        "wafer": False, "alarm": alarm}) + "\n").encode()


def test_legacy_uses_three_thousand_seconds_not_three_seconds(monkeypatch):
    sock = FakeSocket()
    monkeypatch.setattr(robot_legacy.socket, "socket", lambda *args: sock)
    client = LegacyRobotClient()
    client.connect()
    assert sock.timeout == 3000
    assert sock.address == ("127.0.0.1", 5003)
    client.close()


def test_legacy_single_recv_cannot_parse_fragmented_json():
    client = LegacyRobotClient()
    payload = status()
    client.sock = FakeSocket([payload[:8], payload[8:]])
    with pytest.raises(json.JSONDecodeError):
        client.get_status()
    assert len(client.sock.chunks) == 1


def test_legacy_keeps_alarm_after_device_reports_recovery():
    alarm = {"code": "R201", "text": "Gripper vacuum fail"}
    client = LegacyRobotClient()
    client.sock = FakeSocket([status("ALARM", alarm), status()])
    assert client.get_status()["alarm"] == alarm
    recovered = client.get_status()
    assert recovered["state"] == "ALARM" and recovered["alarm"] == alarm


def test_legacy_close_failure_retains_the_socket_reference():
    class CloseFails(FakeSocket):
        def close(self):
            raise OSError("close failed")

    client = LegacyRobotClient()
    sock = CloseFails()
    client.sock = sock
    with pytest.raises(OSError):
        client.close()
    assert client.sock is sock and client.is_connected()


def test_legacy_eof_still_claims_to_be_connected():
    client = LegacyRobotClient()
    sock = FakeSocket([b""])
    client.sock = sock
    with pytest.raises(ConnectionError):
        client.get_status()
    assert client.sock is sock and client.is_connected()


def test_legacy_transfer_visits_source_only_when_needed(monkeypatch):
    client = LegacyRobotClient()
    replies = iter([{"position": "LL"}, {"position": "PM2", "state": "IDLE"}])
    moves = []
    monkeypatch.setattr(client, "get_status", lambda: next(replies))
    monkeypatch.setattr(client, "move_and_wait", moves.append)
    assert client.transfer("LP1", "PM2")["position"] == "PM2"
    assert moves == ["LP1", "PM2"]
    assert client.history[-1][1:] == ("transfer", "LP1->PM2")


def test_legacy_false_ok_increments_error_counter():
    client = LegacyRobotClient()
    client.sock = FakeSocket([b'{"ok": false, "error": "BUSY"}\n'])
    with pytest.raises(RobotCommandError, match="BUSY"):
        client.move("PM1")
    assert client.error_count == 1
