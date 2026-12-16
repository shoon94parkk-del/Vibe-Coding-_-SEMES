"""Manage this dashboard's local teaching processes using the standard library.

Only the fixed simulator, collector and pytest commands below can be launched.
No process is adopted by PID or stopped just because it occupies a port.
Use get_controller() so Streamlit cache resets do not lose ownership handles.
"""

import atexit
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler
import math
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time


ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
SIMULATORS = (
    ("chiller", "sim_chiller.py", 5001),
    ("cleaner", "sim_cleaner.py", 5002),
    ("robot", "sim_robot.py", 5003),
)
DEVICES = tuple(item[0] for item in SIMULATORS)
MODES = ("normal", "alarm", "delay", "error", "drop")
LABELS = {"chiller": "칠러", "cleaner": "세정 장비", "robot": "로봇",
          "collector": "수집기", "checks": "전체 검사"}
MAX_OUTPUT = 65536


class LabControlError(RuntimeError):
    """An operation failed without taking control of unrelated processes."""


def _port_available(port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            if os.name == "nt":
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind((HOST, port))
        return True
    except OSError:
        return False


def _port_ready(port, timeout):
    try:
        with socket.create_connection((HOST, port), timeout=timeout):
            return True
    except OSError:
        return False


def _paths(root, db_path):
    project = Path(root or ROOT).expanduser().resolve()
    database = Path(db_path or os.environ.get("SEMES_DB_PATH", project / "fab.db")).expanduser()
    if not database.is_absolute():
        database = project / database
    return project, database.resolve()


@dataclass
class _Child:
    process: object
    ready: threading.Event = field(default_factory=threading.Event)
    output: deque = field(default_factory=lambda: deque(maxlen=256))
    reader: object = None
    reported_exit: bool = False


class LabController:
    def __init__(
        self, root=None, db_path=None, *, popen_factory=None,
        port_available_fn=None, port_ready_fn=None, collector_ready_fn=None,
        clock_fn=None, sleep_fn=None, killpg_fn=None, start_timeout=5.0, stop_timeout=3.0,
        checks_timeout=60.0, platform_name=None, register_atexit=True,
    ):
        for label, value in (("start_timeout", start_timeout), ("stop_timeout", stop_timeout),
                             ("checks_timeout", checks_timeout)):
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value <= 0):
                raise ValueError(f"{label} must be a positive number of seconds")
        if checks_timeout > 60:
            raise ValueError("checks_timeout cannot exceed 60 seconds")
        self.root, self.db_path = _paths(root, db_path)
        self._popen = popen_factory or subprocess.Popen
        self._available = port_available_fn or _port_available
        self._ready = port_ready_fn or _port_ready
        self._collector_ready = collector_ready_fn
        self._clock = clock_fn or time.monotonic
        self._sleep = sleep_fn or time.sleep
        self._killpg = killpg_fn or getattr(os, "killpg", None)
        self._windows = (platform_name or os.name) == "nt"
        self._start_timeout = float(start_timeout)
        self._stop_timeout = float(stop_timeout)
        self._checks_timeout = float(checks_timeout)
        self._lock = threading.RLock()
        self._log_lock = threading.RLock()
        self._children = {}
        self._events = deque(maxlen=32)
        self._lines = deque(maxlen=200)
        self._handler = None
        if register_atexit:
            atexit.register(self.close)

    def _event(self, message):
        line = f"{datetime.now():%H:%M:%S} {message}"
        with self._log_lock:
            self._events.append(line)
        self._log("관리", line)

    def _log(self, label, line):
        line = str(line).rstrip("\r\n")[:4096]
        text = f"[{label}] {line}"
        with self._log_lock:
            self._lines.append(text)
            if self._handler is not None:
                record = logging.LogRecord("semes-lab", logging.INFO, "", 0, text, (), None)
                self._handler.handle(record)

    def _prepare_logs(self):
        if self._handler is None:
            directory = self.root / ".runtime"
            directory.mkdir(parents=True, exist_ok=True)
            self._handler = RotatingFileHandler(
                directory / "dashboard.log", maxBytes=131072, backupCount=1,
                encoding="utf-8", delay=True,
            )
            self._handler.setFormatter(logging.Formatter("%(message)s"))

    def _read_output(self, name, child):
        stream = child.process.stdout
        try:
            while True:
                line = stream.readline(4096)
                if not line:
                    break
                if isinstance(line, bytes):
                    line = line.decode("utf-8", errors="replace")
                with self._log_lock:
                    child.output.append(line)
                self._log(LABELS[name], line)
                if (name == "collector" and line.startswith("1시간 이전 readings ")
                        and " / DB:" in line):
                    child.ready.set()
        except (OSError, ValueError) as exc:
            self._log(LABELS[name], f"출력 읽기 종료: {exc}")

    def _running(self, name):
        child = self._children.get(name)
        return child is not None and child.process.poll() is None

    def _ensure_no_checks(self):
        if self._running("checks"):
            raise LabControlError("전체 검사가 아직 종료되지 않았습니다. 검사 종료 후 다시 시도하세요.")

    def _spawn(self, name, args):
        self._prepare_logs()
        old = self._children.get(name)
        if old is not None:
            if old.process.poll() is None:
                return old
            self._finish_child(name, old)
        options = {
            "cwd": str(self.root), "shell": False,
            "stdout": subprocess.PIPE, "stderr": subprocess.STDOUT,
            "text": True, "encoding": "utf-8", "errors": "replace", "bufsize": 1,
            "env": dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1"),
        }
        if self._windows:
            options["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
        else:
            options["start_new_session"] = True
        process = self._popen([sys.executable, "-u", *args], **options)
        child = _Child(process=process)
        self._children[name] = child
        if getattr(process, "stdout", None) is not None:
            child.reader = threading.Thread(
                target=self._read_output, args=(name, child),
                name=f"lab-log-{name}", daemon=True,
            )
            try:
                child.reader.start()
            except Exception:
                self._stop_children([name], grace=0)
                raise
        self._event(f"{LABELS[name]} 시작")
        return child

    def _finish_child(self, name, child):
        child.process.wait(timeout=0)
        if child.reader is not None:
            child.reader.join(timeout=0.2)
        stream = getattr(child.process, "stdout", None)
        if stream is not None and (child.reader is None or not child.reader.is_alive()):
            stream.close()
        if self._children.get(name) is child:
            del self._children[name]

    def _signal_child(self, name, child, *, force=False):
        if name == "checks" and not self._windows:
            # _spawn starts a new session. Only this owned test process group is targeted.
            try:
                self._killpg(child.process.pid, signal.SIGKILL if force else signal.SIGTERM)
            except ProcessLookupError:
                if child.process.poll() is None:
                    (child.process.kill if force else child.process.terminate)()
        elif force:
            child.process.kill()
        elif self._windows:
            child.process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            child.process.terminate()

    def _stop_children(self, names, *, grace=None, kill_budget=1.0):
        """Signal the whole owned batch before waiting against shared deadlines."""
        children = [(name, self._children[name]) for name in names if name in self._children]
        errors = []
        for name, child in children:
            if child.process.poll() is not None and name != "checks":
                continue
            try:
                self._signal_child(name, child)
            except OSError as exc:
                if child.process.poll() is None:
                    self._event(f"{LABELS[name]} 종료 요청 실패, 종료 재시도: {exc}")
        deadline = self._clock() + (self._stop_timeout if grace is None else grace)
        for _name, child in children:
            try:
                child.process.wait(timeout=max(0.0, deadline - self._clock()))
            except subprocess.TimeoutExpired:
                pass
        kill_deadline = self._clock() + kill_budget
        for name, child in children:
            if child.process.poll() is None or (name == "checks" and not self._windows):
                try:
                    still_running = child.process.poll() is None
                    self._signal_child(name, child, force=True)
                    if still_running:
                        self._event(f"{LABELS[name]} 종료 대기 초과로 종료")
                except OSError as exc:
                    if child.process.poll() is None:
                        errors.append(f"{LABELS[name]} 종료: {exc}")
        for name, child in children:
            try:
                child.process.wait(timeout=max(0.0, kill_deadline - self._clock()))
            except subprocess.TimeoutExpired:
                errors.append(f"{LABELS[name]} 프로세스가 아직 종료되지 않았습니다")
                continue
            self._finish_child(name, child)
        if errors:
            raise LabControlError("; ".join(errors))

    def _require_files(self):
        required = [self.root / "sims" / filename for _name, filename, _port in SIMULATORS]
        required.append(self.root / "collector" / "collector.py")
        missing = [path.name for path in required if not path.is_file()]
        if missing:
            raise LabControlError("필요한 실습 파일이 없습니다: " + ", ".join(missing))

    def _check_ports(self, devices):
        blocked = [port for name, _filename, port in SIMULATORS
                   if name in devices and not self._available(port)]
        if blocked:
            raise LabControlError(
                "이미 사용 중이거나 열 수 없는 포트가 있습니다: "
                + ", ".join(str(port) for port in blocked)
                + ". 다른 실행 창을 확인하세요."
            )

    def _wait_simulators(self, deadline):
        pending = {name: port for name, _filename, port in SIMULATORS}
        while pending:
            for name, port in list(pending.items()):
                if not self._running(name):
                    raise LabControlError(f"{LABELS[name]}가 준비 중 종료되었습니다. 실행 기록을 확인하세요.")
                remaining = deadline - self._clock()
                if remaining <= 0:
                    raise LabControlError("시뮬레이터 준비 시간이 초과되었습니다.")
                if self._ready(port, min(0.1, remaining)):
                    del pending[name]
            if self._clock() >= deadline:
                raise LabControlError("시뮬레이터 준비 시간이 초과되었습니다.")
            if pending:
                self._sleep(min(0.05, max(0.0, deadline - self._clock())))

    def _wait_collector(self, child, deadline):
        while True:
            if child.process.poll() is not None:
                raise LabControlError("수집기가 준비 중 종료되었습니다. 실행 기록을 확인하세요.")
            remaining = deadline - self._clock()
            if remaining <= 0:
                raise LabControlError("수집기 준비 시간이 초과되었습니다. 실행 기록을 확인하세요.")
            ready = (self._collector_ready(child.process) if self._collector_ready is not None
                     else child.ready.is_set())
            if ready:
                return
            self._sleep(min(0.05, remaining))

    def _start_collector(self, deadline):
        if not all(self._running(name) for name in DEVICES):
            raise LabControlError("먼저 실습 시작으로 장비 3개를 실행하세요.")
        child = self._spawn(
            "collector", ["-m", "collector.collector", "--db", str(self.db_path)],
        )
        self._wait_collector(child, deadline)

    def start_all(self):
        """Keep existing modes; start three simulators and collection together."""
        with self._lock:
            self._ensure_no_checks()
            if all(self._running(name) for name in (*DEVICES, "collector")):
                return "실습과 수집기가 이미 실행 중입니다."
            self._require_files()
            missing = [name for name in DEVICES if not self._running(name)]
            self._check_ports(missing)
            before = {name: child for name, child in self._children.items()}
            deadline = self._clock() + self._start_timeout
            try:
                for name, filename, _port in SIMULATORS:
                    if name in missing:
                        self._spawn(name, [str(self.root / "sims" / filename)])
                self._wait_simulators(deadline)
                if not self._running("collector"):
                    self._start_collector(deadline)
            except Exception as exc:
                created = [name for name in ("collector", *DEVICES)
                           if name in self._children and self._children[name] is not before.get(name)]
                try:
                    self._stop_children(created)
                except LabControlError as cleanup:
                    raise LabControlError(f"실습 시작 실패: {exc}; 정리 확인 필요: {cleanup}") from exc
                self._event(f"실습 시작 실패: {exc}")
                if isinstance(exc, LabControlError):
                    raise
                raise LabControlError(f"실습을 시작하지 못했습니다: {exc}") from exc
            self._event("장비 3개와 수집기 준비 완료")
            return "장비 3개와 수집기를 시작했습니다."

    def start_collector(self):
        with self._lock:
            self._ensure_no_checks()
            if self._running("collector"):
                return "수집기가 이미 실행 중입니다."
            try:
                self._start_collector(self._clock() + self._start_timeout)
            except Exception as exc:
                self._stop_children(["collector"])
                if isinstance(exc, LabControlError):
                    raise
                raise LabControlError(f"수집기를 시작하지 못했습니다: {exc}") from exc
            self._event("수집 재개")
            return "수집을 재개했습니다."

    def stop_collector(self):
        with self._lock:
            self._stop_children(["collector"])
            self._event("수집 일시 정지")
            return "수집을 일시 정지했습니다. 장비는 계속 실행됩니다."

    def stop_all(self):
        with self._lock:
            owned_simulators = [name for name in DEVICES if name in self._children]
            errors = []
            for names in (["checks"], ["collector"], list(DEVICES)):
                try:
                    self._stop_children(names)
                except LabControlError as exc:
                    errors.append(str(exc))
            if errors:
                raise LabControlError("; ".join(errors))
            try:
                self._check_ports(owned_simulators)
            except LabControlError as exc:
                self._event("소유 프로세스 종료 후 포트가 아직 사용 중입니다")
                raise LabControlError("이 화면에서 시작한 프로세스는 종료했습니다. " + str(exc)) from exc
            self._event("실습 종료")
            return "이 화면에서 시작한 장비와 수집기를 종료했습니다."

    @staticmethod
    def _atomic_write(path, data):
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=path.parent, prefix=f".{path.stem}.",
                suffix=".tmp", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                stream.write(data)
            temporary.replace(path)
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def set_modes(self, device, mode):
        with self._lock:
            self._ensure_no_checks()
            if device not in (*DEVICES, "all") or mode not in MODES:
                raise LabControlError("장비와 모드를 다시 선택하세요.")
            targets = DEVICES if device == "all" else (device,)
            directory = self.root / "sims" / "modes"
            originals, changed = {}, []
            try:
                directory.mkdir(parents=True, exist_ok=True)
                for name in targets:
                    path = directory / f"{name}.txt"
                    try:
                        originals[name] = path.read_bytes()
                    except FileNotFoundError:
                        originals[name] = None
                for name in targets:
                    self._atomic_write(directory / f"{name}.txt", (mode + "\n").encode("utf-8"))
                    changed.append(name)
            except OSError as exc:
                rollback_errors = []
                for name in reversed(changed):
                    path = directory / f"{name}.txt"
                    try:
                        if originals[name] is None:
                            path.unlink(missing_ok=True)
                        else:
                            self._atomic_write(path, originals[name])
                    except OSError:
                        rollback_errors.append(name)
                detail = (", 원래 모드 복원 확인 필요: " + ", ".join(rollback_errors)) if rollback_errors else ""
                raise LabControlError(f"모드를 바꾸지 못했습니다: {exc}{detail}") from exc
            label = "모든 장비" if device == "all" else LABELS[device]
            message = f"{label} 모드를 {mode}로 바꿨습니다."
            self._event(message)
            return message

    def restore_normal(self):
        return self.set_modes("all", "normal")

    def _read_mode(self, name):
        try:
            raw = (self.root / "sims" / "modes" / f"{name}.txt").read_bytes()
        except OSError:
            return "normal"
        for encoding in ("utf-8-sig", "utf-16"):
            try:
                mode = raw.decode(encoding).replace("\x00", "").strip().lower()
                return mode if mode in MODES else "normal"
            except UnicodeError:
                pass
        return "normal"

    def _snapshot_modes(self):
        originals = {}
        for name in DEVICES:
            try:
                originals[name] = (self.root / "sims" / "modes" / f"{name}.txt").read_bytes()
            except FileNotFoundError:
                originals[name] = None
            except OSError as exc:
                raise LabControlError(f"검사 전 모드를 읽을 수 없습니다: {name}: {exc}") from exc
        return originals

    def _restore_modes(self, originals):
        failed = []
        for name, raw in originals.items():
            path = self.root / "sims" / "modes" / f"{name}.txt"
            try:
                if raw is None:
                    path.unlink(missing_ok=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    self._atomic_write(path, raw)
            except OSError:
                failed.append(name)
        if failed:
            raise LabControlError(
                "검사 뒤 원래 모드를 복원하지 못했습니다. 확인이 필요합니다: " + ", ".join(failed)
            )

    def status(self):
        with self._lock:
            def describe(name):
                child = self._children.get(name)
                if child is None:
                    return {"running": False, "owned": False, "pid": None}
                code = child.process.poll()
                if code is not None and not child.reported_exit:
                    child.reported_exit = True
                    self._event(f"{LABELS[name]} 종료됨 (코드 {code})")
                return {"running": code is None, "owned": True,
                        "pid": child.process.pid, "returncode": code}

            result = {
                "simulators": {name: describe(name) for name in DEVICES},
                "collector": describe("collector"),
                "checks": describe("checks"),
                "modes": {name: self._read_mode(name) for name in DEVICES},
            }
            with self._log_lock:
                result["events"] = list(self._events)
                result["log_tail"] = "\n".join(self._lines)[-MAX_OUTPUT:]
            return result

    def run_checks(self):
        """Run only the fixed course test suite while control actions are locked."""
        with self._lock:
            if any(self._running(name) for name in (*DEVICES, "collector", "checks")):
                raise LabControlError("실습을 종료한 뒤 검사하세요. 검사 중에는 장비 모드가 바뀔 수 있습니다.")
            try:
                self._check_ports(DEVICES)
            except LabControlError as exc:
                raise LabControlError("실습을 종료한 뒤 검사하세요. " + str(exc)) from exc
            originals = self._snapshot_modes()
            child = None
            timed_out = False
            deadline = self._clock() + self._checks_timeout
            try:
                try:
                    child = self._spawn("checks", [
                        "-m", "pytest", "tests", "00_baseline/task_B", "exercises/03", "-q",
                    ])
                    # Reserve up to one second for killing/reaping at the overall limit.
                    child.process.wait(timeout=max(0.0, deadline - self._clock() - 1.0))
                except subprocess.TimeoutExpired:
                    timed_out = True
                    self._stop_children(
                        ["checks"], grace=0, kill_budget=max(0.0, deadline - self._clock()),
                    )
                except Exception as exc:
                    self._stop_children(["checks"], grace=0)
                    raise LabControlError(f"검사를 실행하지 못했습니다: {exc}") from exc
                if child is None:
                    raise LabControlError("검사 프로세스가 생성되지 않았습니다.")
                returncode = child.process.poll()
                if returncode is None:
                    raise LabControlError("검사 프로세스 종료를 확인하지 못했습니다.")
                if self._children.get("checks") is child:
                    self._finish_child("checks", child)
                with self._log_lock:
                    output = "".join(child.output)[-MAX_OUTPUT:]
            finally:
                self._restore_modes(originals)
            self._event("전체 검사 시간 초과" if timed_out else
                        ("전체 검사 통과" if returncode == 0 else "전체 검사 실패"))
            return {"returncode": returncode, "output": output, "timed_out": timed_out}

    def close(self):
        """Best-effort exit cleanup; only handles created by this instance exist here."""
        with self._lock:
            try:
                self.stop_all()
            except Exception as exc:
                self._event(f"종료 정리 확인 필요: {exc}")
            with self._log_lock:
                if self._handler is not None:
                    self._handler.close()
                    self._handler = None


_CONTROLLERS = {}
_REGISTRY_LOCK = threading.Lock()


def get_controller(root=None, db_path=None):
    """A process-lifetime singleton, independent of Streamlit's resource cache."""
    project, database = _paths(root, db_path)
    key = (str(project), str(database))
    with _REGISTRY_LOCK:
        if key not in _CONTROLLERS:
            _CONTROLLERS[key] = LabController(project, database)
        return _CONTROLLERS[key]
