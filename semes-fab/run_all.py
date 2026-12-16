"""Run the three simulators in one console; Ctrl+C stops every child.

Only the Python standard library is required. Simulator source files are
located relative to this script, regardless of the current working directory.
"""

import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
SIMULATORS = (
    ("chiller", "sim_chiller.py", 5001),
    ("cleaner", "sim_cleaner.py", 5002),
    ("robot", "sim_robot.py", 5003),
)
START_TIMEOUT = 5.0
STOP_TIMEOUT = 3.0
POLL_INTERVAL = 0.1


def check_ports(simulators=SIMULATORS):
    """Check availability without taking over or stopping existing servers."""
    available = True
    for _name, _filename, port in simulators:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                if os.name == "nt":
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    # Do not mistake old TIME_WAIT connections for a listener.
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind((HOST, port))
        except OSError as exc:
            print(
                f"포트 사용 중 또는 사용 불가: {port} ({exc})",
                file=sys.stderr,
                flush=True,
            )
            available = False
    return available


def report_exits(processes, reported):
    """Report each simulator's independent exit only once."""
    for name, process in processes.items():
        code = process.poll()
        if code is not None and name not in reported:
            print(f"{name}: 프로세스 종료 (종료 코드 {code})", flush=True)
            reported.add(name)


def wait_for_listeners(processes, reported, should_stop, simulators=SIMULATORS):
    """Share one five-second deadline across all three connection checks."""
    pending = {name: port for name, _filename, port in simulators}
    deadline = time.monotonic() + START_TIMEOUT
    while pending and not should_stop():
        report_exits(processes, reported)
        for name, port in list(pending.items()):
            if should_stop():
                return
            if processes[name].poll() is not None:
                print(f"{name} ({port}): 실패 (프로세스 종료)", flush=True)
                del pending[name]
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                with socket.create_connection(
                    (HOST, port), timeout=min(POLL_INTERVAL, remaining)
                ):
                    pass
            except OSError:
                continue
            if processes[name].poll() is None:
                print(f"{name} ({port}): listening", flush=True)
                del pending[name]
        remaining = deadline - time.monotonic()
        if not pending or remaining <= 0:
            break
        time.sleep(min(POLL_INTERVAL, remaining))

    if not should_stop():
        for name, port in pending.items():
            print(f"{name} ({port}): 실패 (준비 시간 5초 초과)", flush=True)


def stop_processes(processes):
    """Request every stop first, then enforce one three-second grace period."""
    if not processes:
        return
    print("시뮬레이터 종료 요청...", flush=True)
    deadline = time.monotonic() + STOP_TIMEOUT

    for name, process in processes.items():
        if process.poll() is not None:
            continue
        try:
            if os.name == "nt":
                process.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                process.terminate()
        except OSError as exc:
            # The child may have exited between poll() and the signal call.
            if process.poll() is None:
                print(f"{name}: 종료 요청 실패 ({exc})", file=sys.stderr, flush=True)

    for process in processes.values():
        try:
            process.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            pass

    for name, process in processes.items():
        if process.poll() is None:
            print(f"{name}: 3초 내 종료되지 않아 강제 종료", flush=True)
            try:
                process.kill()
            except OSError as exc:
                if process.poll() is None:
                    print(f"{name}: 강제 종료 실패 ({exc})", file=sys.stderr, flush=True)

    # Always reap every child, including those that exited before Ctrl+C.
    for process in processes.values():
        process.wait()
    print("시뮬레이터 종료 완료.", flush=True)


def select_simulators(args):
    """옵션이 없으면 전체, --only가 있으면 지정한 장비를 한 번씩 선택."""
    if not args:
        return SIMULATORS
    if len(args) != 2 or args[0] != "--only":
        raise ValueError("인자를 확인하세요.")
    names = args[1].split(",")
    allowed = {name for name, _filename, _port in SIMULATORS}
    if not names or any(name not in allowed for name in names):
        raise ValueError("장비 이름은 chiller, cleaner, robot 중에서 고르세요.")
    return tuple(item for item in SIMULATORS if item[0] in names)


def print_usage(file=None):
    print("사용법: python run_all.py [--only chiller,cleaner,robot]",
          file=sys.stderr if file is None else file)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["-h"], ["--help"]):
        print_usage(sys.stdout)
        return 0
    try:
        simulators = select_simulators(args)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        print_usage()
        return 1
    processes = {}
    reported = set()
    stop_requested = False
    previous_handlers = {}

    def request_stop(_signum, _frame):
        nonlocal stop_requested
        # Do not raise during Popen: first retain the new child's handle.
        # Further Ctrl+C presses also cannot interrupt child cleanup.
        stop_requested = True

    def should_stop():
        return stop_requested

    try:
        handled_signals = [signal.SIGINT, signal.SIGTERM]
        if os.name == "nt":
            handled_signals.append(signal.SIGBREAK)
        for signum in handled_signals:
            previous_handlers[signum] = signal.signal(signum, request_stop)

        if not check_ports(simulators):
            return 1
        missing = [
            ROOT / "sims" / filename
            for _name, filename, _port in simulators
            if not (ROOT / "sims" / filename).is_file()
        ]
        if missing:
            for path in missing:
                print(f"시뮬레이터 파일 없음: {path}", file=sys.stderr, flush=True)
            return 1
        if should_stop():
            return 0

        print("시뮬레이터를 시작합니다. 종료: Ctrl+C", flush=True)
        options = {"cwd": str(ROOT)}
        if os.name == "nt":
            options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            options["start_new_session"] = True

        for name, filename, _port in simulators:
            if should_stop():
                break
            processes[name] = subprocess.Popen(
                [sys.executable, "-u", str(ROOT / "sims" / filename)],
                **options,
            )

        if not should_stop():
            wait_for_listeners(processes, reported, should_stop, simulators)
        while not should_stop():
            report_exits(processes, reported)
            if all(process.poll() is not None for process in processes.values()):
                print("실행 중인 시뮬레이터가 없습니다.", flush=True)
                return 1
            time.sleep(POLL_INTERVAL)
        return 0
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"실행 오류: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        try:
            stop_processes(processes)
        finally:
            for signum, previous in previous_handlers.items():
                signal.signal(signum, previous)


if __name__ == "__main__":
    sys.exit(main())
