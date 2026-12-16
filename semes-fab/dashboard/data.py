"""Read-only SQLite queries shared by the dashboard, mini app and report."""

import csv
from datetime import datetime, timedelta
import io
from pathlib import Path
import sqlite3
import threading


EQUIPMENT = ("CHILLER-01", "CLEANER-01", "ROBOT-01")
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
READING_COLUMNS = ("ts", "equipment", "state", "temp", "pressure", "detail", "connected")
CSV_HEADERS = ("시각", "장비", "상태", "온도(℃)", "압력(kPa)", "상세", "연결")


def selected_equipment(equipment):
    selected = tuple(dict.fromkeys(equipment))
    if any(item not in EQUIPMENT for item in selected):
        raise ValueError("Unknown equipment ID")
    return selected


def collection_is_stale(last_ts, now=None, threshold=5.0):
    if not last_ts:
        return True
    try:
        last = datetime.strptime(last_ts, TIME_FORMAT)
    except (TypeError, ValueError):
        return True
    return ((now or datetime.now()) - last).total_seconds() >= threshold


def readings_csv(rows):
    """An Excel-friendly UTF-8 BOM, with the same rows shown by the filter."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(CSV_HEADERS)
    for row in rows:
        writer.writerow([row.get(name) for name in READING_COLUMNS])
    return output.getvalue().encode("utf-8-sig")


class ReadStore:
    """A cacheable connection protected by a lock for multiple UI sessions."""

    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        if not self.path.is_file():
            raise FileNotFoundError(self.path)
        self.connection = sqlite3.connect(
            self.path.as_uri() + "?mode=ro", uri=True, timeout=1.0,
            check_same_thread=False, isolation_level=None,
        )
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA query_only=ON")
        self._lock = threading.RLock()

    def snapshot(self, equipment=EQUIPMENT, *, minutes=10, now=None, alarm_limit=20):
        selected = selected_equipment(equipment)
        if not isinstance(minutes, int) or not 1 <= minutes <= 60:
            raise ValueError("minutes must be an integer between 1 and 60")
        if not isinstance(alarm_limit, int) or not 1 <= alarm_limit <= 1000:
            raise ValueError("alarm_limit must be between 1 and 1000")
        observed = now or datetime.now()
        end = observed.strftime(TIME_FORMAT)
        start = (observed - timedelta(minutes=minutes)).strftime(TIME_FORMAT)
        result = {"observed_at": observed, "latest": {}, "readings": [], "alarms": [], "last_ts": None}
        with self._lock:
            self.connection.execute("BEGIN")
            try:
                result["last_ts"] = self.connection.execute(
                    "SELECT MAX(ts) FROM readings WHERE ts <= ?", (end,)
                ).fetchone()[0]
                for item in selected:
                    row = self.connection.execute(
                        "SELECT ts, equipment, state, temp, pressure, detail, connected "
                        "FROM readings WHERE equipment = ? AND ts <= ? "
                        "ORDER BY ts DESC, rowid DESC LIMIT 1", (item, end),
                    ).fetchone()
                    if row is not None:
                        result["latest"][item] = dict(row)
                if selected:
                    placeholders = ",".join("?" for _ in selected)
                    result["readings"] = [dict(row) for row in self.connection.execute(
                        "SELECT ts, equipment, state, temp, pressure, detail, connected "
                        f"FROM readings WHERE equipment IN ({placeholders}) AND ts >= ? AND ts <= ? "
                        "ORDER BY ts, rowid", (*selected, start, end),
                    )]
                    result["alarms"] = [dict(row) for row in self.connection.execute(
                        "SELECT ts, equipment, code, message "
                        f"FROM alarms WHERE equipment IN ({placeholders}) AND ts <= ? "
                        "ORDER BY ts DESC, rowid DESC LIMIT ?", (*selected, end, alarm_limit),
                    )]
                self.connection.execute("COMMIT")
            except Exception:
                self.connection.execute("ROLLBACK")
                raise
        return result

    def report(self, *, minutes=5, now=None):
        if not isinstance(minutes, int) or not 1 <= minutes <= 60:
            raise ValueError("minutes must be between 1 and 60")
        observed = now or datetime.now()
        end = observed.strftime(TIME_FORMAT)
        start = (observed - timedelta(minutes=minutes)).strftime(TIME_FORMAT)
        report = {item: {"equipment": item, "avg_temp": None, "offline_count": 0, "alarm_count": 0}
                  for item in EQUIPMENT}
        with self._lock:
            self.connection.execute("BEGIN")
            try:
                for row in self.connection.execute(
                    "SELECT equipment, AVG(CASE WHEN connected=1 THEN temp END) AS avg_temp, "
                    "SUM(CASE WHEN state='OFFLINE' THEN 1 ELSE 0 END) AS offline_count "
                    "FROM readings WHERE ts >= ? AND ts <= ? GROUP BY equipment", (start, end),
                ):
                    if row["equipment"] in report:
                        report[row["equipment"]].update(avg_temp=row["avg_temp"], offline_count=row["offline_count"])
                for row in self.connection.execute(
                    "SELECT equipment, COUNT(*) AS alarm_count FROM alarms "
                    "WHERE ts >= ? AND ts <= ? GROUP BY equipment", (start, end),
                ):
                    if row["equipment"] in report:
                        report[row["equipment"]]["alarm_count"] = row["alarm_count"]
                self.connection.execute("COMMIT")
            except Exception:
                self.connection.execute("ROLLBACK")
                raise
        return list(report.values())

    def close(self):
        with self._lock:
            self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
