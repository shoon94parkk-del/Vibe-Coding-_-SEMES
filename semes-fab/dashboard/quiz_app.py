"""Compatibility entry point: open the integrated dashboard on its quiz page."""

from pathlib import Path
import sys

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.app import main


if "monitor_view" not in st.session_state:
    st.session_state["monitor_view"] = "진단 퀴즈"
main()
