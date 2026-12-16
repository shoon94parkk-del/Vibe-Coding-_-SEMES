"""Dashboard actions for the local educational lab."""

from pathlib import Path

import streamlit as st

from dashboard.lab_control import LabControlError, get_controller as get_lab_controller


DEVICES = ("all", "chiller", "cleaner", "robot")
DEVICE_LABELS = {"all": "장비 전체", "chiller": "칠러", "cleaner": "세정 장비", "robot": "로봇"}
MODE_LABELS = {
    "normal": "정상",
    "alarm": "알람 발생",
    "delay": "응답 지연 · 2초",
    "error": "장비 오류 응답",
    "drop": "연결 끊김",
}


@st.cache_resource(show_spinner=False)
def get_controller(root, db_path):
    return get_lab_controller(root=Path(root), db_path=Path(db_path))


def _perform(controller, operation, *args):
    labels = {
        "start_all": "장비와 수집기를 시작하고 있습니다.",
        "stop_all": "수집기와 장비를 종료하고 있습니다.",
        "start_collector": "수집을 다시 시작하고 있습니다.",
        "stop_collector": "수집을 멈추고 있습니다.",
        "set_modes": "실습 모드를 적용하고 있습니다.",
        "restore_normal": "모든 장비를 정상 모드로 복원하고 있습니다.",
    }
    try:
        with st.spinner(labels[operation]):
            message = getattr(controller, operation)(*args)
    except (LabControlError, OSError, ValueError) as exc:
        st.session_state["lab_notice"] = ("error", str(exc))
    else:
        st.session_state["lab_notice"] = ("success", message)
    st.rerun()


def _notice():
    notice = st.session_state.pop("lab_notice", None)
    if notice:
        level, message = notice
        getattr(st, level)(message)


def render_exit_button(root, db_path):
    if st.sidebar.button("대시보드 종료", key="lab_exit_dashboard"):
        from dashboard.shutdown import request_server_shutdown
        try:
            with st.spinner("실습과 대시보드를 종료하고 있습니다."):
                message = request_server_shutdown(get_controller(root, db_path))
        except (LabControlError, OSError, ValueError) as exc:
            st.error(str(exc))
        else:
            st.success(message)
            st.stop()


def _running(status):
    return any(item["running"] and item["owned"] for item in status["simulators"].values()) or (
        status["collector"]["running"] and status["collector"]["owned"]
    )


def render_quick_controls(controller, *, prefix="monitor"):
    status = controller.status()
    all_running = all(item["running"] for item in status["simulators"].values()) and status["collector"]["running"]
    start, normal, stop = st.columns(3)
    with start:
        if st.button("실습 시작", type="primary", disabled=all_running, key=f"{prefix}_start"):
            _perform(controller, "start_all")
    with normal:
        if st.button("모두 정상으로", key=f"{prefix}_normal"):
            _perform(controller, "restore_normal")
    with stop:
        if st.button("전체 종료", disabled=not _running(status), key=f"{prefix}_stop"):
            _perform(controller, "stop_all")
    _notice()


@st.fragment(run_every="2s")
def render_runtime_status(controller):
    status = controller.status()
    rows = []
    for device in ("chiller", "cleaner", "robot"):
        process = status["simulators"][device]
        mode = status["modes"].get(device, "normal")
        rows.append({
            "대상": DEVICE_LABELS[device],
            "실행 상태": "실행 중" if process["running"] else "멈춤",
            "현재 실습 모드": MODE_LABELS.get(mode, f"확인 필요: {mode}"),
        })
    rows.append({
        "대상": "데이터 수집기",
        "실행 상태": "수집 중" if status["collector"]["running"] else "멈춤",
        "현재 실습 모드": "장비 값을 기록",
    })
    st.dataframe(rows, hide_index=True)
    abnormal = [DEVICE_LABELS[name] for name, mode in status["modes"].items() if mode != "normal"]
    if abnormal:
        st.warning("장애 실습 설정이 남아 있습니다: " + ", ".join(abnormal))
    st.caption("이 대시보드에서 시작한 프로그램의 상태입니다. 2초마다 확인합니다.")


def render_lab_controls(controller):
    st.title("실습 제어")
    st.caption("시작부터 장애 설정과 복구까지 화면에서 진행합니다.")
    render_quick_controls(controller, prefix="lab")
    render_runtime_status(controller)
    st.subheader("장애 상황 만들기")
    left, right = st.columns(2)
    with left:
        device = st.selectbox("대상 장비", DEVICES, format_func=DEVICE_LABELS.__getitem__, key="lab_device")
    with right:
        mode = st.selectbox("실습 모드", tuple(MODE_LABELS), format_func=MODE_LABELS.__getitem__, key="lab_mode")
    if st.button("모드 적용", key="lab_apply_mode"):
        _perform(controller, "set_modes", device, mode)
    st.caption("모드 적용 후 ‘실시간 모니터’에서 상태·수치·알람 변화를 확인하세요.")

    st.subheader("수집 멈춤과 복구")
    status = controller.status()
    stopped = not status["collector"]["running"]
    ready = all(item["running"] and item["owned"] for item in status["simulators"].values())
    pause, resume = st.columns(2)
    with pause:
        if st.button("수집 잠시 멈춤", disabled=stopped, key="lab_pause"):
            _perform(controller, "stop_collector")
    with resume:
        if st.button("수집 다시 시작", disabled=not stopped or not ready, key="lab_resume"):
            _perform(controller, "start_collector")
    st.caption("수집을 멈추면 값이 갱신되지 않습니다. 모니터에서 오래된 기록을 구분하는 연습에 쓸 수 있습니다.")


@st.fragment(run_every="2s")
def render_logs(controller):
    status = controller.status()
    st.subheader("최근 조작 기록")
    if status["events"]:
        st.code("\n".join(status["events"]), language="text")
    else:
        st.info("아직 실행한 조작이 없습니다.")
    with st.expander("프로그램 기록 자세히 보기"):
        st.code(status["log_tail"] or "아직 프로그램 기록이 없습니다.", language="text")


def render_checks(controller):
    st.title("검사·로그")
    st.write("구현한 기능이 정상인지 검사하고, 실행 중 생긴 일을 확인합니다.")
    render_quick_controls(controller, prefix="checks")
    running = _running(controller.status())
    if running:
        st.info("‘전체 종료’를 누른 뒤 검사할 수 있습니다. 검사는 실습 설정을 잠시 바꾸어 확인합니다.")
    if st.button("전체 기능 검사", disabled=running, type="primary", key="lab_run_checks"):
        try:
            with st.spinner("기능을 검사하고 있습니다. 결과가 나올 때까지 기다려 주세요."):
                result = controller.run_checks()
        except (LabControlError, OSError, ValueError) as exc:
            st.session_state["lab_check_error"] = str(exc)
            st.session_state.pop("lab_check_result", None)
        else:
            st.session_state["lab_check_result"] = result
            st.session_state.pop("lab_check_error", None)
    if "lab_check_error" in st.session_state:
        st.error(st.session_state["lab_check_error"])
    if "lab_check_result" in st.session_state:
        result = st.session_state["lab_check_result"]
        if result["returncode"] == 0:
            st.success("전체 기능 검사를 통과했습니다.")
        elif result["timed_out"]:
            st.warning("검사 제한 시간이 지났습니다. 아래 결과를 확인하세요.")
        else:
            st.error("확인이 필요한 항목이 있습니다. 아래 실패 내용을 확인하세요.")
        st.code(result["output"] or "출력된 검사 기록이 없습니다.", language="text")
    render_logs(controller)
