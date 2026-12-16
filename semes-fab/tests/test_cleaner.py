"""6-2: normal, one-byte fragments, noise, device and transport failures."""
import socket

import pytest

from drivers.base import ConnectionLost, DeviceError, ProtocolError
from drivers.cleaner import CleanerDriver
from drivers.cleaner_protocol import FrameBuffer, decode_frame, encode_frame


class FakeSocket:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = b""
        self.closed = False

    def sendall(self, data):
        self.sent += data

    def recv(self, size):
        item = self.chunks.pop(0) if self.chunks else b""
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed = True


def normal_reply():
    return (encode_frame(0x90, b"\x01")
            + encode_frame(0x91, bytes.fromhex("00FD03F5"))
            + encode_frame(0x92, b"\x00\x00"))


def test_normal_and_coalesced_frames_produce_the_common_status():
    sock = FakeSocket([normal_reply()])
    status = CleanerDriver(sock=sock).read_status()
    assert status == {
        "equipment": "CLEANER-01", "state": "RUN", "temp": 25.3,
        "pressure": 101.3, "alarm_code": None, "alarm_text": None, "detail": "",
    }
    assert sock.sent == encode_frame(0x10) + encode_frame(0x11) + encode_frame(0x12)


def test_one_byte_chunks_are_reassembled_even_when_data_contains_etx():
    sock = FakeSocket([bytes((byte,)) for byte in normal_reply()])
    status = CleanerDriver(sock=sock).read_status()
    assert (status["temp"], status["pressure"]) == (25.3, 101.3)


def test_noise_before_stx_is_skipped():
    sock = FakeSocket([b"\x99noise\x00", normal_reply()])
    assert CleanerDriver(sock=sock).read_status()["state"] == "RUN"


def test_valid_ee_frame_is_a_device_error_not_a_protocol_error():
    driver = CleanerDriver(sock=FakeSocket([encode_frame(0xEE, b"\x03")]))
    with pytest.raises(DeviceError, match="0x03"):
        driver.read_status()


def test_b201_alarm_and_low_pressure_are_decoded():
    driver = CleanerDriver(sock=FakeSocket([
        encode_frame(0x90, b"\x02")
        + encode_frame(0x91, bytes.fromhex("00FE0352"))
        + encode_frame(0x92, bytes.fromhex("B201"))
    ]))
    status = driver.read_status()
    assert status["state"] == "ALARM"
    assert status["pressure"] == 85.0
    assert status["alarm_code"] == "B201"
    assert status["alarm_text"] == "Nozzle pressure low"


@pytest.mark.parametrize("frame", [
    bytes.fromhex("02 02 90 01 92 03"),  # bad checksum
    bytes.fromhex("02 02 90 01 93 04"),  # bad ETX
    bytes.fromhex("02 00"),             # impossible LEN
    encode_frame(0x91, b"\x01"),        # wrong response command
    encode_frame(0x90, b"\x01\x02"),   # wrong payload size
    encode_frame(0x90, b"\x07"),        # unknown state
])
def test_malformed_responses_are_protocol_errors_and_close_the_socket(frame):
    sock = FakeSocket([frame])
    driver = CleanerDriver(sock=sock)
    with pytest.raises(ProtocolError):
        driver.read_status()
    assert driver.sock is None and sock.closed


@pytest.mark.parametrize("chunks", [[b"\x02\x02\x90", b""], [socket.timeout("late")]])
def test_eof_and_timeout_are_connection_lost(chunks):
    sock = FakeSocket(chunks)
    driver = CleanerDriver(sock=sock)
    with pytest.raises(ConnectionLost):
        driver.read_status()
    assert driver.sock is None and sock.closed


def test_frame_buffer_keeps_later_frames_and_discards_only_leading_noise():
    frames = FrameBuffer()
    first, second = encode_frame(0x90, b"\x01"), encode_frame(0x92, b"\xb2\x01")
    frames.feed(b"noise" + first[:2])
    assert frames.pop_frame() is None
    frames.feed(first[2:] + second)
    assert decode_frame(frames.pop_frame()) == (0x90, b"\x01")
    assert decode_frame(frames.pop_frame()) == (0x92, b"\xb2\x01")
    assert frames.pop_frame() is None


def test_reconnect_discards_incomplete_old_frame():
    broken = FakeSocket([b"\x02\x02\x90", b""])
    fresh = FakeSocket([normal_reply()])
    driver = CleanerDriver(sock=broken, connect_fn=lambda *args, **kw: fresh)
    with pytest.raises(ConnectionLost):
        driver.read_status()
    assert driver.read_status()["state"] == "RUN"
    assert fresh.sent == encode_frame(0x10) + encode_frame(0x11) + encode_frame(0x12)
