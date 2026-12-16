"""Run the self-contained quiz: streamlit run dashboard/quiz_app.py."""

from pathlib import Path
import sys

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.quiz import render_quiz


st.set_page_config(page_title="SEMES 장비 진단 퀴즈", page_icon="🔎", layout="wide")
render_quiz()
