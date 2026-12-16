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
