"""칠러 CHILLER-01 드라이버: TCP / ASCII / CRLF.

프로젝트 루트(semes-fab)에서 실행:
    python -m drivers.chiller

sock을 넣으면 이미 연결된 소켓으로 취급한다. 가짜 소켓에는
sendall(), recv(), close()만 있어도 된다. 한 인스턴스는 순차 호출한다.
"""

import math
import re
import socket
import sys
import time

from .base import (
    ConnectionLost,
    DeviceError,
    DriverError,
    EquipmentDriver,
    ProtocolError,
)


class ChillerDriver(EquipmentDriver):
    """TEMP?, STATE?, ALARM?를 공통 상태 형식으로 변환한다."""

    _MAX_LINE_BYTES = 4096

    def __init__(self, host: str, port: int, timeout: float = 1.0, sock=None):
        super().__init__("CHILLER-01", host, port)
        try:
            self.timeout = float(timeout)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ProtocolError("timeout은 양의 유한한 초 단위 숫자여야 합니다.") from exc
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ProtocolError("timeout은 양의 유한한 초 단위 숫자여야 합니다.")
        self.sock = sock
        self._injected_socket = sock is not None
        self._buffer = bytearray()

    def connect(self) -> None:
        """연결을 재사용한다. 주입한 소켓으로는 실제 접속을 시도하지 않는다."""
        if self.sock is not None:
            return
        if self._injected_socket:
            raise ConnectionLost("주입한 소켓이 닫혔습니다. 새 드라이버를 생성하세요.")
        try:
            self.sock = socket.create_connection(
                (self.host, self.port), timeout=self.timeout
            )
        except OSError as exc:
            raise ConnectionLost(
                f"{self.host}:{self.port} 연결 실패: {exc}"
            ) from exc

    def close(self) -> None:
        """소켓과 수신 버퍼를 정리한다. 여러 번 호출해도 안전하다."""
        sock, self.sock = self.sock, None
        self._buffer.clear()
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _set_remaining_timeout(self, deadline: float) -> None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise socket.timeout("명령의 전체 응답 대기 시간이 초과되었습니다.")
        # 7차시 FakeSocket에는 settimeout()이 없다.
        settimeout = getattr(self.sock, "settimeout", None)
        if callable(settimeout):
            settimeout(remaining)

    def _read_line(self, deadline: float) -> str:
        while True:
            self._set_remaining_timeout(deadline)
            end = self._buffer.find(b"\r\n")
            if end >= 0:
                if end > self._MAX_LINE_BYTES:
                    raise ProtocolError("응답 한 줄이 4096바이트를 초과했습니다.")
                line = bytes(self._buffer[:end])
                del self._buffer[: end + 2]
                if any(value < 32 or value > 126 for value in line):
                    raise ProtocolError("응답은 제어 문자가 없는 ASCII여야 합니다.")
                return line.decode("ascii")

            if b"\n" in self._buffer or b"\r" in self._buffer[:-1]:
                raise ProtocolError("응답 줄 끝은 CRLF여야 합니다.")
            # CRLF 중 CR만 도착한 경우 한 바이트를 더 허용한다.
            if len(self._buffer) > self._MAX_LINE_BYTES + 1:
                raise ProtocolError("응답 한 줄이 4096바이트를 초과했습니다.")
            chunk = self.sock.recv(1024)
            if not chunk:
                raise ConnectionResetError("CRLF 응답을 받기 전에 연결이 끊겼습니다.")
            self._buffer.extend(chunk)

    def _query(self, command: str) -> str:
        self.connect()
        # connect()의 접속 제한 시간과 명령의 전송·응답 제한 시간을 분리한다.
        deadline = time.monotonic() + self.timeout
        try:
            self._set_remaining_timeout(deadline)
            self.sock.sendall(command.encode("ascii") + b"\r\n")
            response = self._read_line(deadline)
        except OSError as exc:
            # 늦은 응답을 다음 명령의 응답으로 읽지 않도록 연결을 폐기한다.
            self.close()
            raise ConnectionLost(f"{command} 통신 실패: {exc}") from exc
        except ProtocolError:
            self.close()
            raise

        if response.startswith("ERR"):
            raise DeviceError(response)
        return response

    def read_temp(self) -> float:
        """사양의 소수 1자리 온도를 읽어 섭씨 float로 반환한다."""
        response = self._query("TEMP?")
        match = re.fullmatch(r"TEMP,([+-]?[0-9]+\.[0-9])", response)
        if match is None:
            raise ProtocolError(f"잘못된 TEMP 응답: {response!r}")
        temperature = float(match.group(1))
        if not math.isfinite(temperature):
            raise ProtocolError(f"유한하지 않은 온도: {response!r}")
        return temperature

    def read_status(self) -> dict:
        """세 명령을 순차 조회하여 STATUS_FORMAT.md의 7개 키를 반환한다."""
        temperature = self.read_temp()

        response = self._query("STATE?")
        if response not in ("STATE,RUN", "STATE,ALARM"):
            raise ProtocolError(f"잘못된 STATE 응답: {response!r}")
        state = response.split(",", 1)[1]

        response = self._query("ALARM?")
        if response == "ALARM,NONE":
            alarm_code = alarm_text = None
        else:
            # 알람 설명에 포함된 쉼표는 그대로 보존한다.
            parts = response.split(",", 2)
            if (
                len(parts) != 3
                or parts[0] != "ALARM"
                or not parts[1].strip()
                or parts[1] != parts[1].strip()
                or parts[1] == "NONE"
                or not parts[2].strip()
            ):
                raise ProtocolError(f"잘못된 ALARM 응답: {response!r}")
            alarm_code, alarm_text = parts[1], parts[2]

        return {
            "equipment": self.equipment,
            "state": state,
            "temp": temperature,
            "pressure": None,
            "alarm_code": alarm_code,
            "alarm_text": alarm_text,
            "detail": "",
        }


def main() -> int:
    """정상 시뮬레이터에서 상태를 1초 간격으로 5번 출력한다."""
    try:
        with ChillerDriver("127.0.0.1", 5001) as driver:
            next_read = time.monotonic()
            for _ in range(5):
                time.sleep(max(0.0, next_read - time.monotonic()))
                print(driver.read_status(), flush=True)
                next_read += 1.0
    except DriverError as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
