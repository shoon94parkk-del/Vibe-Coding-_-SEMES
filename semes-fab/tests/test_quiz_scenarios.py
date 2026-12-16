"""Check the evidence and grading used by the fictional diagnosis exercises."""

from datetime import datetime
import json

import pytest

from dashboard.data import collection_is_stale
from drivers.chiller import ChillerDriver
from drivers.robot import RobotDriver
from drivers.status_check import validate_status
from training.scenarios import (
    CASES, EQUIPMENT, TEMPERATURE_FRAGMENTS, TIME_FORMAT, check_answer, get_case,
)


class FakeSocket:
    def __init__(self, chunks):
        self.chunks = list(chunks)
        self.sent = b""

    def sendall(self, data):
        self.sent += data

    def recv(self, size):
        return self.chunks.pop(0) if self.chunks else b""

    def close(self):
        pass


def latest(case):
    return {equipment: max(
        (row for row in case["readings"] if row["equipment"] == equipment),
        key=lambda row: row["ts"],
    ) for equipment in EQUIPMENT}


@pytest.mark.parametrize("case_id", [case["id"] for case in CASES])
def test_each_question_has_one_answer_and_feedback_for_every_choice(case_id):
    case = get_case(case_id)
    assert len({choice["id"] for choice in case["choices"]}) == 4
    outcomes = [check_answer(case_id, choice["id"]) for choice in case["choices"]]
    assert sum(result["correct"] for result in outcomes) == 1
    assert check_answer(case_id, case["answer"])["correct"] is True
    assert all(set(result) == {"correct", "feedback"} and result["feedback"] for result in outcomes)


def test_a_changed_copy_cannot_corrupt_the_next_learner_or_answer():
    original = get_case("case_02")
    changed = get_case("case_02")
    changed["readings"][0]["temp"] = -999.0
    changed["alarms"][0]["message"] = "altered"
    changed["choices"][0]["label"] = "altered"
    changed["answer"] = "not-a-choice"
    assert get_case("case_02") == original
    assert check_answer("case_02", original["answer"])["correct"] is True


def test_unknown_ids_fail_instead_of_giving_a_default_answer():
    for case_id in ("missing", None):
        with pytest.raises(ValueError):
            get_case(case_id)
        with pytest.raises(ValueError):
            check_answer(case_id, "a")
    for choice_id in ("missing", None):
        with pytest.raises(ValueError):
            check_answer("case_01", choice_id)


def test_fictional_records_obey_the_shared_status_contract_and_time_order():
    for case in CASES:
        observed = datetime.strptime(case["observed_at"], TIME_FORMAT)
        alarm_by_equipment = {row["equipment"]: row for row in case["alarms"]}
        assert len(case["hints"]) == 2
        for equipment in EQUIPMENT:
            rows = [row for row in case["readings"] if row["equipment"] == equipment]
            timestamps = [row["ts"] for row in rows]
            assert len(rows) >= 6 and timestamps == sorted(set(timestamps))
        for row in case["readings"]:
            assert datetime.strptime(row["ts"], TIME_FORMAT) <= observed
            assert row["connected"] == int(row["state"] != "OFFLINE")
            alarm = alarm_by_equipment.get(row["equipment"]) if row["state"] == "ALARM" else None
            status = {
                key: row[key] for key in ("equipment", "state", "temp", "pressure", "detail")
            }
            status.update(alarm_code=alarm["code"] if alarm else None,
                          alarm_text=alarm["message"] if alarm else None)
            assert validate_status(status) == [], (case["id"], row)
            if row["state"] == "OFFLINE":
                assert row["temp"] is None and row["pressure"] is None


def test_single_device_failures_and_hidden_mode_clues_are_consistent():
    for case_id, failed_equipment in (
        ("case_01", "ROBOT-01"), ("case_04", "CHILLER-01"), ("case_05", "CHILLER-01"),
    ):
        state = latest(get_case(case_id))
        assert {equipment for equipment, row in state.items() if row["connected"] == 0} == {failed_equipment}
    for case_id, secret in (("case_01", "drop"), ("case_04", "delay")):
        case = get_case(case_id)
        public_evidence = json.dumps(
            {key: case[key] for key in ("title", "situation", "question", "readings", "alarms", "logs")},
            ensure_ascii=False,
        )
        assert secret not in public_evidence
        assert secret in case["hints"][1] and secret in case["explanation"]


def test_c101_is_a_connected_coolant_alarm_with_elevated_temperature():
    case = get_case("case_02")
    row = latest(case)["CHILLER-01"]
    assert row["state"] == "ALARM" and row["connected"] == 1
    assert 21.0 <= row["temp"] <= 22.0
    assert case["alarms"] == [{
        "ts": "2026-12-16 14:05:27", "equipment": "CHILLER-01", "code": "C101",
        "message": "냉각수량 부족 (Coolant level low)",
    }]


def test_old_connected_records_are_stale_even_when_the_values_look_normal():
    case = get_case("case_03")
    observed = datetime.strptime(case["observed_at"], TIME_FORMAT)
    for row in latest(case).values():
        assert row["connected"] == 1 and row["state"] in {"RUN", "IDLE"}
        assert (observed - datetime.strptime(row["ts"], TIME_FORMAT)).total_seconds() == 25
        assert collection_is_stale(row["ts"], observed)


def test_fragment_example_is_read_as_18_5_by_the_completed_driver():
    case = get_case("case_05")
    assert "수정 전 연습용" in case["situation"]
    sock = FakeSocket(TEMPERATURE_FRAGMENTS)
    driver = ChillerDriver(sock=sock)
    try:
        assert driver.read_temp() == 18.5
        assert sock.sent == b"TEMP?\r\n"
    finally:
        driver.close()


def test_robot_movement_matches_shared_run_state_and_finishes_without_alarm():
    case = get_case("case_06")
    robot = [row for row in case["readings"] if row["equipment"] == "ROBOT-01"]
    moving = [row for row in robot if row["state"] == "RUN"]
    assert len(moving) == 2
    assert robot[-1]["state"] == "IDLE" and "PM1" in robot[-1]["detail"]
    start = datetime.strptime(moving[0]["ts"], TIME_FORMAT)
    finish = datetime.strptime(robot[-2]["ts"], TIME_FORMAT)
    assert (finish - start).total_seconds() == 2
    assert case["alarms"] == [] and all(row["connected"] == 1 and row["temp"] is None for row in robot)
    sock = FakeSocket([
        b'{"ok":true,"state":"MOVING","position":"LP1","wafer":false,"alarm":null}\n',
    ])
    driver = RobotDriver(sock=sock)
    try:
        assert driver.read_status()["state"] == moving[0]["state"] == "RUN"
    finally:
        driver.close()
