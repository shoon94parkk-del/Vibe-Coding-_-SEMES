"""7차시: 칠러 드라이버를 가짜 소켓으로 테스트합니다.

꼭 넣을 경우: 정상 응답, ERR 응답, 나눠 도착, 타임아웃, 연결 끊김
실행(프로젝트 루트에서):  python -m pytest tests/test_chiller.py -q
"""
import socket

import pytest

from drivers.base import ConnectionLost, DeviceError, ProtocolError


class FakeSocket:
    """recv()가 chunks를 하나씩 돌려준다. 예외 객체를 넣으면 그 예외를 발생시킨다."""

    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = b""

    def sendall(self, data):
        self.sent += data

    def recv(self, n):
        if not self.chunks:
            return b""
        item = self.chunks.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        pass


# 예시 (5차시 드라이버가 ChillerDriver(sock=...)로 가짜 소켓을 받을 수 있어야 합니다)
# from drivers.chiller import ChillerDriver
#
# def test_응답이_나눠_도착해도_온도를_읽는다():
#     drv = ChillerDriver(sock=FakeSocket([b"TEMP,1", b"8.5\r\n"]))
#     assert drv.read_temp() == 18.5
#     assert drv.sock.sent == b"TEMP?\r\n"


from drivers.chiller import ChillerDriver


def test_normal_status_uses_one_connection_and_three_ordered_commands():
    sock = FakeSocket([b"TEMP,18.5\r\nSTATE,RUN\r\nALARM,NONE\r\n"])
    driver = ChillerDriver(sock=sock)
    assert driver.read_status() == {
        "equipment": "CHILLER-01", "state": "RUN", "temp": 18.5,
        "pressure": None, "alarm_code": None, "alarm_text": None, "detail": "",
    }
    assert sock.sent == b"TEMP?\r\nSTATE?\r\nALARM?\r\n"


def test_alarm_description_keeps_embedded_commas():
    driver = ChillerDriver(sock=FakeSocket([
        b"TEMP,21.5\r\nSTATE,ALARM\r\nALARM,C102,Pump stopped, check valve\r\n"
    ]))
    status = driver.read_status()
    assert status["state"] == "ALARM"
    assert status["alarm_code"] == "C102"
    assert status["alarm_text"] == "Pump stopped, check valve"


def test_err_is_a_device_error():
    with pytest.raises(DeviceError, match="SIMULATED"):
        ChillerDriver(sock=FakeSocket([b"ERR,SIMULATED\r\n"])).read_temp()


def test_split_temperature_and_split_crlf_are_reassembled():
    sock = FakeSocket([b"TEMP,1", b"8.5\r", b"\n"])
    driver = ChillerDriver(sock=sock)
    assert driver.read_temp() == 18.5
    assert driver.sock.sent == b"TEMP?\r\n"


def test_timeout_discards_the_connection():
    driver = ChillerDriver(sock=FakeSocket([socket.timeout("late")]))
    with pytest.raises(ConnectionLost):
        driver.read_temp()
    assert driver.sock is None


def test_incomplete_response_then_eof_discards_the_connection():
    driver = ChillerDriver(sock=FakeSocket([b"TEMP,18.5", b""]))
    with pytest.raises(ConnectionLost):
        driver.read_temp()
    assert driver.sock is None


@pytest.mark.parametrize("response", [
    b"WRONG,18.5\r\n", b"TEMP,abc\r\n", b"TEMP,nan\r\n",
    b"TEMP,inf\r\n", b"TEMP,18.5,extra\r\n", b"TEMP,\xff\r\n",
])
def test_invalid_temperature_responses_are_protocol_errors(response):
    driver = ChillerDriver(sock=FakeSocket([response]))
    with pytest.raises(ProtocolError):
        driver.read_temp()
    assert driver.sock is None


def test_id_matches_the_expected_chiller():
    sock = FakeSocket([b"ID,CHILLER-01\r\n"])
    assert ChillerDriver(sock=sock).read_id() == "CHILLER-01"
    assert sock.sent == b"ID?\r\n"
    with pytest.raises(ProtocolError):
        ChillerDriver(sock=FakeSocket([b"ID,ROBOT-01\r\n"])).read_id()


def test_id_error_mode_raises_device_error():
    with pytest.raises(DeviceError):
        ChillerDriver(sock=FakeSocket([b"ERR,SIMULATED\r\n"])).read_id()


def test_reset_requires_ok():
    sock = FakeSocket([b"OK\r\n"])
    assert ChillerDriver(sock=sock).reset_alarm() is True
    assert sock.sent == b"RESET\r\n"
    with pytest.raises(DeviceError):
        ChillerDriver(sock=FakeSocket([b"NO\r\n"])).reset_alarm()


def test_reset_is_not_replayed_after_timeout():
    broken = FakeSocket([socket.timeout("unknown RESET outcome")])
    fresh = FakeSocket([b"TEMP,18.0\r\n"])
    calls = []

    def connect(address, timeout):
        calls.append(address)
        return fresh

    driver = ChillerDriver(sock=broken, connect_fn=connect)
    with pytest.raises(ConnectionLost):
        driver.reset_alarm()
    assert broken.sent == b"RESET\r\n" and calls == []
    assert driver.read_temp() == 18.0
    assert fresh.sent == b"TEMP?\r\n" and len(calls) == 1


def test_next_request_reconnects_without_old_partial_temperature():
    broken = FakeSocket([b"TEMP,99", b""])
    fresh = FakeSocket([b"TEMP,18.5\r\n"])
    calls = []

    def connect(address, timeout):
        calls.append((address, timeout))
        return fresh

    driver = ChillerDriver(sock=broken, connect_fn=connect)
    with pytest.raises(ConnectionLost):
        driver.read_temp()
    assert driver.read_temp() == 18.5
    assert calls == [(("127.0.0.1", 5001), 1.0)]


@pytest.mark.parametrize("value", ["18", "18.50", "1.85e1", " 18.5", "18.5 ", "18_0.5"])
def test_concurrent_temperature_contract_requires_one_decimal_place(value):
    driver = ChillerDriver(sock=FakeSocket([(f"TEMP,{value}\r\n").encode("ascii")]))
    with pytest.raises(ProtocolError):
        driver.read_temp()
    assert driver.sock is None


@pytest.mark.parametrize("value, expected", [("+18.5", 18.5), ("-0.5", -0.5)])
def test_concurrent_temperature_contract_allows_a_sign(value, expected):
    driver = ChillerDriver(sock=FakeSocket([(f"TEMP,{value}\r\n").encode("ascii")]))
    assert driver.read_temp() == expected


def test_concurrent_chiller_state_contract_rejects_idle():
    driver = ChillerDriver(sock=FakeSocket([b"STATE,IDLE\r\n"]))
    with pytest.raises(ProtocolError):
        driver.read_state()
    assert driver.sock is None


@pytest.mark.parametrize("method, response", [
    ("read_temp", b"TEMP,18.5\t\r\n"),
    ("read_alarm", b"ALARM,C101,level\x00low\r\n"),
    ("read_alarm", b"ALARM,C101,level\x7flow\r\n"),
])
def test_concurrent_ascii_contract_rejects_control_characters(method, response):
    driver = ChillerDriver(sock=FakeSocket([response]))
    with pytest.raises(ProtocolError):
        getattr(driver, method)()
    assert driver.sock is None


@pytest.mark.parametrize("bad_prefix", [b"TEMP,18.5\n", b"TEMP,\r18.5"])
def test_concurrent_crlf_contract_rejects_malformed_termination_immediately(bad_prefix):
    later = b"TEMP,18.5\r\n"
    sock = FakeSocket([bad_prefix, later])
    driver = ChillerDriver(sock=sock)
    with pytest.raises(ProtocolError):
        driver.read_temp()
    assert sock.chunks == [later], "malformed CR/LF must be rejected before another recv"
    assert driver.sock is None


@pytest.mark.parametrize("response", [
    b"ALARM, C101,text\r\n", b"ALARM,C101 ,text\r\n",
    b"ALARM,C 101,text\r\n", b"ALARM,   ,text\r\n",
    b"ALARM,C101,   \r\n",
])
def test_concurrent_alarm_contract_rejects_code_whitespace_and_blank_description(response):
    driver = ChillerDriver(sock=FakeSocket([response]))
    with pytest.raises(ProtocolError):
        driver.read_alarm()
    assert driver.sock is None


def test_concurrent_chiller_line_limit_is_4096_payload_bytes():
    prefix = b"ALARM,C101,"
    line = prefix + b"x" * (4097 - len(prefix))
    driver = ChillerDriver(sock=FakeSocket([line + b"\r\n"]))
    with pytest.raises(ProtocolError, match="too long"):
        driver.read_alarm()
    assert driver.sock is None


def test_concurrent_line_boundary_accepts_a_split_crlf():
    prefix = b"ALARM,C101,"
    description = b"x" * (4096 - len(prefix))
    driver = ChillerDriver(sock=FakeSocket([prefix + description + b"\r", b"\n"]))
    assert driver.read_alarm() == ("C101", description.decode("ascii"))


def test_concurrent_injected_socket_failure_never_falls_back_to_real_network(monkeypatch):
    from drivers import connection

    opened = []
    fresh = FakeSocket([b"TEMP,18.5\r\n"])

    def unexpected_connect(address, timeout):
        opened.append(address)
        return fresh

    monkeypatch.setattr(connection.socket, "create_connection", unexpected_connect)
    driver = ChillerDriver(sock=FakeSocket([b""]))
    with pytest.raises(ConnectionLost):
        driver.read_temp()
    with pytest.raises(ConnectionLost):
        driver.read_temp()
    assert opened == [] and driver.sock is None
