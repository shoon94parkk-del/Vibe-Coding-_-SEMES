"""연습문제 3-3: 칠러 응답 해석 함수 (버그가 여러 개 있습니다)

실행: python -m pytest exercises/03 -q
test_broken_parse.py는 수정하지 마세요.
"""


def parse_temp(reply):
    """'TEMP,18.5' (줄 끝 \\r\\n이 붙어 있을 수 있음) → 18.5
    형식이 틀리면 ValueError."""
    parts = reply.split(";")
    return int(parts[1])


def parse_alarm(reply):
    """'ALARM,NONE' → (None, None)
    'ALARM,C101,Coolant level low' → ('C101', 'Coolant level low')
    설명에 쉼표가 있으면 설명 전체를 그대로 돌려준다.
    형식이 틀리면 ValueError."""
    parts = reply.split(",")
    if parts[1] == "NONE":
        return None
    return parts[1], parts[2]
