"""Read-only data and Streamlit UI regression tests using temporary databases."""

from datetime import datetime, timedelta
from pathlib import Path
import sqlite3

import pytest

from collector.collector import DatabaseWriter
from dashboard.data import EQUIPMENT, ReadStore, collection_is_stale, readings_csv


ROOT = Path(__file__).resolve().parents[1]


def make_status(equipment="CHILLER-01", state="RUN", detail="가상 측정"):
    return {
        "equipment": equipment, "state": state, "temp": 18.5 if equipment != "ROBOT-01" else None,
        "pressure": 101.3 if equipment == "CLEANER-01" else None,
        "alarm_code": "B201" if state == "ALARM" else None,
        "alarm_text": "Nozzle pressure low" if state == "ALARM" else None,
        "detail": detail,
    }


def populate(db, now):
    writer = DatabaseWriter(db, now=now)
    writer.write_samples([make_status(item) for item in EQUIPMENT], now - timedelta(minutes=20))
    writer.write_samples([make_status(item) for item in EQUIPMENT], now - timedelta(minutes=2))
    writer.write_samples([make_status("CHILLER-01"), make_status("CLEANER-01", "ALARM"),
                          make_status("ROBOT-01", "OFFLINE")], now)
    writer.close()


def test_readonly_connection_cannot_create_missing_database_or_write(tmp_path):
    missing = tmp_path / "missing.db"
    with pytest.raises(FileNotFoundError):
        ReadStore(missing)
    assert not missing.exists()
    db = tmp_path / "fab.db"
    populate(db, datetime.now())
    with ReadStore(db) as reader:
        with pytest.raises(sqlite3.OperationalError):
            reader.connection.execute("DELETE FROM readings")


def test_snapshot_filter_recent_window_latest_alarm_and_csv(tmp_path):
    now = datetime(2026, 12, 16, 15, 0, 0)
    db = tmp_path / "fab.db"
    populate(db, now)
    with ReadStore(db) as reader:
        snapshot = reader.snapshot(["CLEANER-01"], now=now)
        assert set(snapshot["latest"]) == {"CLEANER-01"}
        assert snapshot["latest"]["CLEANER-01"]["state"] == "ALARM"
        assert len(snapshot["readings"]) == 2
        assert {row["equipment"] for row in snapshot["readings"]} == {"CLEANER-01"}
        assert len(snapshot["alarms"]) == 1
        empty = reader.snapshot([], now=now)
        assert empty["readings"] == [] and empty["latest"] == {} and empty["alarms"] == []
        assert empty["last_ts"] == now.strftime("%Y-%m-%d %H:%M:%S")
    data = readings_csv(snapshot["readings"])
    assert data.startswith(b"\xef\xbb\xbf")
    decoded = data.decode("utf-8-sig")
    assert "시각,장비,상태,온도(℃)" in decoded and "가상 측정" in decoded


def test_last_twenty_alarms_are_selected_before_display(tmp_path):
    now = datetime(2026, 12, 16, 15, 0, 0)
    db = tmp_path / "fab.db"
    populate(db, now)
    with sqlite3.connect(db) as conn:
        conn.executemany("INSERT INTO alarms VALUES (?, ?, ?, ?)", [
            ((now - timedelta(seconds=i)).strftime("%Y-%m-%d %H:%M:%S"), "CHILLER-01", f"C{i}", "test")
            for i in range(30)
        ])
    with ReadStore(db) as reader:
        alarms = reader.snapshot(["CHILLER-01"], now=now)["alarms"]
    assert len(alarms) == 20
    assert alarms[0]["code"] == "C0" and alarms[-1]["code"] == "C19"


def test_five_second_stale_boundary_and_report_counts(tmp_path):
    now = datetime(2026, 12, 16, 15, 0, 0)
    assert not collection_is_stale("2026-12-16 14:59:56", now)
    assert collection_is_stale("2026-12-16 14:59:55", now)
    assert collection_is_stale(None, now)
    db = tmp_path / "fab.db"
    populate(db, now)
    with ReadStore(db) as reader:
        rows = {row["equipment"]: row for row in reader.report(now=now)}
    assert rows["CHILLER-01"]["avg_temp"] == 18.5
    assert rows["ROBOT-01"]["offline_count"] == 1
    assert rows["CLEANER-01"]["alarm_count"] == 1


def test_ui_filter_cards_charts_alarms_and_rerun_selection(tmp_path, monkeypatch):
    streamlit = pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    db = tmp_path / "fab.db"
    populate(db, datetime.now())
    monkeypatch.setenv("SEMES_DB_PATH", str(db))
    streamlit.cache_resource.clear()
    app = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=20).run()
    assert not app.exception
    assert app.sidebar.multiselect[0].value == list(EQUIPMENT)
    cards = [item.value for item in app.markdown if "<section" in item.value]
    assert len(cards) == 3 and any("연결 끊김" in card for card in cards)
    app.sidebar.multiselect[0].set_value(["CLEANER-01"]).run()
    assert not app.exception
    cards = [item.value for item in app.markdown if "<section" in item.value]
    assert len(cards) == 1 and "CLEANER-01" in cards[0]
    assert set(app.dataframe[0].value["장비"]) == {"CLEANER-01"}
    assert len(app.get("vega_lite_chart")) == 2
    app.run()
    assert app.sidebar.multiselect[0].value == ["CLEANER-01"]
    streamlit.cache_resource.clear()


def test_ui_stopped_collector_warning_disappears_after_new_sample(tmp_path, monkeypatch):
    streamlit = pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    db = tmp_path / "fab.db"
    populate(db, datetime.now() - timedelta(seconds=10))
    monkeypatch.setenv("SEMES_DB_PATH", str(db))
    streamlit.cache_resource.clear()
    app = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=20).run()
    assert not app.exception
    assert any("5초 이상" in item.value for item in app.warning)
    writer = DatabaseWriter(db)
    writer.write_samples([make_status(item) for item in EQUIPMENT])
    writer.close()
    app.run()
    assert not app.exception and not app.warning
    streamlit.cache_resource.clear()


def test_mini_app_widgets_change_readonly_results(tmp_path, monkeypatch):
    streamlit = pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    db = tmp_path / "fab.db"
    populate(db, datetime.now())
    monkeypatch.setenv("SEMES_DB_PATH", str(db))
    streamlit.cache_resource.clear()
    app = AppTest.from_file(str(ROOT / "exercises" / "13" / "mini_app.py"), default_timeout=20).run()
    assert not app.exception and len(app.dataframe[0].value) == 2
    app.selectbox[0].set_value("ROBOT-01").run()
    assert set(app.dataframe[0].value["장비"]) == {"ROBOT-01"}
    app.slider[0].set_value(1).run()
    assert len(app.dataframe[0].value) == 1
    streamlit.cache_resource.clear()


def test_ui_missing_database_shows_instruction_without_creating_file(tmp_path, monkeypatch):
    streamlit = pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    db = tmp_path / "missing.db"
    monkeypatch.setenv("SEMES_DB_PATH", str(db))
    streamlit.cache_resource.clear()
    app = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=20).run()
    assert not app.exception and app.warning
    assert not db.exists()
    streamlit.cache_resource.clear()
