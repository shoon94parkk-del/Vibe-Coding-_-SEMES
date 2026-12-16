"""도구의 경계 동작을 실제 장비 없이 확인한다."""

import pytest

import run_all
from drivers.base import ConnectionLost, DeviceError
from tools import frame_dump, robot_route, watch_chiller


def test_run_all_selects_only_requested_devices():
    assert [item[0] for item in run_all.select_simulators(["--only", "chiller,robot"])] == [
        "chiller", "robot"]
    assert run_all.select_simulators([]) == run_all.SIMULATORS
    assert len(run_all.select_simulators(["--only", "robot,robot"])) == 1


@pytest.mark.parametrize("args", [["--only", "pump"], ["--only", ""],
                                 ["--only", "chiller,"], ["robot"], ["--only"]])
def test_run_all_bad_args_do_not_probe_or_launch(args, monkeypatch, capsys):
    def forbidden(*_args, **_kwargs):
        pytest.fail("잘못된 인자에서 포트 검사/프로세스 생성을 하면 안 됩니다.")
    monkeypatch.setattr(run_all, "check_ports", forbidden)
    monkeypatch.setattr(run_all.subprocess, "Popen", forbidden)
    assert run_all.main(args) == 1
    assert "사용법" in capsys.readouterr().err


@pytest.mark.parametrize("frame, description", [
    ("02 01 10 11 03", "STATUS 요청"),
    ("02 02 90 00 92 03", "STATUS 응답: IDLE"),
    ("02 02 90 01 93 03", "STATUS 응답: RUN"),
    ("02 01 11 10 03", "READ_SENSOR 요청"),
    ("02 05 91 00 FD 03 F5 9F 03", "온도 25.3℃, 압력 101.3kPa"),
    ("02 01 12 13 03", "READ_ALARM 요청"),
    ("02 03 92 00 00 91 03", "알람 없음"),
    ("02 02 EE 01 ED 03", "체크섬 오류"),
])
def test_frame_dump_handles_all_spec_examples(frame, description):
    assert description in frame_dump.describe_frame(bytes.fromhex(frame))


def test_frame_dump_reports_expected_and_received_checksum(capsys):
    assert frame_dump.main(["02 05 91 00 FD 03 F5 8F 03"]) == 1
    error = capsys.readouterr().err
    assert "기대값 0x9F" in error and "수신값 0x8F" in error


class WatchDriver:
    def __init__(self):
        self.values = iter([21.2, ConnectionLost("drop"), 18.5])
        self.closed = 0

    def connect(self):
        pass

    def read_temp(self):
        item = next(self.values)
        if isinstance(item, Exception):
            raise item
        return item

    def close(self):
        self.closed += 1


def test_temperature_warning_drop_and_recovery():
    output, waits = [], []
    driver = WatchDriver()
    watch_chiller.watch(driver, count=3, sleep_fn=waits.append, output=output.append)
    assert "[경고]" in output[0] and "[재연결]" in output[1] and "[정상]" in output[2]
    assert waits == [1.0, 3.0] and driver.closed == 2


class RouteDriver:
    def __init__(self, failure=None):
        self.destinations = []
        self.failure = failure
        self.closed = False

    def connect(self):
        pass

    def wait_until_idle(self):
        if self.failure:
            raise self.failure

    def move_and_wait(self, destination):
        self.destinations.append(destination)

    def close(self):
        self.closed = True


def test_route_completes_four_moves_and_closes():
    driver, output = RouteDriver(), []
    assert robot_route.run_route(driver, output.append) == 0
    assert driver.destinations == list(robot_route.ROUTE)
    assert "4단계 완료" in output[-1] and driver.closed


@pytest.mark.parametrize("reason", ["ALARM", "BUSY"])
def test_route_stops_on_device_error(reason):
    driver, output = RouteDriver(DeviceError(reason)), []
    assert robot_route.run_route(driver, output.append) == 1
    assert reason in output[-1] and driver.destinations == [] and driver.closed
