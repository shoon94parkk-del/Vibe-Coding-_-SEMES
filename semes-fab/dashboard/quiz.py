"""Beginner diagnosis exercises rendered entirely from fictional records."""

from datetime import datetime
import html

import pandas as pd
import streamlit as st

from training.scenarios import CASES, check_answer, get_case


CASE_IDS = tuple(case["id"] for case in CASES)
CASE_LABELS = {case["id"]: f"{index + 1}번 · {case['title']}"
               for index, case in enumerate(CASES)}
EQUIPMENT_LABELS = {
    "CHILLER-01": "칠러 · 냉각 장치",
    "CLEANER-01": "세정 장비",
    "ROBOT-01": "이송 로봇",
}
STATE_LABELS = {
    "RUN": "가동 중", "IDLE": "대기", "ALARM": "알람", "OFFLINE": "연결 끊김",
}


def _new_record():
    return {"hints": 0, "last_answer": None, "attempts": 0,
            "solved": False, "revealed": False, "independent": False}


def _reset():
    for key in list(st.session_state):
        if key.startswith("quiz_choice_"):
            del st.session_state[key]
    st.session_state["quiz_progress"] = {}
    st.session_state["quiz_case_id"] = CASE_IDS[0]


def _next_case(case_id):
    index = CASE_IDS.index(case_id)
    st.session_state["quiz_case_id"] = CASE_IDS[(index + 1) % len(CASE_IDS)]


def _show_hint(case_id):
    record = st.session_state["quiz_progress"].setdefault(case_id, _new_record())
    record["hints"] = min(record["hints"] + 1, len(get_case(case_id)["hints"]))


def _latest(readings):
    latest = {}
    for row in readings:
        equipment = row["equipment"]
        if equipment not in latest or row["ts"] >= latest[equipment]["ts"]:
            latest[equipment] = row
    return latest


def _render_observations(case):
    observed = datetime.strptime(case["observed_at"], "%Y-%m-%d %H:%M:%S")
    st.caption(f"문제 속 현재 시각: {case['observed_at']} · 이 화면의 시간은 고정되어 있습니다.")
    latest = _latest(case["readings"])
    for column, equipment in zip(st.columns(3), EQUIPMENT_LABELS):
        with column:
            row = latest[equipment]
            state = row["state"]
            color = {"RUN": "#17804a", "IDLE": "#687684", "ALARM": "#bc2838",
                     "OFFLINE": "#687684"}.get(state, "#687684")
            age = int((observed - datetime.strptime(row["ts"], "%Y-%m-%d %H:%M:%S")).total_seconds())
            temperature = "—" if row["temp"] is None else f"{row['temp']:.1f} ℃"
            pressure = "—" if row["pressure"] is None else f"{row['pressure']:.1f} kPa"
            st.markdown(
                '<section style="border:1px solid #d8dee6;border-radius:12px;padding:16px;min-height:190px">'
                f'<strong>{html.escape(EQUIPMENT_LABELS[equipment])}</strong>'
                f'<div style="color:{color};font-size:24px;margin:8px 0">{html.escape(STATE_LABELS[state])}</div>'
                f'<div>온도 {temperature} · 압력 {pressure}</div>'
                f'<div style="margin-top:10px">마지막 기록: {age}초 전</div>'
                f'<div style="color:#687684;font-size:12px">{equipment} · {state}</div>'
                '</section>', unsafe_allow_html=True,
            )

    st.markdown("#### 통신·수집 기록")
    st.caption("아래 내용도 문제를 위해 만든 가상 기록입니다.")
    st.code("\n".join(case["logs"]), language="text")
    if case["alarms"]:
        alarms = pd.DataFrame(case["alarms"]).rename(
            columns={"ts": "시각", "equipment": "장비", "code": "코드", "message": "알람 내용"})
        st.dataframe(alarms, hide_index=True)

    with st.expander("수치가 어떻게 바뀌었는지 자세히 보기"):
        frame = pd.DataFrame(case["readings"])
        chart = frame[frame["connected"] == 1].copy()
        chart["ts"] = pd.to_datetime(chart["ts"])
        chart = chart.rename(columns={"ts": "시각", "equipment": "장비",
                                      "temp": "온도(℃)", "pressure": "압력(kPa)"})
        left, right = st.columns(2)
        with left:
            temperature = chart[chart["온도(℃)"].notna()]
            if not temperature.empty:
                st.caption("온도 변화")
                st.line_chart(temperature, x="시각", y="온도(℃)", color="장비")
        with right:
            pressure = chart[chart["압력(kPa)"].notna()]
            if not pressure.empty:
                st.caption("압력 변화")
                st.line_chart(pressure, x="시각", y="압력(kPa)", color="장비")
        history = frame.rename(columns={
            "ts": "기록 시각", "equipment": "장비", "state": "상태", "temp": "온도(℃)",
            "pressure": "압력(kPa)", "detail": "관찰 내용", "connected": "연결(1=정상)",
        })
        st.dataframe(history, hide_index=True)


def render_quiz():
    """Show a quiz without opening a database, socket or simulator mode file."""
    if "quiz_progress" not in st.session_state:
        st.session_state["quiz_progress"] = {}
    progress = st.session_state["quiz_progress"]

    st.title("장비 진단 퀴즈")
    st.caption("가상 데이터를 보고 이상한 점 찾기 → 힌트 확인 → 내 판단 확인")
    st.info("연습용으로 만든 가상 기록입니다. 시뮬레이터를 켜지 않고 바로 풀 수 있습니다.")
    case_id = st.sidebar.selectbox(
        "풀 문제", CASE_IDS, format_func=CASE_LABELS.__getitem__, key="quiz_case_id",
    )
    st.sidebar.button("기록 지우고 처음부터", on_click=_reset, key="quiz_reset")
    st.sidebar.caption("학습 기록은 현재 브라우저 연결에서만 유지됩니다.")
    case = get_case(case_id)
    record = progress.setdefault(case_id, _new_record())
    number = CASE_IDS.index(case_id) + 1
    st.subheader(f"문제 {number}. {case['title']}")
    st.caption(f"난이도: {case['difficulty']}")
    st.write(case["situation"])
    _render_observations(case)

    st.markdown("#### 내 판단")
    choice_ids = tuple(choice["id"] for choice in case["choices"])
    labels = {choice["id"]: choice["label"] for choice in case["choices"]}
    previous = record["last_answer"]
    selected = st.radio(
        case["question"], choice_ids,
        index=choice_ids.index(previous) if previous in choice_ids else None,
        format_func=labels.__getitem__, key=f"quiz_choice_{case_id}",
    )
    check, hint, reveal = st.columns(3)
    missing_answer = False
    with check:
        if st.button("내 판단 확인", type="primary", key=f"quiz_check_{case_id}"):
            if selected is None:
                missing_answer = True
            else:
                record["last_answer"] = selected
                record["attempts"] += 1
                result = check_answer(case_id, selected)
                if result["correct"]:
                    record["solved"] = True
                    if not record["revealed"]:
                        record["independent"] = True
    with hint:
        st.button("힌트 하나 보기", disabled=record["hints"] >= len(case["hints"]),
                  on_click=_show_hint, args=(case_id,), key=f"quiz_hint_{case_id}")
    with reveal:
        if st.button("정답·해설 보기", key=f"quiz_reveal_{case_id}"):
            record["revealed"] = True

    if missing_answer:
        st.warning("먼저 보기에서 하나를 골라주세요.")
    for index, text in enumerate(case["hints"][:record["hints"]], 1):
        st.info(f"힌트 {index}. {text}")
    if record["last_answer"] is not None:
        result = check_answer(case_id, record["last_answer"])
        st.caption(f"확인한 판단: {labels[record['last_answer']]}")
        if result["correct"]:
            st.success("잘 찾았습니다. " + result["feedback"])
        else:
            st.warning(result["feedback"])
            st.caption("기록을 다시 보거나 힌트를 확인한 뒤 다른 보기를 골라도 됩니다.")

    if record["solved"] or record["revealed"]:
        st.markdown("#### 정답과 이유")
        st.markdown(f"**{labels[case['answer']]}**")
        st.write(case["explanation"])
        st.markdown("#### 다음에 확인할 일")
        for index, step in enumerate(case["next_steps"], 1):
            st.write(f"{index}. {step}")

    completed = sum(item["solved"] or item["revealed"] for item in progress.values())
    independent = sum(item["independent"] for item in progress.values())
    st.progress(completed / len(CASE_IDS))
    st.caption(f"살펴본 문제 {completed}/{len(CASE_IDS)} · 정답을 보기 전에 맞힌 문제 {independent}개")
    st.button(
        "처음 문제로 돌아가기" if number == len(CASE_IDS) else "다음 문제 →",
        on_click=_next_case, args=(case_id,), key="quiz_next",
    )
    if completed == len(CASE_IDS):
        st.success("모든 문제를 살펴봤습니다. 이번에는 힌트 없이 다시 풀어보세요.")
    with st.expander("처음 보는 말이 있나요?"):
        st.markdown(
            "- **칠러**: 냉각수를 관리하는 장치\n"
            "- **드라이버**: 장비와 대화하고 응답을 읽는 프로그램\n"
            "- **수집기**: 장비 값을 주기적으로 받아 기록하는 프로그램\n"
            "- **시간 초과**: 정해진 시간 안에 응답을 다 받지 못한 상태\n"
            "- **통신 기록**: 요청·응답·시간을 적어 둔 자료\n"
            "- **CRLF**: 문자 응답 한 줄이 끝났다는 표시\n"
            "- **IDLE / MOVING**: 로봇이 대기 중 / 이동 중이라는 뜻"
        )
