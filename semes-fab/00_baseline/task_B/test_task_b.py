from task_b import summarize_cleaner_log as f

LOG = [
    "2026-12-01 08:00:01,CLEANER-01,PRESS,101.3",
    "2026-12-01 08:00:02,CLEANER-01,PRESS,85.2",
    "2026-12-01 08:00:03,CLEANER-01,ALARM,B201",
    "2026-12-01 08:00:04,CLEANER-01,PRESS,102.0",
    "2026-12-01 08:00:05,CLEANER-01,ALARM,B201",
    "2026-12-01 08:00:06,CLEANER-01,ALARM,B305",
]


def test_기본_통계():
    r = f(LOG)
    assert (r["count"], r["avg"], r["min"], r["max"]) == (3, 96.2, 85.2, 102.0)


def test_90_미만_횟수():
    assert f(LOG)["low_count"] == 1
    assert f(["t,CLEANER-01,PRESS,90.0"])["low_count"] == 0


def test_알람_코드별_횟수():
    assert f(LOG)["alarms"] == {"B201": 2, "B305": 1}


def test_빈_입력():
    assert f([]) == {"count": 0, "avg": None, "min": None, "max": None,
                     "low_count": 0, "alarms": {}, "bad_lines": 0}


def test_형식이_틀린_줄을_센다():
    r = f(["t,CLEANER-01,PRESS", "t,CLEANER-01,TEMP,1.0", "t,CLEANER-01,PRESS,abc", "t,CLEANER-01,PRESS,100.2"])
    assert r["bad_lines"] == 3 and r["count"] == 1


def test_공백과_빈_줄은_무시한다():
    r = f(["  t,CLEANER-01,PRESS,100.4  ", "", "   "])
    assert r["count"] == 1 and r["bad_lines"] == 0


def test_종류는_대소문자를_구분하지_않는다():
    r = f(["t,CLEANER-01,press,100.1", "t,CLEANER-01,Alarm,B201"])
    assert r["count"] == 1 and r["alarms"] == {"B201": 1}


def test_평균은_소수_1자리_반올림():
    assert f(["t,C,PRESS,100.06", "t,C,PRESS,100.08"])["avg"] == 100.1
