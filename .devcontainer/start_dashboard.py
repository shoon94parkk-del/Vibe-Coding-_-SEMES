"""Start one detached SEMES dashboard for Linux Codespaces lifecycle hooks.

Only the newly created child is stopped if startup fails. A healthy dashboard
is reused. At each new start, rotate logs over 1 MiB and keep two older files.
"""

import errno
import fcntl
import http.client
import importlib.util
from pathlib import Path
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[1] / "semes-fab"
DASHBOARD_URL = "http://127.0.0.1:8501"
HEALTH_URL = DASHBOARD_URL + "/_stcore/health"
START_TIMEOUT = 20.0
PROBE_TIMEOUT = 1.0
POLL_INTERVAL = 0.2
STOP_TIMEOUT = 3.0
TERMINATE_TIMEOUT = 1.0
KILL_TIMEOUT = 1.0
MAX_LOG_BYTES = 1024 * 1024
LOG_BACKUPS = 2
LOG_TAIL_BYTES = 8192
LOG_TAIL_LINES = 20
HEALTHY = "healthy"
AVAILABLE = "available"
BUSY = "busy"


class StartupError(Exception):
    """An actionable startup error to display without a traceback."""


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# A local readiness check must never go through an environment proxy or follow
# a redirect to another host.
HEALTH_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirects())


def _probe_health(timeout):
    """Distinguish a healthy endpoint, a refused connection, and other traffic."""
    request = urllib.request.Request(HEALTH_URL, headers={"Connection": "close"})
    try:
        with HEALTH_OPENER.open(request, timeout=timeout) as response:
            if response.status == 200 and response.read(32).strip() == b"ok":
                return HEALTHY
            return BUSY
    except urllib.error.HTTPError as exc:
        exc.close()
        return BUSY
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, OSError) and reason.errno == errno.ECONNREFUSED:
            return AVAILABLE
        return BUSY
    except OSError as exc:
        return AVAILABLE if exc.errno == errno.ECONNREFUSED else BUSY
    except http.client.HTTPException:
        return BUSY


def _time_left(deadline, cancelled):
    if cancelled():
        raise KeyboardInterrupt
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise StartupError(f"대시보드 시작 제한 시간({START_TIMEOUT:g}초)을 초과했습니다.")
    return remaining


def _acquire_lock(lock_file, deadline, cancelled):
    while True:
        _time_left(deadline, cancelled)
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            time.sleep(min(POLL_INTERVAL, _time_left(deadline, cancelled)))


def _rotate_log(log_path):
    if not log_path.exists() or log_path.stat().st_size < MAX_LOG_BYTES:
        return
    for index in range(LOG_BACKUPS, 0, -1):
        destination = log_path.with_name(f"{log_path.name}.{index}")
        source = log_path if index == 1 else log_path.with_name(f"{log_path.name}.{index - 1}")
        if source.exists():
            source.replace(destination)


def _wait_for_health(process, deadline, cancelled):
    while True:
        remaining = _time_left(deadline, cancelled)
        code = process.poll()
        if code is not None:
            raise StartupError(f"Streamlit이 준비 전에 종료되었습니다(종료 코드: {code}).")
        status = _probe_health(min(PROBE_TIMEOUT, remaining))
        if status == HEALTHY and process.poll() is None:
            _time_left(deadline, cancelled)
            return
        time.sleep(min(POLL_INTERVAL, _time_left(deadline, cancelled)))


def _stop_child(process):
    """Stop/reap only this Popen handle, using bounded waits at every step."""
    if process.poll() is None:
        try:
            process.send_signal(signal.SIGINT)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=STOP_TIMEOUT)
        return
    except subprocess.TimeoutExpired:
        pass
    if process.poll() is None:
        try:
            process.terminate()
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=TERMINATE_TIMEOUT)
        return
    except subprocess.TimeoutExpired:
        pass
    if process.poll() is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass
    process.wait(timeout=KILL_TIMEOUT)


def _log_tail(log_path):
    try:
        with log_path.open("rb") as log_file:
            log_file.seek(0, 2)
            log_file.seek(max(0, log_file.tell() - LOG_TAIL_BYTES))
            tail = log_file.read(LOG_TAIL_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(tail.splitlines()[-LOG_TAIL_LINES:])


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:
        print("사용법: python .devcontainer/start_dashboard.py", file=sys.stderr)
        return 1
    if not (ROOT / "dashboard" / "app.py").is_file():
        print("semes-fab/dashboard/app.py를 찾을 수 없습니다. 저장소 전체 파일을 확인하세요.", file=sys.stderr)
        return 1

    runtime = ROOT / ".runtime"
    log_path = runtime / "codespaces-dashboard.log"
    deadline = time.monotonic() + START_TIMEOUT
    process = None
    ready = False
    attempted_start = False
    lock_file = None
    previous_handlers = {}
    stop_requested = False
    error = ""
    exit_code = 1

    def request_stop(_signum, _frame):
        nonlocal stop_requested
        # Do not interrupt Popen before its returned handle can be retained.
        stop_requested = True

    def cancelled():
        return stop_requested

    try:
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[signum] = signal.signal(signum, request_stop)
        runtime.mkdir(parents=True, exist_ok=True)
        lock_file = (runtime / "codespaces-dashboard.lock").open("a", encoding="utf-8")
        _acquire_lock(lock_file, deadline, cancelled)
        status = _probe_health(min(PROBE_TIMEOUT, _time_left(deadline, cancelled)))
        _time_left(deadline, cancelled)
        if status == HEALTHY:
            print(f"대시보드가 이미 실행 중입니다: {DASHBOARD_URL}", flush=True)
            return 0
        if status != AVAILABLE:
            raise StartupError(
                "127.0.0.1:8501 포트를 다른 서비스가 사용 중이거나 정상 응답이 없습니다. "
                "기존 프로세스를 확인한 후 다시 실행하세요."
            )
        missing = [name for name in ("streamlit", "pandas") if importlib.util.find_spec(name) is None]
        if missing:
            raise StartupError(
                f"필요한 패키지가 없습니다: {', '.join(missing)}\n"
                "저장소 루트에서 실행: python -m pip install -r semes-fab/requirements.txt"
            )
        _rotate_log(log_path)
        _time_left(deadline, cancelled)
        command = [
            sys.executable, "-m", "streamlit", "run", "dashboard/app.py",
            "--server.address=127.0.0.1", "--server.port=8501",
            "--server.headless=true", "--browser.gatherUsageStats=false",
        ]
        with log_path.open("ab", buffering=0) as log_file:
            attempted_start = True
            process = subprocess.Popen(
                command, cwd=str(ROOT), shell=False, start_new_session=True,
                close_fds=True, stdin=subprocess.DEVNULL,
                stdout=log_file, stderr=subprocess.STDOUT,
            )
        _wait_for_health(process, deadline, cancelled)
        print(f"대시보드가 준비되었습니다: {DASHBOARD_URL}", flush=True)
        ready = True
        return 0
    except KeyboardInterrupt:
        error = "대시보드 시작이 중단되었습니다."
        exit_code = 130
    except Exception as exc:
        error = str(exc)
    finally:
        try:
            if process is not None and not ready:
                try:
                    _stop_child(process)
                except Exception as exc:
                    error += f"\n이번에 시작한 프로세스 정리 오류: {exc}"
        finally:
            # Keep the startup lock until failed children have been cleaned up.
            if lock_file is not None:
                lock_file.close()
            for signum, handler in previous_handlers.items():
                signal.signal(signum, handler)

    print(f"대시보드 시작 오류: {error}", file=sys.stderr)
    if attempted_start:
        print(f"로그: {log_path}", file=sys.stderr)
        tail = _log_tail(log_path)
        if tail:
            print(tail, file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
