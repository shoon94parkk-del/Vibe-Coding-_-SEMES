"""장비 A: 칠러(CHILLER-01) 시뮬레이터 — TCP 5001, ASCII 한 줄(CRLF).

실행(프로젝트 루트에서):  python sims/sim_chiller.py
모드 변경:               python set_mode.py chiller alarm   (4차시에 만든 도구, 또는 echo)
"""
import random
import socketserver
import threading
import time

from _common import DELAY_SECONDS, log, read_mode, serve

NAME = "chiller"
PORT = 5001

_lock = threading.Lock()
_temp = 18.5


def _next_temp(mode):
    """normal은 18.0~19.0 사이에서 조금씩 변하고, alarm은 21~22℃로 올라간다."""
    global _temp
    with _lock:
        low, high = (21.0, 22.0) if mode == "alarm" else (18.0, 19.0)
        _temp += random.uniform(-0.15, 0.15)
        if _temp < low or _temp > high:
            _temp = random.uniform(low, high)
        return round(_temp, 1)


def respond(cmd, mode):
    if mode == "error":
        return "ERR,SIMULATED"
    if cmd == "ID?":
        return "ID,CHILLER-01"
    if cmd == "TEMP?":
        return f"TEMP,{_next_temp(mode):.1f}"
    if cmd == "STATE?":
        return "STATE,ALARM" if mode == "alarm" else "STATE,RUN"
    if cmd == "ALARM?":
        return "ALARM,C101,Coolant level low" if mode == "alarm" else "ALARM,NONE"
    if cmd == "RESET":
        return "OK"
    return "ERR,UNKNOWN_COMMAND"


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
            while b"\r\n" in buf:
                line, buf = buf.split(b"\r\n", 1)
                cmd = line.decode("ascii", "replace").strip()
                mode = read_mode(NAME)
                if mode == "drop":
                    log(NAME, f"drop 모드: {peer} 연결을 끊습니다")
                    return              # 서버가 연결을 닫고 다음 접속을 계속 받는다
                if mode == "delay":
                    time.sleep(DELAY_SECONDS)
                reply = respond(cmd, mode)
                try:
                    self.request.sendall(reply.encode("ascii") + b"\r\n")
                except OSError:
                    return


if __name__ == "__main__":
    serve(NAME, PORT, Handler)
