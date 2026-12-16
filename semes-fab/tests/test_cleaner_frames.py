"""6차시 제공 테스트: specs/B_cleaner.md의 예시 프레임으로 인코딩·디코딩을 검증합니다.

drivers/cleaner_protocol.py에 아래 함수를 만들면 이 테스트가 통과해야 합니다.
    encode_frame(cmd: int, data: bytes = b"") -> bytes
    decode_frame(frame: bytes) -> (cmd, data)      # 잘못된 프레임은 ProtocolError

실행(프로젝트 루트에서):  python -m pytest tests/test_cleaner_frames.py -q
이 파일의 기대값은 수정하지 마세요.
"""
import pytest

proto = pytest.importorskip("drivers.cleaner_protocol",
                            reason="drivers/cleaner_protocol.py를 아직 만들지 않았습니다")
from drivers.base import ProtocolError  # noqa: E402

H = bytes.fromhex


@pytest.mark.parametrize("cmd, data, frame", [
    (0x10, b"", "02 01 10 11 03"),
    (0x11, b"", "02 01 11 10 03"),
    (0x12, b"", "02 01 12 13 03"),
    (0x90, b"\x00", "02 02 90 00 92 03"),
    (0x91, H("00FD03F5"), "02 05 91 00 FD 03 F5 9F 03"),
])
def test_예시_프레임을_인코딩한다(cmd, data, frame):
    assert proto.encode_frame(cmd, data) == H(frame)


@pytest.mark.parametrize("frame, cmd, data", [
    ("02 02 90 01 93 03", 0x90, b"\x01"),
    ("02 05 91 00 FD 03 F5 9F 03", 0x91, H("00FD03F5")),
    ("02 03 92 00 00 91 03", 0x92, b"\x00\x00"),
    ("02 02 EE 01 ED 03", 0xEE, b"\x01"),
])
def test_예시_프레임을_디코딩한다(frame, cmd, data):
    assert proto.decode_frame(H(frame)) == (cmd, data)


def test_인코딩_디코딩_왕복():
    for cmd, data in [(0x10, b""), (0x91, b"\x01\x02\x03\x04"), (0x92, b"\xb2\x01")]:
        assert proto.decode_frame(proto.encode_frame(cmd, data)) == (cmd, data)


@pytest.mark.parametrize("bad", [
    "02 02 90 00 93 03",        # 체크섬 틀림
    "02 03 90 00 92 03",        # LEN 틀림
    "02 02 90 00 92 04",        # ETX 틀림
    "03 02 90 00 92 03",        # STX 틀림
    "02 02",                    # 너무 짧음
])
def test_잘못된_프레임은_ProtocolError(bad):
    with pytest.raises(ProtocolError):
        proto.decode_frame(H(bad))
