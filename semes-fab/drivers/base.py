"""공통 드라이버 인터페이스.

모든 장비 드라이버는 EquipmentDriver를 상속하고 connect / read_status / close를 구현합니다.
read_status()의 반환 형식은 specs/STATUS_FORMAT.md를 따릅니다.
"""
from abc import ABC, abstractmethod


class DriverError(Exception):
    """드라이버 공통 예외"""


class ConnectionLost(DriverError):
    """연결 실패, 연결 끊김, 응답 시간 초과"""


class ProtocolError(DriverError):
    """응답 형식·체크섬 오류"""


class DeviceError(DriverError):
    """장비가 보낸 오류 응답"""


class EquipmentDriver(ABC):
    def __init__(self, equipment: str, host: str, port: int):
        self.equipment, self.host, self.port = equipment, host, port

    @abstractmethod
    def connect(self) -> None:
        """장비에 연결한다. 실패하면 ConnectionLost."""

    @abstractmethod
    def read_status(self) -> dict:
        """공통 상태 형식(dict)을 반환한다."""

    @abstractmethod
    def close(self) -> None:
        """연결을 닫는다. 이미 닫혀 있어도 오류 없이 끝난다."""

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *exc):
        self.close()
