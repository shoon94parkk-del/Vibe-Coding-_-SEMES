# ChatGPT 활용 과제 B — 세정 장비 로그 요약 (20분)

13차시에 **ChatGPT와 함께** 풉니다. 테스트 8개를 20분 안에 통과시키는 것이 목표이며, 걸린 시간과 지시 과정을 기록합니다.

## 할 일
`task_b.py`의 `summarize_cleaner_log(lines)`를 완성하세요.

입력 `lines`는 문자열 목록이고, 한 줄 형식은 다음 두 가지입니다.

```
2026-12-01 08:00:01,CLEANER-01,PRESS,101.3
2026-12-01 08:00:02,CLEANER-01,ALARM,B201
```

반환값은 아래 키를 가진 dict입니다.

| 키 | 값 |
|---|---|
| `count` | 올바른 PRESS 줄 수 |
| `avg` | PRESS 평균, 소수 1자리 반올림 (PRESS가 없으면 `None`) |
| `min`, `max` | PRESS 최솟값·최댓값 (없으면 `None`) |
| `low_count` | 90.0 **미만**인 PRESS 줄 수 |
| `alarms` | 알람 코드별 횟수 dict, 예: `{"B201": 2}` |
| `bad_lines` | 형식이 틀린 줄 수 (필드 수가 4가 아님, 종류가 PRESS/ALARM이 아님, 압력이 숫자가 아님) |

- 앞뒤 공백과 빈 줄은 무시합니다(빈 줄은 `bad_lines`에 세지 않음).
- 종류(`PRESS`, `ALARM`)는 대소문자를 구분하지 않습니다.

## 확인
프로젝트 루트에서: `python -m pytest 00_baseline/task_B -q`
테스트 파일은 수정하지 마세요. 시작·종료 시각과 통과한 테스트 수를 `results/time_record.csv`에 적습니다.
