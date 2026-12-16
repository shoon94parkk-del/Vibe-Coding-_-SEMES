"""Verify UI exit requests without sending real operating-system signals."""

from pathlib import Path
import signal

import pytest

from dashboard import shutdown
from dashboard.lab_control import LabControlError


ROOT = Path(__file__).resolve().parents[1]


def test_lab_is_stopped_before_one_normal_server_exit_is_scheduled(monkeypatch):
    monkeypatch.setattr(shutdown, "_scheduled", False)
    events, timers = [], []

    class Controller:
        def stop_all(self):
            events.append("stop")

    class Timer:
        def __init__(self, delay, callback):
            self.delay, self.callback = delay, callback
            timers.append(self)

        def start(self):
            events.append("schedule")

    controller = Controller()
    shutdown.request_server_shutdown(controller, timer_factory=Timer, signal_fn=events.append)
    shutdown.request_server_shutdown(controller, timer_factory=Timer, signal_fn=events.append)
    assert events == ["stop", "schedule"] and len(timers) == 1
    assert timers[0].daemon and timers[0].delay > 0
    timers[0].callback()
    assert events[-1] == signal.SIGINT


def test_cleanup_failure_does_not_exit_or_schedule_a_signal(monkeypatch):
    monkeypatch.setattr(shutdown, "_scheduled", False)

    class Controller:
        def stop_all(self):
            raise LabControlError("still running")

    def unexpected(*_args):
        pytest.fail("Exit must not be scheduled before cleanup succeeds")

    with pytest.raises(LabControlError, match="still running"):
        shutdown.request_server_shutdown(Controller(), timer_factory=unexpected, signal_fn=unexpected)
    assert not shutdown._scheduled


def test_exit_button_works_from_quiz_without_starting_equipment(tmp_path, monkeypatch):
    streamlit = pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    from dashboard import control_view

    calls = []
    controller = object()
    monkeypatch.setenv("SEMES_DB_PATH", str(tmp_path / "not_created.db"))
    monkeypatch.setattr(control_view, "get_controller", lambda *_args: controller)

    def request(actual):
        assert actual is controller
        calls.append("exit")
        return "실습을 종료했습니다. 대시보드도 종료됩니다."

    monkeypatch.setattr(shutdown, "request_server_shutdown", request)
    app = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=20)
    app.session_state["monitor_view"] = "진단 퀴즈"
    app.run()
    assert not app.exception and calls == []
    app.button(key="lab_exit_dashboard").click().run()
    assert not app.exception and calls == ["exit"]
    assert any("대시보드도 종료" in item.value for item in app.success)
    assert not (tmp_path / "not_created.db").exists()
