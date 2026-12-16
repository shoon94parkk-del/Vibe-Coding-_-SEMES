"""실습 6-3. python -m tools.frame_dump "02 01 10 11 03" """

import argparse
from pathlib import Path
import struct
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from drivers.base import ProtocolError
from drivers.cleaner_protocol import checksum, decode_frame

REQUEST_NAMES = {0x10: "STATUS", 0x11: "READ_SENSOR", 0x12: "READ_ALARM"}
ERROR_NAMES = {1: "체크섬 오류", 2: "모르는 명령", 3: "장비 내부 오류"}


def describe_frame(frame: bytes) -> str:
    command, data = decode_frame(frame)
    if command in REQUEST_NAMES:
        if data:
            raise ProtocolError("요청 DATA는 비어 있어야 합니다.")
        return f"{REQUEST_NAMES[command]} 요청, 체크섬 OK"
    if command == 0x90 and len(data) == 1 and data[0] in (0, 1, 2):
        return f"STATUS 응답: {('IDLE', 'RUN', 'ALARM')[data[0]]}, 체크섬 OK"
    if command == 0x91 and len(data) == 4:
        temperature, pressure = struct.unpack(">HH", data)
        return (f"READ_SENSOR 응답: 온도 {temperature / 10:.1f}℃, "
                f"압력 {pressure / 10:.1f}kPa, 체크섬 OK")
    if command == 0x92 and len(data) == 2:
        value = int.from_bytes(data, "big")
        alarm = "알람 없음" if value == 0 else f"알람 {value:04X}"
        return f"READ_ALARM 응답: {alarm}, 체크섬 OK"
    if command == 0xEE and len(data) == 1:
        error = ERROR_NAMES.get(data[0], f"오류 코드 0x{data[0]:02X}")
        return f"ERROR 응답: {error}, 체크섬 OK"
    raise ProtocolError(f"지원하지 않는 명령/데이터: CMD=0x{command:02X}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="세정 장비 16진수 프레임 해석")
    parser.add_argument("frame", help='예: "02 05 91 00 FD 03 F5 9F 03"')
    args = parser.parse_args(argv)
    frame = b""
    try:
        frame = bytes.fromhex(args.frame)
        print(describe_frame(frame))
        return 0
    except (ValueError, ProtocolError) as exc:
        print(f"프레임 오류: {exc}", file=sys.stderr)
        if len(frame) >= 5:
            expected, received = checksum(frame[1:-2]), frame[-2]
            if expected != received:
                print(f"체크섬: 기대값 0x{expected:02X}, 수신값 0x{received:02X}",
                      file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
