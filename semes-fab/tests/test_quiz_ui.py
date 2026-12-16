"""Exercise the beginner quiz as a learner, without live equipment or a DB."""

from pathlib import Path
import socket

import pytest

from training.scenarios import CASES, get_case


ROOT = Path(__file__).resolve().parents[1]


def by_key(widgets, key):
    matches = [widget for widget in widgets if widget.key == key]
    assert len(matches) == 1, f"Expected one widget with key {key!r}"
    return matches[0]


def score_text(app):
    return next(item.value for item in app.caption if item.value.startswith("살펴본 문제 "))


def solution_is_visible(app):
    return any(item.value == "#### 정답과 이유" for item in app.markdown)


def visible_hints(app):
    return [item.value for item in app.info if item.value.startswith("힌트 ")]


@pytest.fixture
def launch_quiz(tmp_path, monkeypatch):
    streamlit = pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    live_db = tmp_path / "live_database_must_not_be_created.db"
    monkeypatch.setenv("SEMES_DB_PATH", str(live_db))
    mode_files = {path: path.read_bytes() for path in (ROOT / "sims" / "modes").glob("*.txt")}

    def reject_network(*_args, **_kwargs):
        raise AssertionError("The quiz must not open equipment connections")

    monkeypatch.setattr(socket, "create_connection", reject_network)
    streamlit.cache_resource.clear()

    def launch(case_id=None, *, main_app=False):
        filename = "app.py" if main_app else "quiz_app.py"
        app = AppTest.from_file(str(ROOT / "dashboard" / filename), default_timeout=20)
        if case_id is not None:
            app.session_state["quiz_case_id"] = case_id
        if main_app:
            app.session_state["monitor_view"] = "진단 퀴즈"
        app.run()
        assert not app.exception
        return app

    yield launch
    streamlit.cache_resource.clear()
    assert not live_db.exists()
    assert all(path.read_bytes() == content for path, content in mode_files.items())


@pytest.mark.parametrize("case_id", [case["id"] for case in CASES])
def test_each_case_starts_with_evidence_and_no_solution(launch_quiz, case_id):
    case = get_case(case_id)
    app = launch_quiz(case_id)
    assert by_key(app.radio, f"quiz_choice_{case_id}").value is None
    assert len(by_key(app.radio, f"quiz_choice_{case_id}").options) == 4
    assert not solution_is_visible(app)
    assert case["explanation"] not in [item.value for item in app.markdown]
    assert not visible_hints(app)
    assert any(case["observed_at"] in item.value for item in app.caption)
    assert app.code[0].value == "\n".join(case["logs"])
    cards = [item.value for item in app.markdown if "<section" in item.value]
    assert len(cards) == 3
    assert all(any(equipment in card for card in cards)
               for equipment in ("CHILLER-01", "CLEANER-01", "ROBOT-01"))
    history = next(item.value for item in app.dataframe if "기록 시각" in item.value.columns)
    assert len(history) == len(case["readings"])
    assert len(app.get("vega_lite_chart")) == 2
    assert "살펴본 문제 0/6" in score_text(app)


def test_empty_or_wrong_judgment_keeps_solution_hidden_and_hints_are_staged(launch_quiz):
    case = get_case(CASES[0]["id"])
    case_id = case["id"]
    app = launch_quiz(case_id)
    by_key(app.button, f"quiz_check_{case_id}").click().run()
    assert not app.exception
    assert any("먼저 보기에서 하나" in item.value for item in app.warning)
    assert not solution_is_visible(app)

    wrong = next(choice for choice in case["choices"] if choice["id"] != case["answer"])
    by_key(app.radio, f"quiz_choice_{case_id}").set_value(wrong["id"]).run()
    by_key(app.button, f"quiz_check_{case_id}").click().run()
    assert not app.exception
    assert any(wrong["feedback"] in item.value for item in app.warning)
    assert not solution_is_visible(app)
    assert "살펴본 문제 0/6" in score_text(app)

    by_key(app.button, f"quiz_hint_{case_id}").click().run()
    assert visible_hints(app) == [f"힌트 1. {case['hints'][0]}"]
    assert not solution_is_visible(app)
    by_key(app.button, f"quiz_hint_{case_id}").click().run()
    assert visible_hints(app) == [
        f"힌트 1. {case['hints'][0]}", f"힌트 2. {case['hints'][1]}",
    ]
    assert by_key(app.button, f"quiz_hint_{case_id}").disabled
    app.run()
    assert not app.exception and len(visible_hints(app)) == 2
    assert not solution_is_visible(app)


def test_correct_answer_navigation_restores_progress_without_duplicate_credit(launch_quiz):
    first, second = get_case(CASES[0]["id"]), get_case(CASES[1]["id"])
    app = launch_quiz(first["id"])
    by_key(app.radio, f"quiz_choice_{first['id']}").set_value(first["answer"]).run()
    by_key(app.button, f"quiz_check_{first['id']}").click().run()
    assert not app.exception and solution_is_visible(app)
    assert first["explanation"] in [item.value for item in app.markdown]
    assert "살펴본 문제 1/6" in score_text(app)
    assert "맞힌 문제 1개" in score_text(app)
    by_key(app.button, f"quiz_check_{first['id']}").click().run()
    assert "살펴본 문제 1/6" in score_text(app)
    assert "맞힌 문제 1개" in score_text(app)

    by_key(app.button, "quiz_next").click().run()
    assert not app.exception
    assert by_key(app.selectbox, "quiz_case_id").value == second["id"]
    assert by_key(app.radio, f"quiz_choice_{second['id']}").value is None
    assert not solution_is_visible(app) and not visible_hints(app)
    assert first["explanation"] not in [item.value for item in app.markdown]

    by_key(app.selectbox, "quiz_case_id").set_value(first["id"]).run()
    assert not app.exception
    assert by_key(app.radio, f"quiz_choice_{first['id']}").value == first["answer"]
    assert solution_is_visible(app)
    assert "살펴본 문제 1/6" in score_text(app)
    assert "맞힌 문제 1개" in score_text(app)


def test_reveal_is_not_independent_success_and_reset_clears_progress(launch_quiz):
    case = get_case(CASES[1]["id"])
    case_id = case["id"]
    app = launch_quiz(case_id)
    by_key(app.button, f"quiz_reveal_{case_id}").click().run()
    assert not app.exception and solution_is_visible(app)
    assert case["explanation"] in [item.value for item in app.markdown]
    assert "살펴본 문제 1/6" in score_text(app)
    assert "맞힌 문제 0개" in score_text(app)
    by_key(app.radio, f"quiz_choice_{case_id}").set_value(case["answer"]).run()
    by_key(app.button, f"quiz_check_{case_id}").click().run()
    assert "맞힌 문제 0개" in score_text(app)
    by_key(app.button, f"quiz_hint_{case_id}").click().run()
    assert len(visible_hints(app)) == 1

    by_key(app.button, "quiz_reset").click().run()
    assert not app.exception
    assert by_key(app.selectbox, "quiz_case_id").value == CASES[0]["id"]
    assert by_key(app.radio, f"quiz_choice_{CASES[0]['id']}").value is None
    assert not solution_is_visible(app) and not visible_hints(app)
    assert "살펴본 문제 0/6" in score_text(app)
    assert "맞힌 문제 0개" in score_text(app)
    by_key(app.selectbox, "quiz_case_id").set_value(case_id).run()
    assert by_key(app.radio, f"quiz_choice_{case_id}").value is None
    assert not solution_is_visible(app) and not visible_hints(app)


def test_monitor_switch_does_not_open_live_database_in_quiz(launch_quiz, monkeypatch):
    from dashboard.data import ReadStore

    attempts = []
    original_init = ReadStore.__init__

    def record_database_open(self, path):
        attempts.append(str(path))
        original_init(self, path)

    monkeypatch.setattr(ReadStore, "__init__", record_database_open)
    case_id = CASES[0]["id"]
    app = launch_quiz(case_id, main_app=True)
    assert attempts == []
    assert any(item.value == "장비 진단 퀴즈" for item in app.title)
    by_key(app.button, f"quiz_reveal_{case_id}").click().run()
    assert solution_is_visible(app) and attempts == []

    by_key(app.radio, "monitor_view").set_value("실시간 모니터").run()
    assert not app.exception
    assert len(attempts) == 1
    assert any(item.value == "SEMES 가상 장비 모니터" for item in app.title)
    assert any("수집 데이터를 읽을 수 없습니다" in item.value for item in app.warning)

    by_key(app.radio, "monitor_view").set_value("진단 퀴즈").run()
    assert not app.exception and solution_is_visible(app)
    assert len(attempts) == 1
    assert "살펴본 문제 1/6" in score_text(app)
