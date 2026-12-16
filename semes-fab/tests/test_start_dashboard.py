"""Launcher checks use fake processes; they never open a browser or TCP port."""

import signal
import subprocess

import pytest

import start_dashboard


class FakeProcess:
    def __init__(self, waits=(0,)):
        self.waits = list(waits)
        self.returncode = None
        self.signals = []
        self.timeouts = []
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
def launcher_project(tmp_path, monkeypatch):
    root = tmp_path / "project with spaces"
    (root / "dashboard").mkdir(parents=True)
    (root / "dashboard" / "app.py").write_text("# application\n", encoding="utf-8")
    monkeypatch.setattr(start_dashboard, "ROOT", root)
    monkeypatch.setattr(start_dashboard, "IS_WINDOWS", False)
    monkeypatch.setattr(start_dashboard.importlib.util, "find_spec", lambda _name: object())
    return root


def test_launcher_uses_current_interpreter_fixed_local_address_and_project_directory(
    launcher_project, monkeypatch
):
    calls = []
    child = FakeProcess((7,))

    def start(command, **options):
        calls.append((command, options))
        return child

    monkeypatch.setattr(start_dashboard.subprocess, "Popen", start)
    monkeypatch.setattr(start_dashboard.sys, "executable", "/python environment/python")
    assert start_dashboard.main([]) == 7
    assert calls == [([
        "/python environment/python", "-m", "streamlit", "run",
        str(launcher_project / "dashboard" / "app.py"), "--server.address=127.0.0.1",
    ], {"cwd": str(launcher_project), "shell": False, "start_new_session": True})]


def test_missing_package_does_not_launch_and_explains_installation(
    launcher_project, monkeypatch, capsys
):
    monkeypatch.setattr(start_dashboard.importlib.util, "find_spec",
                        lambda name: None if name == "streamlit" else object())
    monkeypatch.setattr(start_dashboard.subprocess, "Popen",
                        lambda *_args, **_kwargs: pytest.fail("Must not start without dependencies"))
    assert start_dashboard.main([]) == 1
    error = capsys.readouterr().err
    assert "streamlit" in error and "python -m pip install -r requirements.txt" in error


def test_arbitrary_launch_arguments_are_rejected(launcher_project, monkeypatch):
    monkeypatch.setattr(start_dashboard.subprocess, "Popen",
                        lambda *_args, **_kwargs: pytest.fail("Unexpected process"))
    assert start_dashboard.main(["--server.address=0.0.0.0"]) == 1


def test_missing_application_is_reported_without_starting(launcher_project, monkeypatch, capsys):
    (launcher_project / "dashboard" / "app.py").unlink()
    monkeypatch.setattr(start_dashboard.subprocess, "Popen",
                        lambda *_args, **_kwargs: pytest.fail("Unexpected process"))
    assert start_dashboard.main([]) == 1
    assert "dashboard/app.py" in capsys.readouterr().err


def test_spawn_failure_is_reported(launcher_project, monkeypatch, capsys):
    def fail(*_args, **_kwargs):
        raise OSError("not executable")

    monkeypatch.setattr(start_dashboard.subprocess, "Popen", fail)
    assert start_dashboard.main([]) == 1
    assert "not executable" in capsys.readouterr().err


def test_error_after_spawn_still_stops_and_reaps_child(launcher_project, monkeypatch, capsys):
    child = FakeProcess((OSError("wait failed"), 0))
    monkeypatch.setattr(start_dashboard.subprocess, "Popen", lambda *_args, **_kwargs: child)
    assert start_dashboard.main([]) == 1
    assert "wait failed" in capsys.readouterr().err
    assert child.returncode == 0
    assert child.signals == [signal.SIGINT]


def test_ctrl_c_waits_for_child_and_restores_interrupt_handler(launcher_project, monkeypatch):
    child = FakeProcess((KeyboardInterrupt(), 0))
    monkeypatch.setattr(start_dashboard.subprocess, "Popen", lambda *_args, **_kwargs: child)
    previous = signal.getsignal(signal.SIGINT)
    assert start_dashboard.main([]) == 0
    assert child.signals == [signal.SIGINT]
    assert child.timeouts == [start_dashboard.POLL_INTERVAL, start_dashboard.STOP_TIMEOUT]
    assert child.returncode == 0 and child.terminated == child.killed == 0
    assert signal.getsignal(signal.SIGINT) == previous


def test_stop_during_spawn_retains_and_reaps_the_created_child(launcher_project, monkeypatch):
    child = FakeProcess((0,))

    def start(*_args, **_kwargs):
        signal.getsignal(signal.SIGINT)(signal.SIGINT, None)
        return child

    monkeypatch.setattr(start_dashboard.subprocess, "Popen", start)
    previous = signal.getsignal(signal.SIGINT)
    assert start_dashboard.main([]) == 0
    assert child.signals == [signal.SIGINT]
    assert child.timeouts == [start_dashboard.STOP_TIMEOUT]
    assert child.returncode == 0
    assert signal.getsignal(signal.SIGINT) == previous


def test_unresponsive_child_is_killed_and_reaped(launcher_project, monkeypatch):
    child = FakeProcess((
        KeyboardInterrupt(), subprocess.TimeoutExpired("streamlit", 12),
        subprocess.TimeoutExpired("streamlit", 3), -9,
    ))
    monkeypatch.setattr(start_dashboard.subprocess, "Popen", lambda *_args, **_kwargs: child)
    assert start_dashboard.main([]) == 0
    assert child.terminated == 1 and child.killed == 1
    assert child.returncode == -9 and child.timeouts[-1] is None


def test_windows_uses_a_new_console_group_and_break_signal(launcher_project, monkeypatch):
    calls = []
    child = FakeProcess((KeyboardInterrupt(), 0))
    monkeypatch.setattr(start_dashboard, "IS_WINDOWS", True)
    monkeypatch.setattr(start_dashboard.subprocess, "CREATE_NEW_PROCESS_GROUP", 512, raising=False)
    monkeypatch.setattr(start_dashboard.signal, "CTRL_BREAK_EVENT", 123, raising=False)

    def start(command, **options):
        calls.append(options)
        return child

    monkeypatch.setattr(start_dashboard.subprocess, "Popen", start)
    assert start_dashboard.main([]) == 0
    assert calls[0]["creationflags"] == 512 and "start_new_session" not in calls[0]
    assert child.signals == [123] and child.returncode == 0
