"""초보자를 위한 진단 퀴즈: 고정된 가상 자료만 사용한다.

데이터는 아래에서 직접 만든 학습용 예제다. 실제 장비, 소켓, DB, 모드
파일에 접근하지 않는다. 시각도 고정되어 있어 힌트를 보는 동안 바뀌지 않는다.
UI는 get_case()로 복사본을 받아 문제를 표시하고 check_answer()로 채점한다.
"""

from copy import deepcopy
from datetime import datetime, timedelta


TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
EQUIPMENT = ("CHILLER-01", "CLEANER-01", "ROBOT-01")
TEMPERATURE_FRAGMENTS = (b"TEMP,1", b"8.5\r\n")


def _normal_readings(start):
    """세 장비의 6초 기록. 로봇은 그중 2초 동안 정상 이동한다."""
    beginning = datetime.strptime(start, TIME_FORMAT)
    temperatures = (18.4, 18.6, 18.5, 18.7, 18.6, 18.5)
    cleaner_temperatures = (25.1, 25.3, 25.2, 25.4, 25.3, 25.2)
    pressures = (101.2, 101.4, 101.3, 101.5, 101.3, 101.2)
    rows = []
    for index in range(6):
        timestamp = (beginning + timedelta(seconds=index)).strftime(TIME_FORMAT)
        moving = index in (2, 3)
        position = "LP1" if index < 4 else "PM1"
        rows.extend([
            {
                "ts": timestamp, "equipment": "CHILLER-01", "state": "RUN",
                "temp": temperatures[index], "pressure": None,
                "detail": "응답 수신", "connected": 1,
            },
            {
                "ts": timestamp, "equipment": "CLEANER-01", "state": "RUN",
                "temp": cleaner_temperatures[index], "pressure": pressures[index],
                "detail": "응답 수신", "connected": 1,
            },
            {
                "ts": timestamp, "equipment": "ROBOT-01",
                "state": "RUN" if moving else "IDLE", "temp": None, "pressure": None,
                "detail": "위치 LP1 → PM1 · 이동 중" if moving else f"위치 {position} · 대기 중",
                "connected": 1,
            },
        ])
    return rows


def _offline_after(rows, equipment, first_timestamp, detail):
    for row in rows:
        if row["equipment"] == equipment and row["ts"] >= first_timestamp:
            row.update(state="OFFLINE", temp=None, pressure=None, detail=detail, connected=0)
    return rows


def _chiller_alarm_readings():
    rows = _normal_readings("2026-12-16 14:05:25")
    alarm_temperatures = iter((21.3, 21.5, 21.7, 21.8))
    for row in rows:
        if row["equipment"] == "CHILLER-01" and row["ts"] >= "2026-12-16 14:05:27":
            row.update(state="ALARM", temp=next(alarm_temperatures),
                       detail="C101 · 냉각수량 부족")
    return rows


def _visible_bytes(data):
    return data.decode("ascii").replace("\r", "\\r").replace("\n", "\\n")


CASES = (
    {
        "id": "case_01",
        "title": "한 장비만 회색이에요",
        "difficulty": "쉬움",
        "situation": (
            "새 실습을 시작했는데 로봇만 '연결 끊김'으로 보입니다. "
            "칠러와 세정 장비는 계속 새 값을 보내고 있습니다."
        ),
        "question": "아직 원인을 확정하기 전에, 가장 먼저 확인할 곳은 어디일까요?",
        "observed_at": "2026-12-16 14:00:30",
        "readings": _offline_after(
            _normal_readings("2026-12-16 14:00:25"), "ROBOT-01",
            "2026-12-16 14:00:27", "요청 후 응답 없이 연결 종료",
        ),
        "alarms": [],
        "logs": [
            "14:00:27 로봇: 접속 성공 → 상태 요청 → 0.03초 후 상대가 연결을 닫음",
            "14:00:28 로봇: 재접속은 되지만 상태 요청 뒤 같은 현상이 반복됨",
            "14:00:30 칠러: 18.5℃, 세정 장비: 25.2℃ / 101.2kPa 응답 수신",
        ],
        "hints": (
            "다른 두 장비도 같이 멈췄나요? 로봇은 이상한 숫자를 보낸 건가요, 응답 자체가 없는 건가요?",
            "추가 가상 확인: 모드 조회 결과는 chiller: normal / cleaner: normal / robot: drop입니다. "
            "drop은 요청을 받으면 일부러 연결을 끊는 실습 설정입니다.",
        ),
        "choices": (
            {"id": "a", "label": "세 장비의 드라이버를 모두 다시 설치한다",
             "feedback": "다른 두 장비는 새 값을 보내고 있습니다. 먼저 이상이 생긴 범위를 좁혀 보세요."},
            {"id": "b", "label": "로봇의 실습 모드와 연결 상태부터 확인한다",
             "feedback": "로봇에만 나타난 현상이므로 그 장비의 설정과 연결부터 확인하는 것이 좋습니다."},
            {"id": "c", "label": "칠러 온도가 높아서 로봇이 멈췄다고 단정한다",
             "feedback": "이 자료에는 칠러 고온 알람이 없습니다. 로봇의 연결 기록을 먼저 보세요."},
            {"id": "d", "label": "기록된 데이터를 모두 지우면 해결된다고 판단한다",
             "feedback": "기록을 지워도 요청 뒤 연결이 끊기는 이유는 바뀌지 않습니다."},
        ),
        "answer": "b",
        "explanation": (
            "이 문제에 숨겨 둔 원인은 이전 실습의 robot: drop 설정입니다. "
            "처음 보인 연결 기록만으로는 원인을 확정할 수 없고, 모드 조회로 확인해야 합니다. "
            "다른 장비가 정상인 점도 로봇부터 확인할 근거가 됩니다."
        ),
        "next_steps": (
            "python set_mode.py로 현재 실습 모드를 조회합니다.",
            "이 가상 상황처럼 robot: drop이면 python set_mode.py robot normal로 복원합니다.",
            "로봇 응답이 돌아오고 다른 장비도 계속 갱신되는지 확인합니다.",
        ),
    },
    {
        "id": "case_02",
        "title": "숫자는 오는데 빨간색이에요",
        "difficulty": "쉬움",
        "situation": (
            "칠러의 새 온도값은 계속 들어오지만 카드가 빨간색입니다. "
            "이 가상 칠러의 정상 모드 온도 범위는 18.0~19.0℃입니다."
        ),
        "question": "현재 자료로 가장 적절하게 판단한 것은 무엇일까요?",
        "observed_at": "2026-12-16 14:05:30",
        "readings": _chiller_alarm_readings(),
        "alarms": [
            {
                "ts": "2026-12-16 14:05:27", "equipment": "CHILLER-01", "code": "C101",
                "message": "냉각수량 부족 (Coolant level low)",
            },
        ],
        "logs": [
            r"14:05:30.000 온도 응답: TEMP,21.8\r\n (끝까지 도착)",
            r"14:05:30.040 상태 응답: STATE,ALARM\r\n (장비가 알람 상태라고 알림)",
            r"14:05:30.080 알람 응답: ALARM,C101,Coolant level low\r\n (냉각수량 부족)",
        ],
        "hints": (
            "응답이 없어서 회색이 된 상황과, 응답으로 알람을 알려 준 상황을 구분해 보세요.",
            "이 가상 사양에서 C101은 '냉각수량 부족'입니다. 온도도 정상 모드 범위보다 높습니다.",
        ),
        "choices": (
            {"id": "a", "label": "통신은 되고 있으며 칠러가 알리는 냉각수 알람을 확인해야 한다",
             "feedback": "응답이 완성되어 들어왔고 장비가 C101을 보냈습니다. 연결 문제와 장비 알람을 구분했습니다."},
            {"id": "b", "label": "모든 장비의 통신이 끊어진 상태다",
             "feedback": "지금 시각의 온도·상태·알람 응답이 도착했습니다. 응답이 있는지부터 비교해 보세요."},
            {"id": "c", "label": "21.8이라는 숫자를 읽었으니 알람은 무시해도 된다",
             "feedback": "값을 읽었다는 것과 장비 상태가 정상이라는 것은 별개의 확인입니다."},
            {"id": "d", "label": "온도 숫자만으로 센서가 고장 났다고 확정한다",
             "feedback": "온도가 높다는 것만으로 부품 고장을 확정할 수 없습니다. 장비가 보낸 알람 설명이 있습니다."},
        ),
        "answer": "a",
        "explanation": (
            "통신은 정상적으로 이루어지고, 칠러가 ALARM과 C101을 알리고 있습니다. "
            "C101은 이 사양에서 냉각수량 부족이며 '고온'이라는 코드 자체는 아닙니다. "
            "온도 상승도 보이지만 이 자료만으로 특정 부품의 고장을 단정하지는 않습니다."
        ),
        "next_steps": (
            "알람 코드 C101의 설명을 확인합니다.",
            "가상 실습의 모드 조회에서 chiller: alarm으로 설정되어 있는지 확인합니다.",
            "정상 복원 실습에서는 python set_mode.py chiller normal 뒤 RUN과 ALARM,NONE을 확인합니다.",
        ),
    },
    {
        "id": "case_03",
        "title": "새로고침해도 같은 화면이에요",
        "difficulty": "쉬움",
        "situation": (
            "장비 카드에는 운전·대기 상태가 보입니다. 그런데 화면을 새로고침해도 "
            "세 장비의 마지막 기록 시각이 모두 그대로입니다."
        ),
        "question": "가장 먼저 실행 상태를 확인할 프로그램은 무엇일까요?",
        "observed_at": "2026-12-16 14:10:30",
        "readings": _normal_readings("2026-12-16 14:10:00"),
        "alarms": [],
        "logs": [
            "14:10:05 세 장비의 마지막 기록 저장",
            "14:10:30 화면 새로고침 완료 → 화면이 읽은 마지막 기록 시각은 여전히 14:10:05",
            "14:10:30 별도 가상 확인: 세 장비에 직접 물어보면 모두 응답함",
        ],
        "hints": (
            "화면의 숫자가 정상 범위여도 방금 받은 값일까요? 현재 시각과 마지막 기록 시각을 비교해 보세요.",
            "추가 가상 확인: 시뮬레이터와 화면 프로그램은 실행 중이지만 "
            "'장비 값을 읽어서 저장하는 수집기'는 종료되어 있습니다.",
        ),
        "choices": (
            {"id": "a", "label": "세 장비의 온도 센서를 동시에 교체한다",
             "feedback": "세 장비는 직접 물어보면 응답합니다. 센서보다 공통으로 멈춘 기록 흐름을 살펴보세요."},
            {"id": "b", "label": "로봇의 위치를 처음 위치로 바꾼다",
             "feedback": "로봇 위치 변경은 다른 두 장비의 기록 시각이 멈춘 이유를 설명하지 못합니다."},
            {"id": "c", "label": "장비 값을 읽어서 저장하는 수집기를 확인한다",
             "feedback": "장비 응답과 화면 새로고침은 되는데 새 기록이 없습니다. 수집기부터 확인할 근거가 있습니다."},
            {"id": "d", "label": "현재 상태가 정상으로 표시되므로 계속 새 데이터라고 판단한다",
             "feedback": "상태 글자는 마지막에 저장된 값일 수 있습니다. 그 값의 시각도 함께 봐야 합니다."},
        ),
        "answer": "c",
        "explanation": (
            "화면이 읽는 마지막 기록은 14:10:05이고, 문제 속 현재 시각은 14:10:30입니다. "
            "25초 전의 값이 남아 있으므로 현재 장비 상태라고 단정할 수 없습니다. "
            "이 문제에서는 수집기가 종료된 것이 원인이며, 실제 확인 순서는 수집기 실행 상태부터입니다."
        ),
        "next_steps": (
            "수집기 창이 종료되었는지 또는 오류가 출력되었는지 확인합니다.",
            "python -m collector.collector로 수집기를 실행합니다.",
            "세 장비의 마지막 기록 시각이 갱신되고 수집 중단 경고가 해제되는지 확인합니다.",
        ),
    },
    {
        "id": "case_04",
        "title": "응답을 준비했는데 실패했어요",
        "difficulty": "한 단계 더",
        "situation": (
            "칠러는 응답을 준비했다는 기록을 남겼는데, 값을 읽는 프로그램에는 "
            "'기다리는 시간 초과'가 표시됩니다. 각 기록의 시각을 비교해 보세요."
        ),
        "question": "이 기록에서 가장 먼저 비교해야 할 것은 무엇일까요?",
        "observed_at": "2026-12-16 14:15:30",
        "readings": _offline_after(
            _normal_readings("2026-12-16 14:15:25"), "CHILLER-01",
            "2026-12-16 14:15:27", "응답 제한 1.0초 초과",
        ),
        "alarms": [],
        "logs": [
            "14:15:26.000 읽는 프로그램 → 칠러에 온도 요청",
            "14:15:27.000 읽는 프로그램: 1.0초 동안 응답이 완성되지 않아 연결 종료",
            r"14:15:28.000 가상 서버: 요청 2.0초 후 TEMP,18.6\r\n 응답 준비",
            "서버의 '응답 준비'는 읽는 프로그램이 그 응답을 받았다는 뜻은 아닙니다.",
        ],
        "hints": (
            "요청 후 프로그램이 포기한 시각과, 서버가 답을 준비한 시각 중 어느 쪽이 먼저인가요?",
            "추가 가상 확인: chiller: delay로 설정되어 응답을 2초 늦춥니다. 프로그램의 대기 제한은 1초입니다.",
        ),
        "choices": (
            {"id": "a", "label": "온도가 섭씨인지 화씨인지만 비교한다",
             "feedback": "이번 실패는 온도값을 읽기 전에 발생했습니다. 각 기록의 시각을 먼저 보세요."},
            {"id": "b", "label": "응답 문자열의 글자 색만 비교한다",
             "feedback": "화면 색보다 요청·시간 초과·응답 준비의 순서가 원인을 설명합니다."},
            {"id": "c", "label": "답을 준비했다면 프로그램도 반드시 받았다고 판단한다",
             "feedback": "프로그램이 먼저 기다리기를 끝냈다면, 나중에 준비된 응답은 이번 요청에 사용할 수 없습니다."},
            {"id": "d", "label": "장비의 응답 시간 2초와 프로그램의 대기 제한 1초를 비교한다",
             "feedback": "프로그램이 기다리는 시간보다 응답 준비 시간이 깁니다. 기록의 시간 순서를 잘 비교했습니다."},
        ),
        "answer": "d",
        "explanation": (
            "프로그램은 1초에 기다리기를 끝냈고, 서버는 2초에 응답을 준비했습니다. "
            "이 문제의 숨은 설정은 delay 모드입니다. 대기 시간을 무조건 늘리기보다 "
            "실습 모드와 정상 응답 시간 기준부터 확인하는 것이 좋습니다."
        ),
        "next_steps": (
            "python set_mode.py로 칠러의 실습 모드를 확인합니다.",
            "정상 복원 실습에서는 python set_mode.py chiller normal로 바꿉니다.",
            "새 연결에서 다시 읽어 1초 이내에 응답하는지 확인합니다.",
        ),
    },
    {
        "id": "case_05",
        "title": "같은 요청의 두 기록이에요",
        "difficulty": "한 단계 더",
        "situation": (
            "이 문제는 수정 전 연습용 수신 프로그램의 가상 기록입니다. "
            "칠러 응답을 읽다가 형식 오류로 표시했지만, 같은 요청의 통신 기록에는 두 조각이 남아 있습니다."
        ),
        "question": "이 자료에서 먼저 고쳐야 할 읽기 처리는 무엇일까요?",
        "observed_at": "2026-12-16 14:20:30",
        "readings": _offline_after(
            _normal_readings("2026-12-16 14:20:25"), "CHILLER-01",
            "2026-12-16 14:20:28", "온도 응답 형식 오류 · 수정 전 연습 코드",
        ),
        "alarms": [],
        "logs": [
            r"14:20:27.000 온도 요청: TEMP?\r\n",
            f"14:20:27.010 통신 기록기: 첫 조각 '{_visible_bytes(TEMPERATURE_FRAGMENTS[0])}'",
            f"14:20:27.020 통신 기록기: 다음 조각 '{_visible_bytes(TEMPERATURE_FRAGMENTS[1])}'",
            "14:20:27.030 옛 연습 코드: 첫 조각만 사용해 형식 오류로 판정",
            r"\r\n은 칠러 응답 한 줄이 끝났다는 표시입니다.",
        ],
        "hints": (
            r"첫 조각에 끝 표시 \r\n이 있나요? 네트워크에서는 한 응답이 나뉘어 도착할 수 있습니다.",
            r"두 조각을 순서대로 붙이면 TEMP,18.5\r\n입니다. 완성된 온도는 18.5℃입니다.",
        ),
        "choices": (
            {"id": "a", "label": "첫 조각의 숫자 1을 최종 온도로 사용한다",
             "feedback": "첫 조각에는 줄 끝 표시가 없습니다. 답이 끝났는지 먼저 확인해야 합니다."},
            {"id": "b", "label": r"응답의 끝(\r\n)까지 조각을 모은 뒤 온도를 읽는다",
             "feedback": "한 응답의 경계를 확인한 뒤 해석해야 합니다. 나뉜 조각도 한 줄로 읽을 수 있습니다."},
            {"id": "c", "label": "두 조각을 서로 다른 장비의 응답으로 나눈다",
             "feedback": "두 조각은 같은 연결의 같은 요청에 대한 기록입니다. 조각 수와 응답 수는 같지 않습니다."},
            {"id": "d", "label": "두 조각에 보이는 숫자의 평균을 온도로 사용한다",
             "feedback": "두 숫자를 따로 측정한 것이 아닙니다. 글자가 나뉘어 도착한 순서를 살펴보세요."},
        ),
        "answer": "b",
        "explanation": (
            r"'TEMP,1'과 '8.5\r\n'은 한 응답 'TEMP,18.5\r\n'의 두 조각입니다. "
            "센서값이 잘못된 것이 아니라 옛 연습 코드가 응답을 끝까지 모으지 않은 상황입니다. "
            "현재 프로젝트의 칠러 드라이버는 이미 조각을 모아 읽도록 구현되어 있습니다."
        ),
        "next_steps": (
            r"끝 표시 \r\n이 올 때까지 받은 내용을 버퍼에 모으는지 확인합니다.",
            "같은 두 조각을 넣는 가짜 소켓 테스트에서 18.5가 나오는지 확인합니다.",
            "python -m pytest tests/test_chiller.py -q로 현재 드라이버의 분할 수신 검증을 실행할 수 있습니다.",
        ),
    },
    {
        "id": "case_06",
        "title": "표시가 잠깐 바뀌었어요",
        "difficulty": "쉬움",
        "situation": (
            "로봇에 PM1로 이동하라는 요청을 보냈습니다. 화면에 잠시 RUN이 보였다가 IDLE로 돌아왔습니다. "
            "이 가상 로봇의 한 번 이동에는 2초가 걸립니다."
        ),
        "question": "이 변화에 대한 가장 적절한 판단은 무엇일까요?",
        "observed_at": "2026-12-16 14:25:30",
        "readings": _normal_readings("2026-12-16 14:25:25"),
        "alarms": [],
        "logs": [
            "14:25:26 로봇 원문: IDLE, 위치 LP1, alarm=null (대기 중·알람 없음)",
            "14:25:27 이동 요청 수락 → 원문 MOVING, 위치 LP1, alarm=null / 화면 RUN",
            "14:25:28 원문 MOVING, 위치 LP1, alarm=null (이동 중)",
            "14:25:29 원문 IDLE, 위치 PM1, alarm=null (목표 위치에서 대기)",
        ],
        "hints": (
            "알람이 발생했나요? 이동이 끝났을 때 실제 위치가 요청한 PM1인지 확인해 보세요.",
            "화면의 공통 상태에서는 로봇의 MOVING(이동 중)을 RUN(동작 중)으로 표시합니다. RUN 자체는 오류가 아닙니다.",
        ),
        "choices": (
            {"id": "a", "label": "RUN이라는 글자가 보이면 반드시 장비 고장이다",
             "feedback": "RUN은 동작 중이라는 뜻으로도 사용됩니다. 알람과 이동 결과를 함께 보세요."},
            {"id": "b", "label": "로봇 온도가 비어 있으므로 연결이 끊긴 것이다",
             "feedback": "이 로봇은 온도를 보고하는 장비가 아닙니다. 빈 온도칸만으로 연결 끊김을 판단하지 않습니다."},
            {"id": "c", "label": "정상적으로 이동한 뒤 목표 위치에서 대기로 돌아왔다",
             "feedback": "2초 뒤 PM1에서 IDLE이 되었고 알람도 없습니다. 기록에서 정상 동작을 확인했습니다."},
            {"id": "d", "label": "상태 글자가 바뀌었으니 이동 요청을 계속 다시 보낸다",
             "feedback": "이동이 진행 중일 수 있으므로 같은 요청을 반복하기보다 완료 상태와 위치를 확인해야 합니다."},
        ),
        "answer": "c",
        "explanation": (
            "로봇은 14:25:27부터 2초간 이동하고 14:25:29에 목표 위치 PM1에서 대기합니다. "
            "MOVING을 RUN으로 바꿔 표시하는 것은 공통 화면 형식입니다. "
            "이 자료에는 연결 끊김이나 알람이 없으며, 빈 온도칸도 로봇에서는 정상입니다."
        ),
        "next_steps": (
            "이동 중 표시와 알람 표시를 구분합니다.",
            "이동 후 목표 위치 PM1과 대기 상태 IDLE을 확인합니다.",
            "알람이 생기거나 이동 제한시간이 지나도 완료되지 않을 때 추가 점검합니다.",
        ),
    },
)

_BY_ID = {case["id"]: case for case in CASES}


def _lookup(case_id):
    if not isinstance(case_id, str) or case_id not in _BY_ID:
        raise ValueError(f"없는 문제 ID입니다: {case_id!r}")
    return _BY_ID[case_id]


def get_case(case_id):
    """UI나 한 번의 풀이가 다른 사용자의 가상 자료를 바꾸지 않도록 복사한다."""
    return deepcopy(_lookup(case_id))


def check_answer(case_id, choice_id):
    """채점 결과와 선택한 답의 설명만 반환한다. 파일이나 장비에 접근하지 않는다."""
    case = _lookup(case_id)
    choice = next((item for item in case["choices"] if item["id"] == choice_id), None)
    if choice is None:
        raise ValueError(f"없는 선택지 ID입니다: {choice_id!r}")
    return {"correct": choice_id == case["answer"], "feedback": choice["feedback"]}
