"""Exercise 13-1: changing either widget reruns a read-only query."""

from datetime import datetime
import os
from pathlib import Path
import sqlite3
import sys

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.data import EQUIPMENT, ReadStore


@st.cache_resource(show_spinner=False)
def get_store(path):
    return ReadStore(path)


def main():
    st.set_page_config(page_title="장비 기록 조회", layout="wide")
    st.title("장비 기록 조회")
    equipment = st.selectbox("장비", EQUIPMENT, key="mini_equipment")
    minutes = st.slider("조회 기간(분)", min_value=1, max_value=10, value=5, key="mini_minutes")
    db_path = str(Path(os.environ.get("SEMES_DB_PATH", ROOT / "fab.db")).expanduser().resolve())
    try:
        snapshot = get_store(db_path).snapshot((equipment,), minutes=minutes, now=datetime.now())
    except (OSError, sqlite3.Error) as exc:
        st.info("아직 수집 데이터를 읽을 수 없습니다. 수집기를 먼저 실행하세요.")
        st.caption(str(exc))
        return
    frame = pd.DataFrame(snapshot["readings"], columns=["ts", "equipment", "state", "temp", "pressure", "detail", "connected"])
    frame = frame.rename(columns={"ts": "시각", "equipment": "장비", "state": "상태", "temp": "온도(℃)",
                                  "pressure": "압력(kPa)", "detail": "상세", "connected": "연결"})
    st.caption(f"{equipment} · 최근 {minutes}분 · {len(frame)}건")
    st.dataframe(frame, hide_index=True)


if __name__ == "__main__":
    main()
