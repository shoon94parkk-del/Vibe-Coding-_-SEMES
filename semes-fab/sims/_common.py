"""시뮬레이터 공통 기능: 모드 파일 읽기, 다중 접속 TCP 서버.

수강생이 수정할 필요가 없는 파일입니다.
"""
import os
import socketserver
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODES = ("normal", "alarm", "delay", "error", "drop")
DELAY_SECONDS = 2.0          # delay 모드의 응답 지연 (드라이버 타임아웃 1초보다 길게)


def mode_path(name):
    return os.path.join(HERE, "modes", f"{name}.txt")


def read_mode(name):
    """sims/modes/<name>.txt 를 요청마다 읽는다.

    - 어느 폴더에서 실행해도 같은 파일을 읽는다(이 파일 위치 기준).
    - UTF-8, UTF-8 BOM, UTF-16(PowerShell의 echo) 모두 읽는다.
    - 파일이 없거나 모르는 값이면 normal 로 동작한다.
    """
    try:
        with open(mode_path(name), "rb") as f:
            raw = f.read()
    except OSError:
        return "normal"
    text = None
    for enc in ("utf-8-sig", "utf-16"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        return "normal"
    mode = text.replace("\x00", "").strip().lower()
    return mode if mode in MODES else "normal"


class SimServer(socketserver.ThreadingTCPServer):
    """여러 클라이언트(드라이버, 수집기, 테스트)가 동시에 접속할 수 있는 서버."""
    daemon_threads = True
    # Windows의 SO_REUSEADDR는 같은 포트 중복 실행을 허용하므로 켜지 않는다.
    allow_reuse_address = os.name != "nt"


def log(name, msg):
    print(f"[{name}] {msg}", flush=True)


def serve(name, port, handler_cls, host="127.0.0.1"):
    try:
        server = SimServer((host, port), handler_cls)
    except OSError as e:
        print(f"[{name}] 포트 {port}를 열 수 없습니다: {e}")
        print("        이미 같은 시뮬레이터가 실행 중인지 확인하세요.")
        sys.exit(1)
    log(name, f"listening on {host}:{port}  (mode file: sims/modes/{name}.txt, 현재 모드: {read_mode(name)})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log(name, "종료합니다.")
    finally:
        server.server_close()
