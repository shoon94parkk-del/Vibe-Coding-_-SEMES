"""연습문제 3-3: 칠러 응답 해석 함수의 수정본.

실행: python -m pytest exercises/03 -q
test_broken_parse.py는 수정하지 마세요.
"""

import math


def parse_temp(reply: str) -> float:
    """'TEMP,18.5' (줄 끝 \\r\\n이 붙어 있을 수 있음) → 18.5
    형식이 틀리면 ValueError."""
    parts = reply.strip().split(",")
    if len(parts) != 2 or parts[0] != "TEMP":
        raise ValueError("온도 응답은 TEMP,숫자 형식이어야 합니다.")
    value = float(parts[1])
    if not math.isfinite(value):
        raise ValueError("온도는 유한한 숫자여야 합니다.")
    return value


def parse_alarm(reply: str) -> tuple[str | None, str | None]:
    """'ALARM,NONE' → (None, None)
    'ALARM,C101,Coolant level low' → ('C101', 'Coolant level low')
    설명에 쉼표가 있으면 설명 전체를 그대로 돌려준다.
    형식이 틀리면 ValueError."""
    parts = reply.strip().split(",", 2)
    if parts == ["ALARM", "NONE"]:
        return None, None
    if (
        len(parts) != 3
        or parts[0] != "ALARM"
        or not parts[1]
        or parts[1] == "NONE"
        or not parts[2]
    ):
        raise ValueError("알람 응답은 ALARM,코드,설명 형식이어야 합니다.")
    return parts[1], parts[2]
