"""13-3: 기본 과제의 반환 계약을 유지하면서 연속 알람 통계를 검증한다."""

from task_b import summarize_cleaner_log


def test_같은_장비와_코드의_연속_알람을_센다() -> None:
    lines = [
        "t,CLEANER-01,ALARM,B201",
        "t,CLEANER-01,alarm,B201",
        "   ",
        "t,CLEANER-01,ALARM,B201",
        "t,CLEANER-01,ALARM,B305",
        "t,CLEANER-01,ALARM,B305",
    ]
    result = summarize_cleaner_log(lines, include_streak=True)
    assert result["max_alarm_streak"] == 3
    assert result["alarms"] == {"B201": 3, "B305": 2}


def test_다른_장비_압력_잘못된_줄은_연속을_끊는다() -> None:
    lines = [
        "t,CLEANER-01,ALARM,B201",
        "t,CLEANER-02,ALARM,B201",
        "t,CLEANER-02,PRESS,99.0",
        "t,CLEANER-02,ALARM,B201",
        "잘못된 줄",
        "t,CLEANER-02,ALARM,B201",
    ]
    result = summarize_cleaner_log(lines, include_streak=True)
    assert result["max_alarm_streak"] == 1
    assert result["count"] == 1 and result["bad_lines"] == 1
    assert summarize_cleaner_log([], include_streak=True)["max_alarm_streak"] == 0
    assert "max_alarm_streak" not in summarize_cleaner_log(lines)
