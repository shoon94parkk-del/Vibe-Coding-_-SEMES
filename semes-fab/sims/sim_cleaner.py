"""장비 B: 세정 장비(CLEANER-01) 시뮬레이터 — TCP 5002, 바이너리 프레임 + XOR 체크섬.

프레임: STX(0x02) LEN CMD DATA CHK ETX(0x03)
  LEN = CMD+DATA 바이트 수, CHK = LEN^CMD^DATA... (XOR)

실행(프로젝트 루트에서):  python sims/sim_cleaner.py
모드 변경:               python set_mode.py cleaner alarm   (4차시에 만든 도구, 또는 echo)
"""
import random
import socketserver
import struct
import threading
import time

from _common import DELAY_SECONDS, log, read_mode, serve

NAME = "cleaner"
PORT = 5002
STX, ETX = 0x02, 0x03
CMD_STATUS, CMD_SENSOR, CMD_ALARM, CMD_ERROR = 0x10, 0x11, 0x12, 0xEE
ERR_CHECKSUM, ERR_UNKNOWN, ERR_SIMULATED = 0x01, 0x02, 0x03
ALARM_CODE = 0xB201          # Nozzle pressure low

_lock = threading.Lock()
_temp, _press = 25.3, 101.3


def xor(data):
    c = 0
    for b in data:
        c ^= b
    return c


def encode(cmd, data=b""):
    body = bytes([len(data) + 1, cmd]) + data
    return bytes([STX]) + body + bytes([xor(body), ETX])


def _sensor(mode):
    global _temp, _press
    with _lock:
        _temp = min(26.5, max(24.5, _temp + random.uniform(-0.2, 0.2)))
        if mode == "alarm":
            _press = random.uniform(84.0, 86.0)
        else:
            _press = min(103.0, max(100.0, _press + random.uniform(-0.3, 0.3)))
            if _press < 99:
                _press = 101.3
        return round(_temp * 10), round(_press * 10)


def respond(cmd, mode):
    if mode == "error":
        return encode(CMD_ERROR, bytes([ERR_SIMULATED]))
    if cmd == CMD_STATUS:
        return encode(0x90, bytes([2 if mode == "alarm" else 1]))     # 0 IDLE, 1 RUN, 2 ALARM
    if cmd == CMD_SENSOR:
        t, p = _sensor(mode)
        return encode(0x91, struct.pack(">HH", t, p))
    if cmd == CMD_ALARM:
        return encode(0x92, struct.pack(">H", ALARM_CODE if mode == "alarm" else 0))
    return encode(CMD_ERROR, bytes([ERR_UNKNOWN]))


def extract_frames(buf):
    """버퍼에서 완성된 프레임을 꺼낸다. (프레임 목록, 남은 버퍼, 체크섬 오류 수)"""
    frames, bad = [], 0
    while True:
        start = buf.find(bytes([STX]))
        if start < 0:
            return frames, b"", bad
        buf = buf[start:]
        if len(buf) < 2:
            return frames, buf, bad
        total = buf[1] + 4                      # STX LEN [CMD+DATA] CHK ETX
        if len(buf) < total:
            return frames, buf, bad
        frame, buf = buf[:total], buf[total:]
        body = frame[1:-2]
        if frame[-1] != ETX or xor(body) != frame[-2]:
            bad += 1
            continue
        frames.append(frame[2:-2])              # CMD + DATA


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        peer = "%s:%s" % self.client_address
        buf = b""
        while True:
            try:
                chunk = self.request.recv(1024)
            except OSError:
                return
            if not chunk:
                return
            buf += chunk
            frames, buf, bad = extract_frames(buf)
            replies = [encode(CMD_ERROR, bytes([ERR_CHECKSUM]))] * bad
            for payload in frames:
                mode = read_mode(NAME)
                if mode == "drop":
                    log(NAME, f"drop 모드: {peer} 연결을 끊습니다")
                    return
                if mode == "delay":
                    time.sleep(DELAY_SECONDS)
                replies.append(respond(payload[0], mode))
            try:
                for r in replies:
                    self.request.sendall(r)
            except OSError:
                return


if __name__ == "__main__":
    serve(NAME, PORT, Handler)
