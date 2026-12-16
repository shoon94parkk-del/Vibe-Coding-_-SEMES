"""Start the local SEMES dashboard with the current Python environment."""

import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys


ROOT = Path(__file__).resolve().parent
IS_WINDOWS = os.name == "nt"
# A running inspection needs up to 60 seconds to stop and restore mode files.
STOP_TIMEOUT = 75.0
TERMINATE_TIMEOUT = 3.0
POLL_INTERVAL = 0.2


def _stop_dashboard(process):
    """Request a normal exit, then reap only the child created here."""
    if process.poll() is None:
        try:
            process.send_signal(signal.CTRL_BREAK_EVENT if IS_WINDOWS else signal.SIGINT)
        except OSError:
            if process.poll() is None:
                process.terminate()
    try:
        process.wait(timeout=STOP_TIMEOUT)
        return
    except subprocess.TimeoutExpired:
        pass
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=TERMINATE_TIMEOUT)
    except subprocess.TimeoutExpired:
        if process.poll() is None:
            process.kill()
        process.wait()


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        print("사용법: python start_dashboard.py", file=sys.stderr)
        return 1
    application = ROOT / "dashboard" / "app.py"
    if not application.is_file():
        print("dashboard/app.py를 찾을 수 없습니다. 프로젝트 전체 파일을 확인하세요.", file=sys.stderr)
        return 1
    missing = [name for name in ("streamlit", "pandas") if importlib.util.find_spec(name) is None]
    if missing:
        print(f"필요한 패키지가 없습니다: {', '.join(missing)}", file=sys.stderr)
        print("같은 Anaconda Prompt에서 먼저 실행하세요:", file=sys.stderr)
        print("python -m pip install -r requirements.txt", file=sys.stderr)
        return 1

    command = [
        sys.executable, "-m", "streamlit", "run", str(application),
        "--server.address=127.0.0.1",
    ]
    options = {"cwd": str(ROOT), "shell": False}
    if IS_WINDOWS:
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    stop_requested = False
    previous = {}
    process = None

    def request_stop(_signum, _frame):
        nonlocal stop_requested
        # Retain the new process handle even if Ctrl+C arrives during Popen.
        stop_requested = True

    try:
        signals = [signal.SIGINT, signal.SIGTERM]
        if IS_WINDOWS and hasattr(signal, "SIGBREAK"):
            signals.append(signal.SIGBREAK)
        for signum in signals:
            previous[signum] = signal.signal(signum, request_stop)
        process = subprocess.Popen(command, **options)
        print("대시보드를 시작합니다. 표시되는 Local URL을 브라우저에서 여세요.", flush=True)
        print("실습 시작·종료, 장애 설정, 퀴즈는 화면에서 선택합니다.", flush=True)
        while not stop_requested:
            try:
                return process.wait(timeout=POLL_INTERVAL)
            except subprocess.TimeoutExpired:
                continue
        print("\n대시보드를 종료하고 있습니다...", flush=True)
        _stop_dashboard(process)
        return 0
    except KeyboardInterrupt:
        # Defensive handling for an interrupt raised by an embedding caller.
        if process is not None:
            _stop_dashboard(process)
        return 0
    except OSError as exc:
        print(f"대시보드 실행 또는 종료 오류: {exc}", file=sys.stderr)
        return 1
    finally:
        try:
            if process is not None and process.poll() is None:
                _stop_dashboard(process)
        finally:
            for signum, handler in previous.items():
                signal.signal(signum, handler)


if __name__ == "__main__":
    sys.exit(main())
