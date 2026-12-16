"""장비 C: 이송 로봇(ROBOT-01) 시뮬레이터 — TCP 5003, JSON 한 줄(LF).

normal 모드에서는 화면이 살아 있도록 대기 4초 후 LP1→PM1→PM2→LL→LP1 순서로 자동 이동합니다.

실행(프로젝트 루트에서):  python sims/sim_robot.py
모드 변경:               python set_mode.py robot drop   (4차시에 만든 도구, 또는 echo)
"""
import json
import socketserver
import threading
import time

from _common import DELAY_SECONDS, log, read_mode, serve

NAME = "robot"
PORT = 5003
POSITIONS = ("LP1", "PM1", "PM2", "LL")
MOVE_SECONDS = 2.0
AUTO_IDLE_SECONDS = 4.0
ALARM = {"code": "R201", "text": "Gripper vacuum fail"}


class Robot:
    def __init__(self):
        self.lock = threading.Lock()
        self.position, self.wafer = "LP1", False
        self.target, self.move_until = None, 0.0
        self.idle_since = time.monotonic()

    def _update(self, mode):
        now = time.monotonic()
        if self.target and now >= self.move_until:
            self.position, self.target = self.target, None
            self.wafer = self.position in ("PM1", "PM2")
            self.idle_since = now
        if mode == "normal" and not self.target and now - self.idle_since >= AUTO_IDLE_SECONDS:
            nxt = POSITIONS[(POSITIONS.index(self.position) + 1) % len(POSITIONS)]
            self.target, self.move_until = nxt, now + MOVE_SECONDS

    def status(self, mode):
        with self.lock:
            self._update(mode)
            if mode == "alarm":
                state = "ALARM"
            else:
                state = "MOVING" if self.target else "IDLE"
            return {"ok": True, "state": state, "position": self.position,
                    "wafer": self.wafer, "alarm": dict(ALARM) if mode == "alarm" else None}

    def move(self, to, mode):
        with self.lock:
            self._update(mode)
            if to not in POSITIONS:
                return {"ok": False, "error": "BAD_POSITION"}
            if mode == "alarm":
                return {"ok": False, "error": "ALARM"}
            if self.target:
                return {"ok": False, "error": "BUSY"}
            self.target, self.move_until = to, time.monotonic() + MOVE_SECONDS
            return {"ok": True}

    def reset(self):
        with self.lock:
            self.target = None
            self.idle_since = time.monotonic()
            return {"ok": True}


ROBOT = Robot()


def respond(line, mode):
    if mode == "error":
        return {"ok": False, "error": "SIMULATED"}
    try:
        req = json.loads(line)
        cmd = str(req.get("cmd", "")).lower()
    except (ValueError, AttributeError):
        return {"ok": False, "error": "BAD_JSON"}
    if cmd == "status":
        return ROBOT.status(mode)
    if cmd == "move":
        return ROBOT.move(req.get("to"), mode)
    if cmd == "reset":
        return ROBOT.reset()
    return {"ok": False, "error": "UNKNOWN_COMMAND"}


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
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                mode = read_mode(NAME)
                if mode == "drop":
                    log(NAME, f"drop 모드: {peer} 연결을 끊습니다")
                    return
                if mode == "delay":
                    time.sleep(DELAY_SECONDS)
                reply = respond(line.decode("utf-8", "replace"), mode)
                try:
                    self.request.sendall(json.dumps(reply).encode("utf-8") + b"\n")
                except OSError:
                    return


if __name__ == "__main__":
    serve(NAME, PORT, Handler)
