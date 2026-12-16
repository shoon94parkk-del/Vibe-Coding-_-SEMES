"""Poll independent equipment workers and write one SQLite snapshot per second.

Run from the project root: python -m collector.collector
The main thread owns the only writing database connection. Device workers own
their sockets; reconnecting one device never blocks another device's polling.
"""

import argparse
from datetime import datetime, timedelta
import math
import os
from pathlib import Path
import signal
import sqlite3
import sys
import threading
import time

from drivers.base import DriverError, ProtocolError
from drivers.status_check import validate_status


ROOT = Path(__file__).resolve().parents[1]
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    ts TEXT NOT NULL,
    equipment TEXT NOT NULL,
    state TEXT NOT NULL,
    temp REAL,
    pressure REAL,
    detail TEXT,
    connected INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS alarms (
    ts TEXT NOT NULL,
    equipment TEXT NOT NULL,
    code TEXT NOT NULL,
    message TEXT
);
CREATE INDEX IF NOT EXISTS readings_equipment_ts
    ON readings(equipment, ts);
CREATE INDEX IF NOT EXISTS readings_ts ON readings(ts);
CREATE INDEX IF NOT EXISTS alarms_equipment_ts ON alarms(equipment, ts);
"""


def offline_status(equipment, detail):
    return {
        "equipment": equipment, "state": "OFFLINE", "temp": None,
        "pressure": None, "alarm_code": None, "alarm_text": None,
        "detail": detail,
    }


class DatabaseWriter:
    """The caller must use this object only from the thread that created it."""

    def __init__(self, path, now=None):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(self.path), timeout=5.0)
        try:
            self.connection.execute("PRAGMA journal_mode=WAL")
            self.connection.execute("PRAGMA busy_timeout=5000")
            self.connection.executescript(SCHEMA)
            # Preserve the last observed state before retention removes old rows.
            self.previous_states = dict(self.connection.execute(
                "SELECT equipment, state FROM readings WHERE rowid IN "
                "(SELECT MAX(rowid) FROM readings GROUP BY equipment)"
            ))
            cutoff = ((now or datetime.now()) - timedelta(hours=1)).strftime(TIME_FORMAT)
            with self.connection:
                cursor = self.connection.execute("DELETE FROM readings WHERE ts < ?", (cutoff,))
                self.removed_readings = cursor.rowcount
        except Exception:
            self.connection.close()
            raise

    def write_samples(self, statuses, when=None):
        """Write a common-timestamp batch; update transition state after commit."""
        timestamp = (when or datetime.now()).strftime(TIME_FORMAT)
        previous = dict(self.previous_states)
        with self.connection:
            for status in statuses:
                problems = validate_status(status)
                if problems:
                    raise ProtocolError("; ".join(problems))
                equipment, state = status["equipment"], status["state"]
                self.connection.execute(
                    "INSERT INTO readings "
                    "(ts, equipment, state, temp, pressure, detail, connected) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (timestamp, equipment, state, status["temp"], status["pressure"],
                     status["detail"], int(state != "OFFLINE")),
                )
                if state == "ALARM" and previous.get(equipment) != "ALARM":
                    self.connection.execute(
                        "INSERT INTO alarms (ts, equipment, code, message) VALUES (?, ?, ?, ?)",
                        (timestamp, equipment, status["alarm_code"] or "UNKNOWN",
                         status["alarm_text"] or "Alarm without a description"),
                    )
                previous[equipment] = state
        self.previous_states = previous

    def close(self):
        self.connection.close()


class EquipmentWorker(threading.Thread):
    """One socket owner; publishes completed results without touching SQLite."""

    def __init__(self, driver, stop_event, interval=1.0, max_age=2.5):
        super().__init__(name=f"collector-{driver.equipment}", daemon=False)
        self.driver = driver
        self.stop_event = stop_event
        self.interval = interval
        self.max_age = max_age
        self._lock = threading.Lock()
        self._latest = None
        self._observed_at = None
        self._connected = False

    def _publish(self, status):
        with self._lock:
            self._latest = dict(status)
            self._observed_at = time.monotonic()

    def snapshot(self, now=None):
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._latest is None:
                return offline_status(self.driver.equipment, "첫 응답 대기 중")
            if now - self._observed_at > self.max_age:
                return offline_status(self.driver.equipment, "응답 갱신 지연 / 재연결 중")
            return dict(self._latest)

    def close_driver(self):
        try:
            self.driver.close()
        except Exception as exc:
            print(f"{self.driver.equipment}: 연결 정리 오류: {exc}", file=sys.stderr, flush=True)
        self._connected = False

    def poll_once(self):
        try:
            if not self._connected:
                self.driver.connect()
                self._connected = True
            status = self.driver.read_status()
            problems = validate_status(status)
            if isinstance(status, dict) and status.get("equipment") != self.driver.equipment:
                problems.append("응답 장비 ID가 드라이버 ID와 다릅니다.")
            if problems:
                raise ProtocolError("; ".join(problems))
            self._publish(status)
        except DriverError as exc:
            self.close_driver()
            self._publish(offline_status(self.driver.equipment, f"{type(exc).__name__}: {exc}"))
        except Exception as exc:
            # Keep other devices running, but make an unexpected coding error visible.
            self.close_driver()
            self._publish(offline_status(self.driver.equipment, f"수집 오류 {type(exc).__name__}: {exc}"))
            print(f"{self.driver.equipment}: 예상하지 못한 수집 오류: {exc}", file=sys.stderr, flush=True)

    def run(self):
        try:
            while not self.stop_event.is_set():
                started = time.monotonic()
                self.poll_once()
                self.stop_event.wait(max(0.0, self.interval - (time.monotonic() - started)))
        finally:
            self.close_driver()


def make_drivers(stop_event):
    # Lazy imports keep database/report tests independent from simulator startup.
    from drivers.chiller import ChillerDriver
    from drivers.cleaner import CleanerDriver
    from drivers.robot import RobotDriver
    return [ChillerDriver(stop_event=stop_event), CleanerDriver(stop_event=stop_event),
            RobotDriver(stop_event=stop_event)]


class Collector:
    def __init__(self, db_path=None, drivers=None, *, interval=1.0,
                 stats_interval=10.0, stop_event=None, max_sample_age=2.5):
        for name, value in (("interval", interval), ("stats_interval", stats_interval),
                            ("max_sample_age", max_sample_age)):
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive")
        self.db_path = Path(db_path or os.environ.get("SEMES_DB_PATH", ROOT / "fab.db"))
        self.interval, self.stats_interval = interval, stats_interval
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self._stop_requested = False
        self.drivers = list(drivers) if drivers is not None else make_drivers(self.stop_event)
        if not self.drivers or len({d.equipment for d in self.drivers}) != len(self.drivers):
            raise ValueError("Provide at least one driver with distinct equipment IDs")
        self.workers = [EquipmentWorker(d, self.stop_event, interval, max_sample_age)
                        for d in self.drivers]
        self.counts = {d.equipment: {"collected": 0, "failed": 0} for d in self.drivers}

    def print_stats(self):
        success = sum(row["collected"] for row in self.counts.values())
        failed = sum(row["failed"] for row in self.counts.values())
        details = "; ".join(
            f"{equipment} 수집 {counts['collected']} / 실패 {counts['failed']}"
            for equipment, counts in self.counts.items()
        )
        print(f"수집 {success}건 / 실패 {failed}건 ({details})", flush=True)

    def stop(self, *_args):
        # Signal handlers must not acquire Event's non-reentrant lock.
        self._stop_requested = True

    def run(self, duration=None):
        if duration is not None and (not math.isfinite(duration) or duration <= 0):
            raise ValueError("duration must be positive")
        writer = DatabaseWriter(self.db_path)
        print(f"1시간 이전 readings {writer.removed_readings}건 삭제 / DB: {writer.path}", flush=True)
        started_workers = []
        try:
            for worker in self.workers:
                if self._stop_requested:
                    break
                worker.start()
                started_workers.append(worker)
            started = time.monotonic()
            next_tick = started + self.interval
            next_stats = started + self.stats_interval
            finish = None if duration is None else started + duration
            while not self.stop_event.is_set() and not self._stop_requested:
                now = time.monotonic()
                if now >= next_tick:
                    statuses = [worker.snapshot(now) for worker in self.workers]
                    writer.write_samples(statuses, datetime.now())
                    for status in statuses:
                        key = "failed" if status["state"] == "OFFLINE" else "collected"
                        self.counts[status["equipment"]][key] += 1
                    next_tick = now + self.interval
                if now >= next_stats:
                    self.print_stats()
                    next_stats = now + self.stats_interval
                if finish is not None and now >= finish:
                    break
                wait_for = min(0.2, max(0.0, next_tick - now))
                if finish is not None:
                    wait_for = min(wait_for, max(0.0, finish - now))
                self.stop_event.wait(wait_for)
        finally:
            self.stop_event.set()
            # Workers own their sockets and buffers. The one-second I/O deadline
            # and cancellable reconnect waits let each worker close itself safely.
            for worker in started_workers:
                worker.join()
            writer.close()
            self.print_stats()
            print("수집기 종료: 장비 연결과 DB를 닫았습니다.", flush=True)


def positive_seconds(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("양수인 초 단위를 입력하세요.")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description="가상 장비 3종을 수집해 fab.db에 기록합니다.")
    parser.add_argument("--db", type=Path, default=None, help="DB 경로 (기본: 프로젝트의 fab.db)")
    parser.add_argument("--duration", type=positive_seconds, default=None,
                        help="지정한 초 동안만 수집 (생략하면 Ctrl+C까지)")
    args = parser.parse_args(argv)
    collector = Collector(db_path=args.db)
    previous = {}
    try:
        handled_signals = [signal.SIGINT, signal.SIGTERM]
        if os.name == "nt":
            handled_signals.append(signal.SIGBREAK)
        for signum in handled_signals:
            previous[signum] = signal.signal(signum, collector.stop)
        collector.run(duration=args.duration)
        return 0
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"수집기 오류: {exc}", file=sys.stderr)
        return 1
    finally:
        collector.stop()
        for signum, handler in previous.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    sys.exit(main())
