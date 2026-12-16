"""연습문제 4-2 제공 테스트: drivers/status_check.py의 validate_status(d)

맞으면 [] (빈 리스트), 틀리면 문제 설명 문자열 리스트를 돌려줍니다.
실행: python -m pytest tests/test_status_check.py -q   (기대값 수정 금지)
"""
import pytest

mod = pytest.importorskip("drivers.status_check", reason="drivers/status_check.py를 아직 만들지 않았습니다")
validate_status = mod.validate_status

OK = {"equipment": "CLEANER-01", "state": "ALARM", "temp": 25.4, "pressure": 85.1,
      "alarm_code": "B201", "alarm_text": "Nozzle pressure low", "detail": ""}


def make(**kw):
    d = dict(OK)
    d.update(kw)
    return d


def test_올바른_상태는_빈_리스트():
    assert validate_status(OK) == []
    assert validate_status(make(equipment="ROBOT-01", state="RUN", temp=None, pressure=None,
                                alarm_code=None, alarm_text=None, detail="position=PM1 wafer=N")) == []


def test_키가_빠지면_오류():
    d = dict(OK)
    del d["pressure"]
    assert validate_status(d)


def test_모르는_키가_있으면_오류():
    assert validate_status(make(extra=1))


def test_장비_ID와_상태값을_검사한다():
    assert validate_status(make(equipment="PUMP-01"))
    assert validate_status(make(state="MOVING"))


def test_온도_압력은_숫자_또는_None():
    assert validate_status(make(temp="25.4"))
    assert validate_status(make(pressure=True))
    assert validate_status(make(temp=25)) == []


def test_알람_코드와_설명은_함께_있거나_함께_없어야_한다():
    assert validate_status(make(alarm_text=None))
    assert validate_status(make(alarm_code=None))


def test_detail은_문자열():
    assert validate_status(make(detail=None))


def test_dict가_아니면_오류():
    assert validate_status(["CHILLER-01"])
