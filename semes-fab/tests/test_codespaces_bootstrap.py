"""Exercise the Linux bootstrap without opening ports or starting real servers."""

import errno
import http.client
import importlib.util
import io
from pathlib import Path
import signal
import subprocess
import urllib.error

import pytest


fcntl = pytest.importorskip("fcntl", reason="The Codespaces bootstrap targets Linux.")
SCRIPT = Path(__file__).resolve().parents[2] / ".devcontainer" / "start_dashboard.py"
SPEC = importlib.util.spec_from_file_location("codespaces_bootstrap", SCRIPT)
bootstrap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bootstrap)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, duration):
        assert 0 < duration <= bootstrap.POLL_INTERVAL
        self.now += duration


class FakeProcess:
    def __init__(self, waits=(0,), returncode=None):
        self.returncode = returncode
        self.waits = list(waits)
        self.timeouts = []
        self.signals = []
        self.terminated = 0
        self.killed = 0

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.timeouts.append(timeout)
        result = self.waits.pop(0)
        if isinstance(result, BaseException):
            raise result
        self.returncode = result
        return result

    def send_signal(self, signum):
        self.signals.append(signum)

    def terminate(self):
        self.terminated += 1

    def kill(self):
        self.killed += 1


@pytest.fixture
def clock(monkeypatch):
    fake = FakeClock()
    monkeypatch.setattr(bootstrap.time, "monotonic", fake.monotonic)
    monkeypatch.setattr(bootstrap.time, "sleep", fake.sleep)
    return fake


@pytest.fixture
def project(tmp_path, monkeypatch, clock):
    root = tmp_path / "project with spaces" / "semes-fab"
    (root / "dashboard").mkdir(parents=True)
    (root / "dashboard" / "app.py").write_text("# test application\n", encoding="utf-8")
    monkeypatch.setattr(bootstrap, "ROOT", root)
    monkeypatch.setattr(bootstrap.importlib.util, "find_spec", lambda _name: object())
    monkeypatch.setattr(bootstrap, "_probe_health", lambda *_args: pytest.fail("Unexpected HTTP call"))
    monkeypatch.setattr(bootstrap.subprocess, "Popen",
                        lambda *_args, **_kwargs: pytest.fail("Unexpected child process"))
    return root


def health_sequence(monkeypatch, *states):
    sequence = iter(states)
    monkeypatch.setattr(bootstrap, "_probe_health", lambda _timeout: next(sequence))


def assert_lock_held(root):
    with (root / ".runtime" / "codespaces-dashboard.lock").open("a") as other:
        with pytest.raises(BlockingIOError):
            fcntl.flock(other.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def assert_lock_released(root):
    with (root / ".runtime" / "codespaces-dashboard.lock").open("a") as other:
        fcntl.flock(other.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_detached_start_uses_fixed_arguments_and_handles_unrelated_cwd_and_spaces(
    project, tmp_path, monkeypatch, capsys
):
    child = FakeProcess()
    calls = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(bootstrap.sys, "executable", "/python environment/bin/python")
    monkeypatch.setenv("PORT", "9999")
    health_sequence(monkeypatch, bootstrap.AVAILABLE, bootstrap.BUSY, bootstrap.HEALTHY)

    def start(command, **options):
        assert_lock_held(project)
        assert options["stdout"].name == str(project / ".runtime" / "codespaces-dashboard.log")
        assert options["stdout"].mode == "ab"
        options["stdout"].write(b"server started\n")
        calls.append((command, options))
        return child

    monkeypatch.setattr(bootstrap.subprocess, "Popen", start)
    assert bootstrap.main([]) == 0
    command, options = calls[0]
    assert command == [
        "/python environment/bin/python", "-m", "streamlit", "run", "dashboard/app.py",
        "--server.address=127.0.0.1", "--server.port=8501",
        "--server.headless=true", "--browser.gatherUsageStats=false",
    ]
    assert options["stdout"].closed
    assert {key: value for key, value in options.items() if key != "stdout"} == {
        "cwd": str(project), "shell": False, "start_new_session": True,
        "close_fds": True, "stdin": subprocess.DEVNULL, "stderr": subprocess.STDOUT,
    }
    assert child.returncode is None and child.timeouts == [] and child.signals == []
    assert bootstrap.DASHBOARD_URL in capsys.readouterr().out
    assert not list((project / ".runtime").glob("*.pid"))
    assert_lock_released(project)


def test_healthy_server_is_reused_without_launch_dependency_check_or_log_rotation(
    project, monkeypatch, capsys
):
    runtime = project / ".runtime"
    runtime.mkdir()
    log = runtime / "codespaces-dashboard.log"
    log.write_bytes(b"existing log")
    monkeypatch.setattr(bootstrap, "MAX_LOG_BYTES", 1)
    monkeypatch.setattr(bootstrap.importlib.util, "find_spec",
                        lambda _name: pytest.fail("Reusing a server needs no dependency check"))
    health_sequence(monkeypatch, bootstrap.HEALTHY)
    assert bootstrap.main([]) == 0
    assert "이미 실행" in capsys.readouterr().out
    assert log.read_bytes() == b"existing log"
    assert not log.with_name(log.name + ".1").exists()
    assert_lock_released(project)


def test_other_service_is_preserved_and_reported(project, monkeypatch, capsys):
    health_sequence(monkeypatch, bootstrap.BUSY)
    assert bootstrap.main([]) == 1
    error = capsys.readouterr().err
    assert "8501" in error and "다른 서비스" in error
    assert not (project / ".runtime" / "codespaces-dashboard.log").exists()
    assert_lock_released(project)


@pytest.mark.parametrize("missing", ["streamlit", "pandas"])
def test_missing_dependency_explains_installation_without_launching(
    project, monkeypatch, capsys, missing
):
    health_sequence(monkeypatch, bootstrap.AVAILABLE)
    monkeypatch.setattr(bootstrap.importlib.util, "find_spec",
                        lambda name: None if name == missing else object())
    assert bootstrap.main([]) == 1
    error = capsys.readouterr().err
    assert missing in error
    assert "python -m pip install -r semes-fab/requirements.txt" in error


def test_arguments_and_missing_application_are_rejected_before_network_checks(project, capsys):
    assert bootstrap.main(["--server.port=9999"]) == 1
    assert "사용법" in capsys.readouterr().err
    (project / "dashboard" / "app.py").unlink()
    assert bootstrap.main([]) == 1
    assert "dashboard/app.py" in capsys.readouterr().err


def test_spawn_failure_returns_a_clear_error_and_releases_lock(project, monkeypatch, capsys):
    health_sequence(monkeypatch, bootstrap.AVAILABLE)

    def fail(*_args, **_kwargs):
        raise OSError("cannot execute python")

    monkeypatch.setattr(bootstrap.subprocess, "Popen", fail)
    assert bootstrap.main([]) == 1
    assert "cannot execute python" in capsys.readouterr().err
    assert_lock_released(project)


def test_early_exit_is_reaped_and_reports_a_bounded_log_tail(project, monkeypatch, capsys):
    child = FakeProcess((7,), returncode=7)
    health_sequence(monkeypatch, bootstrap.AVAILABLE)

    def start(*_args, **options):
        options["stdout"].write(("first line must not appear\n" + "x" * 20000 + "\nfinal error\n").encode())
        return child

    monkeypatch.setattr(bootstrap.subprocess, "Popen", start)
    assert bootstrap.main([]) == 1
    error = capsys.readouterr().err
    assert "종료 코드: 7" in error and "final error" in error
    assert "first line must not appear" not in error
    assert len(error) < bootstrap.LOG_TAIL_BYTES + 1000
    assert child.timeouts == [bootstrap.STOP_TIMEOUT] and child.signals == []


def test_startup_error_keeps_lock_until_owned_child_is_stopped_and_reaped(
    project, monkeypatch, capsys
):
    child = FakeProcess((
        subprocess.TimeoutExpired("streamlit", 3),
        subprocess.TimeoutExpired("streamlit", 1), -9,
    ))
    calls = 0

    def probe(_timeout):
        nonlocal calls
        calls += 1
        if calls == 1:
            return bootstrap.AVAILABLE
        raise RuntimeError("readiness check failed")

    def signal_child(signum):
        assert_lock_held(project)
        child.signals.append(signum)

    monkeypatch.setattr(bootstrap, "_probe_health", probe)
    monkeypatch.setattr(bootstrap.subprocess, "Popen", lambda *_args, **_kwargs: child)
    monkeypatch.setattr(child, "send_signal", signal_child)
    assert bootstrap.main([]) == 1
    assert "readiness check failed" in capsys.readouterr().err
    assert child.signals == [signal.SIGINT]
    assert child.terminated == child.killed == 1 and child.returncode == -9
    assert child.timeouts == [bootstrap.STOP_TIMEOUT, bootstrap.TERMINATE_TIMEOUT, bootstrap.KILL_TIMEOUT]
    assert_lock_released(project)


def test_readiness_and_lock_wait_share_one_deadline(project, monkeypatch, clock, capsys):
    child = FakeProcess()
    original_lock = bootstrap._acquire_lock
    probes = []

    def acquire(lock_file, deadline, cancelled):
        original_lock(lock_file, deadline, cancelled)
        clock.now += 18.0

    def probe(timeout):
        probes.append(timeout)
        return bootstrap.AVAILABLE if len(probes) == 1 else bootstrap.BUSY

    monkeypatch.setattr(bootstrap, "_acquire_lock", acquire)
    monkeypatch.setattr(bootstrap, "_probe_health", probe)
    monkeypatch.setattr(bootstrap.subprocess, "Popen", lambda *_args, **_kwargs: child)
    assert bootstrap.main([]) == 1
    assert clock.now == pytest.approx(bootstrap.START_TIMEOUT)
    assert all(0 < duration <= bootstrap.PROBE_TIMEOUT for duration in probes)
    assert child.signals == [signal.SIGINT] and child.returncode == 0
    assert "20초" in capsys.readouterr().err


def test_contended_lock_times_out_without_network_or_process_activity(project, clock, capsys):
    (project / ".runtime").mkdir()
    with (project / ".runtime" / "codespaces-dashboard.lock").open("a") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert bootstrap.main([]) == 1
    assert clock.now == pytest.approx(bootstrap.START_TIMEOUT)
    assert "20초" in capsys.readouterr().err


def test_interrupt_during_spawn_retains_handle_cleans_up_and_restores_handler(
    project, monkeypatch, capsys
):
    child = FakeProcess()
    previous = signal.getsignal(signal.SIGTERM)
    health_sequence(monkeypatch, bootstrap.AVAILABLE)

    def start(*_args, **_kwargs):
        signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
        return child

    monkeypatch.setattr(bootstrap.subprocess, "Popen", start)
    assert bootstrap.main([]) == 130
    assert child.signals == [signal.SIGINT] and child.returncode == 0
    assert signal.getsignal(signal.SIGTERM) == previous
    assert "중단" in capsys.readouterr().err


def test_log_rotation_keeps_only_two_previous_logs(project, monkeypatch):
    runtime = project / ".runtime"
    runtime.mkdir()
    log = runtime / "codespaces-dashboard.log"
    log.write_bytes(b"current log")
    log.with_name(log.name + ".1").write_bytes(b"previous log")
    log.with_name(log.name + ".2").write_bytes(b"oldest log")
    monkeypatch.setattr(bootstrap, "MAX_LOG_BYTES", 8)
    health_sequence(monkeypatch, bootstrap.AVAILABLE, bootstrap.HEALTHY)
    monkeypatch.setattr(bootstrap.subprocess, "Popen", lambda *_args, **_kwargs: FakeProcess())
    assert bootstrap.main([]) == 0
    assert log.read_bytes() == b""
    assert log.with_name(log.name + ".1").read_bytes() == b"current log"
    assert log.with_name(log.name + ".2").read_bytes() == b"previous log"
    assert not log.with_name(log.name + ".3").exists()


class FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self.body = body
        self.read_sizes = []

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size):
        self.read_sizes.append(size)
        return self.body[:size]


@pytest.mark.parametrize("result, expected", [
    (FakeResponse(200, b"ok"), bootstrap.HEALTHY),
    (FakeResponse(200, b"other service"), bootstrap.BUSY),
    (FakeResponse(503, b"ok"), bootstrap.BUSY),
    (urllib.error.HTTPError(bootstrap.HEALTH_URL, 404, "not found", {}, io.BytesIO()), bootstrap.BUSY),
    (urllib.error.URLError(ConnectionRefusedError(errno.ECONNREFUSED, "refused")), bootstrap.AVAILABLE),
    (urllib.error.URLError(TimeoutError("not responding")), bootstrap.BUSY),
    (urllib.error.URLError(ConnectionResetError(errno.ECONNRESET, "not HTTP")), bootstrap.BUSY),
    (http.client.BadStatusLine("not HTTP"), bootstrap.BUSY),
])
def test_probe_distinguishes_ready_absent_and_foreign_services_without_real_http(
    monkeypatch, result, expected
):
    def open_response(request, timeout):
        assert request.full_url == "http://127.0.0.1:8501/_stcore/health"
        assert timeout == 0.75
        if isinstance(result, BaseException):
            raise result
        return result

    monkeypatch.setattr(bootstrap.HEALTH_OPENER, "open", open_response)
    assert bootstrap._probe_health(0.75) == expected
    if isinstance(result, FakeResponse) and result.status == 200:
        assert result.read_sizes == [32]
