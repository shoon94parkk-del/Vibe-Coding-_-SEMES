"""Local lab controls, read-only monitoring, and diagnosis quizzes."""

from datetime import datetime
import html
import os
from pathlib import Path
import sqlite3
import sys

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.data import EQUIPMENT, ReadStore, collection_is_stale, readings_csv


@st.cache_resource(show_spinner=False)
def get_store(path):
    return ReadStore(path)


def render_card(equipment, row):
    state = row["state"] if row else "OFFLINE"
    label = "연결 끊김" if state == "OFFLINE" else state
    color = {"RUN": "#17804a", "ALARM": "#bc2838", "IDLE": "#687684", "OFFLINE": "#687684"}.get(state, "#687684")
    temp = "—" if not row or row["temp"] is None else f"{row['temp']:.1f} ℃"
    pressure = "—" if not row or row["pressure"] is None else f"{row['pressure']:.1f} kPa"
    detail = row.get("detail") or "" if row else "수집 데이터 없음"
    timestamp = row["ts"] if row else "아직 수집되지 않았습니다"
    st.markdown(
        '<section style="border:1px solid #d8dee6;border-radius:12px;padding:18px;min-height:220px">'
        f'<div style="font-size:15px;font-weight:600">{html.escape(equipment)}</div>'
        f'<div style="color:{color};font-size:27px;font-weight:700;margin:8px 0">{html.escape(label)}</div>'
        f'<div>온도 <strong>{temp}</strong> · 압력 <strong>{pressure}</strong></div>'
        f'<div style="margin-top:10px;font-size:13px;overflow-wrap:anywhere">{html.escape(detail)}</div>'
        f'<div style="margin-top:10px;color:#687684;font-size:12px">{html.escape(timestamp)}</div>'
        '</section>', unsafe_allow_html=True,
    )


def render_charts(rows):
    connected = [row for row in rows if row["connected"] == 1]
    frame = pd.DataFrame(connected)
    left, right = st.columns(2)
    with left:
        st.subheader("온도 · 최근 10분")
        if not frame.empty and frame["temp"].notna().any():
            temperature = frame[frame["temp"].notna()].copy()
            temperature["ts"] = pd.to_datetime(temperature["ts"])
            temperature = temperature.rename(columns={"ts": "시각", "temp": "온도(℃)", "equipment": "장비"})
            st.line_chart(temperature, x="시각", y="온도(℃)", color="장비")
        else:
            st.info("최근 온도 측정값이 없습니다.")
    with right:
        st.subheader("압력 · 최근 10분")
        if not frame.empty and frame["pressure"].notna().any():
            pressure = frame[(frame["equipment"] == "CLEANER-01") & frame["pressure"].notna()].copy()
            pressure["ts"] = pd.to_datetime(pressure["ts"])
            pressure = pressure.rename(columns={"ts": "시각", "pressure": "압력(kPa)"})
            st.line_chart(pressure, x="시각", y="압력(kPa)")
        else:
            st.info("최근 압력 측정값이 없습니다.")


@st.fragment(run_every="2s")
def live_view(selected, db_path):
    observed = datetime.now()
    try:
        snapshot = get_store(db_path).snapshot(selected, now=observed)
    except (FileNotFoundError, OSError, sqlite3.Error) as exc:
        st.warning("수집 데이터를 읽을 수 없습니다. 위의 ‘실습 시작’을 누른 뒤 잠시 기다려 주세요.")
        st.caption(f"DB: {db_path} · {exc}")
        if selected:
            for column, equipment in zip(st.columns(len(selected)), selected):
                with column:
                    render_card(equipment, None)
        return

    if collection_is_stale(snapshot["last_ts"], observed):
        st.warning("수집 데이터가 5초 이상 갱신되지 않았습니다. 수집기 실행 상태를 확인하세요.")
    else:
        st.caption(f"마지막 수집: {snapshot['last_ts']} · 2초마다 새로고침")

    if not selected:
        st.info("왼쪽에서 확인할 장비를 선택하세요.")
        return
    for column, equipment in zip(st.columns(len(selected)), selected):
        with column:
            render_card(equipment, snapshot["latest"].get(equipment))
    st.write("")
    render_charts(snapshot["readings"])
    st.subheader("최근 알람 20건")
    alarms = pd.DataFrame(snapshot["alarms"], columns=["ts", "equipment", "code", "message"])
    alarms = alarms.rename(columns={"ts": "시각", "equipment": "장비", "code": "코드", "message": "내용"})
    st.dataframe(alarms, hide_index=True)
    st.download_button(
        "최근 10분 기록 CSV 다운로드",
        data=readings_csv(snapshot["readings"]),
        file_name=f"readings_{observed:%Y%m%d_%H%M%S}.csv",
        mime="text/csv; charset=utf-8", key="readings_csv",
    )


def main():
    st.set_page_config(page_title="SEMES 가상 장비 모니터", page_icon="🏭", layout="wide")
    view = st.sidebar.radio(
        "화면", ("실시간 모니터", "실습 제어", "진단 퀴즈", "검사·로그"), key="monitor_view",
    )
    from dashboard.control_view import get_controller, render_checks, render_exit_button, render_lab_controls, render_quick_controls
    db_path = str(Path(os.environ.get("SEMES_DB_PATH", ROOT / "fab.db")).expanduser().resolve())
    if os.environ.get("CODESPACES") == "true":
        st.sidebar.link_button("클라우드 중지 화면 열기", "https://github.com/codespaces")
        st.sidebar.caption("실습을 마치면 위 화면에서 ⋯ → Stop codespace를 선택하세요.")
    render_exit_button(str(ROOT), db_path)
    if view == "진단 퀴즈":
        from dashboard.quiz import render_quiz
        render_quiz()
        return
    controller = get_controller(str(ROOT), db_path)
    if view == "실습 제어":
        render_lab_controls(controller)
        return
    if view == "검사·로그":
        render_checks(controller)
        return
    st.title("SEMES 가상 장비 모니터")
    st.caption("장비 상태와 측정 추이 · 교육용 가상 데이터")
    render_quick_controls(controller)
    selected = st.sidebar.multiselect("표시할 장비", EQUIPMENT, default=list(EQUIPMENT), key="equipment_filter")
    st.sidebar.caption("선택한 장비의 카드·차트·알람·CSV를 함께 표시합니다.")
    live_view(tuple(selected), db_path)


if __name__ == "__main__":
    main()
