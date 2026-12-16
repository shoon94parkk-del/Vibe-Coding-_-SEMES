"""Own-process lifecycle checks. All ports, processes and process groups are fake."""

import io
from pathlib import Path
import signal
import subprocess
import sys
import threading

import pytest

from dashboard import lab_control
from dashboard.lab_control import DEVICES, LabControlError, LabController


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class FakeProcess:
    def __init__(self, factory, name, behavior):
        self.factory, self.name = factory, name
        self.pid = 100_000_000 + len(factory.processes)
        self.behavior = behavior
        self.returncode = behavior.get("already_exited")
        self.stdout = io.StringIO(behavior["output"]) if "output" in behavior else None
        self.waits = []
        self.callback_ran = False

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.waits.append(timeout)
        self.factory.events.append(("wait", self.name, timeout))
        if not self.callback_ran and self.behavior.get("on_wait"):
            self.callback_ran = True
            self.behavior["on_wait"]()
        if self.returncode is not None:
            return self.returncode
        if "finish_on_wait" in self.behavior:
            self.returncode = self.behavior["finish_on_wait"]
            return self.returncode
        self.factory.clock.sleep(timeout or 0)
        raise subprocess.TimeoutExpired(self.name, timeout)

    def terminate(self):
        self.factory.events.append(("terminate", self.name))
        if not self.behavior.get("ignore_terminate"):
            self.returncode = -15

    def send_signal(self, signum):
        self.factory.events.append(("signal", self.name, signum))
        if not self.behavior.get("ignore_terminate"):
            self.returncode = -2

    def kill(self):
        self.factory.events.append(("kill", self.name))
        if self.returncode is None:
            self.returncode = -9


class FakeFactory:
    def __init__(self, clock):
        self.clock = clock
        self.processes = []
        self.calls = []
        self.events = []
        self.behaviors = {}
        self.fail_name = None

    def __call__(self, command, **options):
        if "-m" in command:
            module = command[command.index("-m") + 1]
            name = "checks" if module == "pytest" else "collector"
        else:
            name = Path(command[-1]).stem.removeprefix("sim_")
        self.calls.append((name, command, options))
        if name == self.fail_name:
            raise OSError("injected process creation failure")
        process = FakeProcess(self, name, dict(self.behaviors.get(name, {})))
        self.processes.append(process)
        self.events.append(("spawn", name))
        return process

    def killpg(self, pid, signum):
        # Never invoke the OS with a fake PID.
        matches = [process for process in self.processes if process.pid == pid]
        assert len(matches) == 1 and matches[0].name == "checks"
        self.events.append(("group", "checks", signum))
        if signum == signal.SIGKILL:
            matches[0].kill()
        else:
            matches[0].terminate()


@pytest.fixture
def lab(tmp_path):
    root = tmp_path / "project"
    (root / "sims" / "modes").mkdir(parents=True)
    (root / "collector").mkdir()
    for name in DEVICES:
        (root / "sims" / f"sim_{name}.py").write_text("pass\n")
        (root / "sims" / "modes" / f"{name}.txt").write_bytes(b"normal\n")
    (root / "collector" / "collector.py").write_text("pass\n")
    clock = FakeClock()
    factory = FakeFactory(clock)
    probes, blocked, unready = [], set(), set()

    def available(port):
        probes.append(("available", port))
        return port not in blocked

    def ready(port, timeout):
        probes.append(("ready", port, timeout))
        return port not in unready

    controller = LabController(
        root, root / "chosen.db", popen_factory=factory,
        port_available_fn=available, port_ready_fn=ready,
        collector_ready_fn=lambda process: process.poll() is None,
        clock_fn=clock, sleep_fn=clock.sleep, killpg_fn=factory.killpg,
        register_atexit=False,
    )
    yield controller, factory, clock, probes, blocked, unready
    controller.close()


def mode_bytes(controller):
    return {name: (controller.root / "sims" / "modes" / f"{name}.txt").read_bytes()
            for name in DEVICES}


def test_one_start_owns_four_fixed_processes_and_reruns_do_not_duplicate(lab):
    controller, factory, _clock, probes, _blocked, _unready = lab
    controller.set_modes("robot", "drop")
    controller.start_all()
    assert [name for name, _command, _options in factory.calls] == [*DEVICES, "collector"]
    for _name, command, options in factory.calls:
        assert command[0] == sys.executable
        assert options["shell"] is False
        assert options["cwd"] == str(controller.root)
        assert options["start_new_session"] is True
    command = factory.calls[-1][1]
    assert command[-4:] == ["-m", "collector.collector", "--db", str(controller.db_path)]
    assert not controller.db_path.exists()
    controller.start_all()
    assert len(factory.calls) == 4
    old_probes = list(probes)
    state = controller.status()
    assert all(item["owned"] and item["running"] for item in state["simulators"].values())
    assert state["collector"]["running"] and state["modes"]["robot"] == "drop"
    controller.status()
    assert probes == old_probes, "status must not make live readiness connections"


def test_busy_external_port_is_rejected_before_any_spawn_or_mode_change(lab):
    controller, factory, _clock, probes, blocked, _unready = lab
    original = mode_bytes(controller)
    blocked.add(5002)
    with pytest.raises(LabControlError, match="5002"):
        controller.start_all()
    assert factory.calls == [] and factory.events == []
    assert {port for action, port in probes if action == "available"} == {5001, 5002, 5003}
    assert mode_bytes(controller) == original
    assert not (controller.root / ".runtime").exists()
    controller.stop_all()
    assert factory.events == [], "stopping must not target external PIDs or ports"


@pytest.mark.parametrize("failure", ["spawn", "readiness", "collector"])
def test_startup_failure_rolls_back_only_children_created_by_this_attempt(lab, failure):
    controller, factory, clock, _probes, _blocked, unready = lab
    if failure == "spawn":
        factory.fail_name = "robot"
    elif failure == "readiness":
        unready.add(5003)
    else:
        factory.behaviors["collector"] = {"already_exited": 1, "output": "DB open failed\n"}
    with pytest.raises(LabControlError):
        controller.start_all()
    assert factory.processes
    assert all(process.poll() is not None and process.waits for process in factory.processes)
    assert not any(item["owned"] for item in controller.status()["simulators"].values())
    assert not controller.status()["collector"]["owned"]
    if failure == "readiness":
        assert 5 <= clock.now <= 5.01
        assert all(process.name != "collector" for process in factory.processes)


def test_pause_resume_and_stop_use_owned_handles_in_collector_first_order(lab):
    controller, factory, _clock, _probes, _blocked, _unready = lab
    with pytest.raises(LabControlError, match="실습 시작"):
        controller.start_collector()
    assert factory.calls == []
    controller.start_all()
    controller.stop_collector()
    assert all(item["running"] for item in controller.status()["simulators"].values())
    assert not controller.status()["collector"]["running"]
    controller.start_all()
    assert [name for name, *_ in factory.calls].count("collector") == 2
    assert all([name for name, *_ in factory.calls].count(device) == 1 for device in DEVICES)
    factory.events.clear()
    controller.stop_all()
    stopped = [event[1] for event in factory.events if event[0] == "terminate"]
    assert stopped == ["collector", *DEVICES]
    assert all(process.poll() is not None for process in factory.processes)
    assert not controller.status()["collector"]["owned"]


def test_unresponsive_children_share_grace_then_are_killed_and_reaped(lab):
    controller, factory, clock, _probes, _blocked, _unready = lab
    factory.behaviors.update({device: {"ignore_terminate": True} for device in DEVICES})
    controller.start_all()
    controller.stop_all()
    assert clock.now == 3.0, "three simulators must share one grace interval"
    assert {event[1] for event in factory.events if event[0] == "kill"} == set(DEVICES)
    assert all(process.waits and process.poll() is not None for process in factory.processes)


def test_windows_process_groups_receive_break_instead_of_killing_other_python(lab, monkeypatch):
    controller, factory, _clock, _probes, _blocked, _unready = lab
    monkeypatch.setattr(lab_control.signal, "CTRL_BREAK_EVENT", 321, raising=False)
    controller._windows = True
    controller.start_all()
    assert all(options["creationflags"] for _name, _command, options in factory.calls)
    assert all("start_new_session" not in options for _name, _command, options in factory.calls)
    controller.stop_all()
    assert [event for event in factory.events if event[0] == "signal"] == [
        ("signal", name, 321) for name in ("collector", *DEVICES)
    ]
    assert not any(event[0] == "group" for event in factory.events)


def test_invalid_modes_create_no_files_and_restore_normal_is_explicit(tmp_path, lab):
    empty = tmp_path / "no_project_yet"
    controller = LabController(empty, register_atexit=False)
    for device, mode in (("../robot", "drop"), ("robot", "unknown"), ("all", "normal;rm"),
                         (None, "normal"), ("robot", None)):
        with pytest.raises(LabControlError):
            controller.set_modes(device, mode)
    assert not empty.exists()
    active, factory, *_ = lab
    active.set_modes("all", "alarm")
    assert set(active.status()["modes"].values()) == {"alarm"}
    active.restore_normal()
    assert mode_bytes(active) == dict.fromkeys(DEVICES, b"normal\n")
    assert factory.calls == []
    assert list((active.root / "sims" / "modes").glob(".*.tmp")) == []


def test_failed_all_mode_change_rolls_back_original_bytes(lab, monkeypatch):
    controller, *_ = lab
    original = mode_bytes(controller)
    path = controller.root / "sims" / "modes" / "chiller.txt"
    path.write_bytes("alarm\n".encode("utf-16"))
    original["chiller"] = path.read_bytes()
    assert controller.status()["modes"]["chiller"] == "alarm"
    write = controller._atomic_write
    failed_once = [False]

    def fail_cleaner(destination, content):
        if destination.name == "cleaner.txt" and not failed_once[0]:
            failed_once[0] = True
            raise OSError("cannot replace this mode")
        write(destination, content)

    monkeypatch.setattr(controller, "_atomic_write", fail_cleaner)
    with pytest.raises(LabControlError, match="모드를 바꾸지"):
        controller.set_modes("all", "drop")
    assert mode_bytes(controller) == original
    assert list(path.parent.glob(".*.tmp")) == []


def test_checks_reject_running_equipment_and_external_ports(lab):
    controller, factory, _clock, _probes, blocked, _unready = lab
    controller.start_all()
    with pytest.raises(LabControlError, match="실습을 종료"):
        controller.run_checks()
    controller.stop_all()
    blocked.add(5003)
    with pytest.raises(LabControlError, match="실습을 종료"):
        controller.run_checks()
    assert all(name != "checks" for name, *_ in factory.calls)


@pytest.mark.parametrize("finish", ["success", "failure", "timeout"])
def test_checks_restore_modes_even_after_a_test_changes_them(lab, finish):
    controller, factory, clock, _probes, _blocked, _unready = lab
    directory = controller.root / "sims" / "modes"
    (directory / "chiller.txt").write_bytes("alarm\n".encode("utf-16"))
    (directory / "robot.txt").unlink()
    originals = {path.name: path.read_bytes() for path in directory.iterdir()}

    def interrupt_after_test_write():
        (directory / "chiller.txt").write_bytes(b"normal\n")
        (directory / "robot.txt").write_bytes(b"drop\n")

    behavior = {"on_wait": interrupt_after_test_write, "output": "test output\n"}
    if finish == "timeout":
        behavior["ignore_terminate"] = True
        controller._checks_timeout = 3.0
    else:
        behavior["finish_on_wait"] = 0 if finish == "success" else 1
    factory.behaviors["checks"] = behavior
    result = controller.run_checks()
    assert result["timed_out"] is (finish == "timeout")
    assert result["returncode"] == {"success": 0, "failure": 1, "timeout": -9}[finish]
    assert "test output" in result["output"]
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == originals
    assert not controller.status()["checks"]["owned"]
    command = factory.calls[0][1]
    assert command == [sys.executable, "-u", "-m", "pytest", "tests",
                       "00_baseline/task_B", "exercises/03", "-q"]
    if finish == "timeout":
        assert clock.now <= 3
        assert ("group", "checks", signal.SIGTERM) in factory.events
        assert ("group", "checks", signal.SIGKILL) in factory.events


def test_check_restoration_failure_is_visible_instead_of_reporting_success(lab, monkeypatch):
    controller, factory, *_ = lab
    factory.behaviors["checks"] = {"finish_on_wait": 0, "output": "passed\n"}

    def cannot_restore(_path, _content):
        raise OSError("read-only storage")

    monkeypatch.setattr(controller, "_atomic_write", cannot_restore)
    with pytest.raises(LabControlError, match="원래 모드를 복원하지 못했습니다"):
        controller.run_checks()


def test_check_output_is_bounded_and_mode_changes_wait_until_checks_finish(lab):
    controller, factory, *_ = lab
    entered, release, mode_done = threading.Event(), threading.Event(), threading.Event()
    errors = []

    def wait_for_release():
        entered.set()
        assert release.wait(2)

    factory.behaviors["checks"] = {
        "finish_on_wait": 1, "on_wait": wait_for_release, "output": "x" * 100_000 + "\n",
    }
    result = {}

    def inspect():
        try:
            result.update(controller.run_checks())
        except Exception as exc:
            errors.append(exc)

    def change_mode():
        try:
            controller.set_modes("robot", "drop")
            mode_done.set()
        except Exception as exc:
            errors.append(exc)

    checker = threading.Thread(target=inspect)
    setter = threading.Thread(target=change_mode)
    checker.start()
    assert entered.wait(2)
    setter.start()
    assert not mode_done.wait(0.05)
    assert mode_bytes(controller)["robot"] == b"normal\n"
    release.set()
    checker.join(2)
    setter.join(2)
    assert not checker.is_alive() and not setter.is_alive() and not errors
    assert mode_done.is_set() and mode_bytes(controller)["robot"] == b"drop\n"
    assert len(result["output"]) <= lab_control.MAX_OUTPUT
    assert len(controller.status()["log_tail"]) <= lab_control.MAX_OUTPUT
    assert (controller.root / ".runtime" / "dashboard.log").stat().st_size <= 131072


def test_process_lifetime_factory_keeps_ownership_object_across_cache_recreation(tmp_path):
    first = lab_control.get_controller(tmp_path, tmp_path / "data.db")
    second = lab_control.get_controller(str(tmp_path), str(tmp_path / "data.db"))
    assert first is second
    assert not tmp_path.joinpath(".runtime").exists()
    assert not tmp_path.joinpath("data.db").exists()
