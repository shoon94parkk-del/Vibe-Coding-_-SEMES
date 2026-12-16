"""Exercise dashboard controls through a fake lab, never real subprocesses."""

from copy import deepcopy
from pathlib import Path
import socket
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
DEVICES = ("chiller", "cleaner", "robot")


def by_key(widgets, key):
    matches = [widget for widget in widgets if widget.key == key]
    assert len(matches) == 1, f"Expected one widget with key {key!r}"
    return matches[0]


class FakeController:
    """Backend outcomes are supplied by each test; no operating-system work."""

    def __init__(self):
        self.simulators = {name: self.process(False) for name in DEVICES}
        self.collector = self.process(False)
        self.modes = dict.fromkeys(DEVICES, "normal")
        self.events = []
        self.calls = []
        self.failures = {}
        self.check_result = {
            "returncode": 0, "output": "가상 검사 결과: 3 passed", "timed_out": False,
        }

    @staticmethod
    def process(running):
        return {"running": running, "owned": running, "pid": 100 if running else None}

    def set_running(self, running):
        self.simulators = {name: self.process(running) for name in DEVICES}
        self.collector = self.process(running)

    def record(self, operation, *args):
        self.calls.append((operation, *args))
        if operation in self.failures:
            raise self.failures[operation]
        self.events.append(f"가상 조작: {operation}")

    def start_all(self):
        self.record("start_all")
        self.set_running(True)
        return "장비 3개와 수집기를 시작했습니다."

    def stop_all(self):
        self.record("stop_all")
        self.set_running(False)
        return "수집기와 장비를 모두 종료했습니다."

    def start_collector(self):
        self.record("start_collector")
        self.collector = self.process(True)
        return "수집을 다시 시작했습니다."

    def stop_collector(self):
        self.record("stop_collector")
        self.collector = self.process(False)
        return "수집만 잠시 멈췄습니다."

    def set_modes(self, device, mode):
        self.record("set_modes", device, mode)
        for name in DEVICES if device == "all" else (device,):
            self.modes[name] = mode
        return "선택한 실습 모드를 적용했습니다."

    def restore_normal(self):
        self.record("restore_normal")
        self.modes = dict.fromkeys(DEVICES, "normal")
        return "모든 장비를 정상 모드로 복원했습니다."

    def run_checks(self):
        self.record("run_checks")
        return deepcopy(self.check_result)

    def status(self):
        return deepcopy({
            "simulators": self.simulators, "collector": self.collector,
            "modes": self.modes, "events": self.events,
            "log_tail": "가상 프로그램 기록\n실제 프로세스는 실행하지 않았습니다.",
        })


@pytest.fixture
def lab_ui(tmp_path, monkeypatch):
    streamlit = pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    from dashboard import control_view

    missing_db = tmp_path / "monitor_must_not_create.db"
    monkeypatch.setenv("SEMES_DB_PATH", str(missing_db))
    original_modes = {path: path.read_bytes() for path in (ROOT / "sims" / "modes").glob("*.txt")}
    controller = FakeController()
    factory_calls = []

    def get_fake_controller(root, db_path):
        factory_calls.append((root, db_path))
        assert Path(root) == ROOT
        assert Path(db_path) == missing_db
        return controller

    def reject_external_work(*_args, **_kwargs):
        raise AssertionError("Control-view tests must not start processes or connect to equipment")

    streamlit.cache_resource.clear()
    monkeypatch.setattr(control_view, "get_controller", get_fake_controller)
    monkeypatch.setattr(socket, "create_connection", reject_external_work)
    monkeypatch.setattr(subprocess, "Popen", reject_external_work)

    def launch(view="실습 제어"):
        app = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=20)
        app.session_state["monitor_view"] = view
        app.run()
        assert not app.exception
        return app

    yield controller, launch, factory_calls, missing_db
    streamlit.cache_resource.clear()
    assert not missing_db.exists()
    assert all(path.read_bytes() == data for path, data in original_modes.items())


def test_start_updates_status_disables_duplicate_start_and_keeps_notice(lab_ui):
    controller, launch, _calls, _db = lab_ui
    app = launch()
    assert not by_key(app.button, "lab_start").disabled
    assert by_key(app.button, "lab_stop").disabled

    by_key(app.button, "lab_start").click().run()
    assert not app.exception
    assert controller.calls == [("start_all",)]
    assert by_key(app.button, "lab_start").disabled
    assert not by_key(app.button, "lab_stop").disabled
    assert any("장비 3개와 수집기를 시작했습니다." in item.value for item in app.success)
    status = app.dataframe[0].value.set_index("대상")
    assert all(status.loc[name, "실행 상태"] == "실행 중" for name in ("칠러", "세정 장비", "로봇"))
    assert status.loc["데이터 수집기", "실행 상태"] == "수집 중"
    app.run()
    assert controller.calls == [("start_all",)]


def test_mode_controls_pass_the_selected_target_and_restore_every_device(lab_ui):
    controller, launch, _calls, _db = lab_ui
    app = launch()
    by_key(app.selectbox, "lab_device").set_value("robot").run()
    by_key(app.selectbox, "lab_mode").set_value("drop").run()
    by_key(app.button, "lab_apply_mode").click().run()
    assert not app.exception
    assert controller.calls == [("set_modes", "robot", "drop")]
    assert controller.modes == {"chiller": "normal", "cleaner": "normal", "robot": "drop"}
    assert any("장애 실습 설정" in item.value and "로봇" in item.value for item in app.warning)
    assert any("선택한 실습 모드를 적용했습니다." in item.value for item in app.success)

    by_key(app.selectbox, "lab_device").set_value("all").run()
    by_key(app.selectbox, "lab_mode").set_value("alarm").run()
    by_key(app.button, "lab_apply_mode").click().run()
    assert controller.calls[-1] == ("set_modes", "all", "alarm")
    assert set(controller.modes.values()) == {"alarm"}
    by_key(app.button, "lab_normal").click().run()
    assert not app.exception
    assert controller.calls[-1] == ("restore_normal",)
    assert set(controller.modes.values()) == {"normal"}
    assert not any("장애 실습 설정" in item.value for item in app.warning)
    assert any("정상 모드로 복원" in item.value for item in app.success)


def test_pause_resume_and_stop_have_distinct_effects(lab_ui):
    controller, launch, _calls, _db = lab_ui
    controller.set_running(True)
    app = launch()
    assert not by_key(app.button, "lab_pause").disabled
    assert by_key(app.button, "lab_resume").disabled
    by_key(app.button, "lab_pause").click().run()
    assert not app.exception
    assert all(process["running"] for process in controller.simulators.values())
    assert not controller.collector["running"]
    assert by_key(app.button, "lab_pause").disabled
    assert not by_key(app.button, "lab_resume").disabled
    assert any("수집만 잠시 멈췄습니다." in item.value for item in app.success)

    by_key(app.button, "lab_resume").click().run()
    assert controller.collector["running"]
    assert by_key(app.button, "lab_resume").disabled
    by_key(app.button, "lab_stop").click().run()
    assert not app.exception
    assert controller.calls == [("stop_collector",), ("start_collector",), ("stop_all",)]
    assert not any(process["running"] for process in controller.simulators.values())
    assert not controller.collector["running"]
    assert by_key(app.button, "lab_stop").disabled
    assert not by_key(app.button, "lab_start").disabled
    assert any("모두 종료했습니다." in item.value for item in app.success)


def test_start_error_is_visible_without_stopping_another_program(lab_ui):
    from dashboard.lab_control import LabControlError

    controller, launch, _calls, _db = lab_ui
    message = "포트 5001을 다른 프로그램이 사용 중입니다. 해당 창을 정상 종료한 뒤 다시 시작하세요."
    controller.failures["start_all"] = LabControlError(message)
    app = launch()
    by_key(app.button, "lab_start").click().run()
    assert not app.exception
    assert any(message == item.value for item in app.error)
    assert controller.calls == [("start_all",)]
    assert not any(process["running"] for process in controller.simulators.values())
    assert not by_key(app.button, "lab_start").disabled

    del controller.failures["start_all"]
    by_key(app.button, "lab_start").click().run()
    assert not app.exception and not app.error
    assert any("시작했습니다." in item.value for item in app.success)
    assert all(call[0] != "stop_all" for call in controller.calls)


def test_checks_require_stopping_the_owned_lab_first(lab_ui):
    controller, launch, _calls, _db = lab_ui
    controller.set_running(True)
    app = launch("검사·로그")
    assert by_key(app.button, "lab_run_checks").disabled
    assert any("전체 종료" in item.value and "검사" in item.value for item in app.info)
    assert not controller.calls
    by_key(app.button, "checks_stop").click().run()
    assert not app.exception
    assert not by_key(app.button, "lab_run_checks").disabled
    by_key(app.button, "lab_run_checks").click().run()
    assert controller.calls == [("stop_all",), ("run_checks",)]
    assert any("검사를 통과했습니다." in item.value for item in app.success)
    assert any("가상 조작: run_checks" in item.value for item in app.code)


@pytest.mark.parametrize(
    "returncode,timed_out,channel,message",
    [
        (0, False, "success", "전체 기능 검사를 통과했습니다."),
        (1, False, "error", "확인이 필요한 항목이 있습니다."),
        (124, True, "warning", "검사 제한 시간이 지났습니다."),
    ],
)
def test_check_results_distinguish_pass_failure_and_timeout(lab_ui, returncode, timed_out, channel, message):
    controller, launch, _calls, _db = lab_ui
    output = f"가상 검사 반환값: {returncode}, 제한 시간 종료: {timed_out}"
    controller.check_result = {"returncode": returncode, "output": output, "timed_out": timed_out}
    app = launch("검사·로그")
    by_key(app.button, "lab_run_checks").click().run()
    assert not app.exception
    assert controller.calls == [("run_checks",)]
    assert any(message in item.value for item in getattr(app, channel))
    assert any(item.value == output for item in app.code)
    app.run()
    assert controller.calls == [("run_checks",)]
    assert any(item.value == output for item in app.code)


def test_check_preflight_failure_does_not_leave_a_stale_success(lab_ui):
    from dashboard.lab_control import LabControlError

    controller, launch, _calls, _db = lab_ui
    app = launch("검사·로그")
    by_key(app.button, "lab_run_checks").click().run()
    assert any("검사를 통과했습니다." in item.value for item in app.success)
    message = "실습을 종료한 뒤 검사하세요. 포트 5002가 사용 중입니다."
    controller.failures["run_checks"] = LabControlError(message)
    by_key(app.button, "lab_run_checks").click().run()
    assert not app.exception
    assert any(message == item.value for item in app.error)
    assert not any("검사를 통과했습니다." in item.value for item in app.success)

    del controller.failures["run_checks"]
    by_key(app.button, "lab_run_checks").click().run()
    assert not app.exception and not app.error
    assert any("검사를 통과했습니다." in item.value for item in app.success)


def test_quiz_does_not_get_a_controller_and_monitor_does_not_create_a_database(lab_ui, monkeypatch):
    from dashboard.data import ReadStore

    controller, launch, factory_calls, missing_db = lab_ui
    reads = []
    original_init = ReadStore.__init__

    def record_read(self, path):
        reads.append(Path(path))
        original_init(self, path)

    monkeypatch.setattr(ReadStore, "__init__", record_read)
    app = launch("진단 퀴즈")
    assert not factory_calls and not reads and not controller.calls
    assert any(item.value == "장비 진단 퀴즈" for item in app.title)

    by_key(app.radio, "monitor_view").set_value("실시간 모니터").run()
    assert not app.exception
    assert len(factory_calls) == 1 and reads == [missing_db]
    assert not controller.calls and not missing_db.exists()
    assert any("수집 데이터를 읽을 수 없습니다" in item.value for item in app.warning)
    assert not by_key(app.button, "monitor_start").disabled
    assert by_key(app.button, "monitor_stop").disabled

    by_key(app.radio, "monitor_view").set_value("진단 퀴즈").run()
    assert not app.exception
    assert len(factory_calls) == 1 and reads == [missing_db]
    assert not controller.calls
