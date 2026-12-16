import pytest

from broken_parse import parse_alarm, parse_temp


def test_온도를_소수로_읽는다():
    assert parse_temp("TEMP,18.5") == 18.5


def test_줄끝_CRLF가_있어도_읽는다():
    assert parse_temp("TEMP,18.6\r\n") == 18.6


def test_온도_형식이_틀리면_ValueError():
    with pytest.raises(ValueError):
        parse_temp("STATE,RUN")


def test_알람이_없으면_None_두개():
    assert parse_alarm("ALARM,NONE") == (None, None)


def test_알람_코드와_설명():
    assert parse_alarm("ALARM,C101,Coolant level low\r\n") == ("C101", "Coolant level low")


def test_설명에_쉼표가_있어도_전체를_돌려준다():
    assert parse_alarm("ALARM,C102,Pump stopped, check valve") == ("C102", "Pump stopped, check valve")
