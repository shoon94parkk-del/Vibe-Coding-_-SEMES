"""Collector tests use temporary SQLite databases and fake equipment only."""

from datetime import datetime, timedelta
import sqlite3
import threading
import time

import pytest

from collector.collector import Collector, DatabaseWriter, EquipmentWorker
from drivers.base import ConnectionLost, ProtocolError


def status(equipment="CHILLER-01", state="RUN"):
    return {
        "equipment": equipment, "state": state,
        "temp": 18.5 if equipment != "ROBOT-01" else None,
        "pressure": 101.3 if equipment == "CLEANER-01" else None,
        "alarm_code": "B201" if state == "ALARM" else None,
        "alarm_text": "Nozzle pressure low" if state == "ALARM" else None,
        "detail": "",
    }


class FakeDriver:
    def __init__(self, equipment="CHILLER-01", outcomes=None, delay=0.0):
        self.equipment = equipment
        self.outcomes = list(outcomes or [status(equipment)])
        self.delay = delay
        self.connect_count = self.close_count = self.read_count = 0

    def connect(self):
        self.connect_count += 1

    def read_status(self):
        self.read_count += 1
        if self.delay:
            time.sleep(self.delay)
        item = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(item, Exception):
            raise item
        return dict(item)

    def close(self):
        self.close_count += 1


def test_wal_and_alarm_transition_persist_across_restart(tmp_path):
    db = tmp_path / "fab.db"
    now = datetime.now()
    writer = DatabaseWriter(db, now=now)
    assert writer.connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    for state in ("RUN", "ALARM", "ALARM", "RUN", "ALARM"):
        writer.write_samples([status("CLEANER-01", state)], now)
    assert writer.connection.execute("SELECT COUNT(*) FROM alarms").fetchone()[0] == 2
    writer.close()
    writer = DatabaseWriter(db, now=now)
    writer.write_samples([status("CLEANER-01", "ALARM")], now)
    assert writer.connection.execute("SELECT COUNT(*) FROM alarms").fetchone()[0] == 2
    writer.close()


def test_cleanup_removes_only_old_readings_not_alarms(tmp_path):
    db = tmp_path / "fab.db"
    now = datetime(2026, 12, 16, 15, 0, 0)
    writer = DatabaseWriter(db, now=now)
    writer.write_samples([status("CLEANER-01", "ALARM")], now - timedelta(hours=2))
    writer.write_samples([status()], now - timedelta(hours=1))
    writer.write_samples([status()], now)
    writer.close()
    writer = DatabaseWriter(db, now=now)
    assert writer.removed_readings == 1
    assert writer.connection.execute("SELECT COUNT(*) FROM readings").fetchone()[0] == 2
    assert writer.connection.execute("SELECT COUNT(*) FROM alarms").fetchone()[0] == 1
    writer.close()


def test_retention_keeps_alarm_transition_memory_across_long_restart(tmp_path):
    db = tmp_path / "fab.db"
    now = datetime(2026, 12, 16, 15, 0, 0)
    writer = DatabaseWriter(db, now=now - timedelta(hours=2))
    writer.write_samples([status("CLEANER-01", "ALARM")], now - timedelta(hours=2))
    writer.close()
    writer = DatabaseWriter(db, now=now)
    try:
        assert writer.removed_readings == 1
        writer.write_samples([status("CLEANER-01", "ALARM")], now)
        assert writer.connection.execute("SELECT COUNT(*) FROM alarms").fetchone()[0] == 1
    finally:
        writer.close()


def test_failure_closes_only_that_driver_and_recovers_on_next_poll():
    driver = FakeDriver("ROBOT-01", [ConnectionLost("drop"), status("ROBOT-01")])
    worker = EquipmentWorker(driver, threading.Event())
    worker.poll_once()
    assert worker.snapshot()["state"] == "OFFLINE"
    assert driver.close_count == 1
    worker.poll_once()
    assert worker.snapshot()["state"] == "RUN"
    assert driver.connect_count == 2


def test_stale_worker_does_not_present_old_measurement_as_connected():
    driver = FakeDriver()
    worker = EquipmentWorker(driver, threading.Event(), max_age=2.5)
    worker.poll_once()
    stale = worker.snapshot(time.monotonic() + 3)
    assert stale["state"] == "OFFLINE" and stale["temp"] is None


def test_slow_device_does_not_block_other_polling_or_snapshot_writes(tmp_path):
    fast = FakeDriver()
    slow = FakeDriver("ROBOT-01", delay=0.22)
    collector = Collector(tmp_path / "fab.db", [fast, slow], interval=0.03,
                          stats_interval=0.05, max_sample_age=0.06)
    collector.run(duration=0.14)
    assert fast.read_count >= 3
    assert slow.read_count == 1
    assert all(not worker.is_alive() for worker in collector.workers)
    assert fast.close_count >= 1 and slow.close_count >= 1
    with sqlite3.connect(tmp_path / "fab.db") as conn:
        rows = conn.execute("SELECT equipment, state, connected FROM readings").fetchall()
    assert sum(item[0] == "CHILLER-01" and item[2] == 1 for item in rows) >= 3
    assert sum(item[0] == "ROBOT-01" and item[1:] == ("OFFLINE", 0) for item in rows) >= 3
    assert collector.counts["CHILLER-01"]["failed"] == 0
    assert collector.counts["ROBOT-01"]["failed"] >= 3


def test_malformed_status_becomes_offline_without_losing_other_workers():
    driver = FakeDriver(outcomes=[{"equipment": "CHILLER-01", "state": "BAD"}])
    worker = EquipmentWorker(driver, threading.Event())
    worker.poll_once()
    result = worker.snapshot()
    assert result["state"] == "OFFLINE"
    assert "ProtocolError" in result["detail"]


def test_database_batch_is_atomic_on_invalid_status(tmp_path):
    writer = DatabaseWriter(tmp_path / "fab.db")
    with pytest.raises(ProtocolError):
        writer.write_samples([status(), {"equipment": "ROBOT-01"}])
    assert writer.connection.execute("SELECT COUNT(*) FROM readings").fetchone()[0] == 0
    assert writer.previous_states == {}
    writer.close()


def test_signal_handler_does_not_take_the_event_lock(tmp_path, monkeypatch):
    collector = Collector(tmp_path / "fab.db", [FakeDriver()])
    def forbidden():
        pytest.fail("신호 핸들러는 Event.set 잠금을 다시 잡으면 안 됩니다.")
    monkeypatch.setattr(collector.stop_event, "set", forbidden)
    collector.stop(2, None)
    assert collector._stop_requested


def test_socket_cleanup_stays_in_the_owning_worker(tmp_path):
    class RecordingDriver(FakeDriver):
        def __init__(self):
            super().__init__()
            self.close_threads = []

        def close(self):
            self.close_threads.append(threading.current_thread().name)
            super().close()

    driver = RecordingDriver()
    collector = Collector(tmp_path / "fab.db", [driver], interval=.02)
    collector.run(duration=.05)
    assert driver.close_threads
    assert set(driver.close_threads) == {"collector-CHILLER-01"}
