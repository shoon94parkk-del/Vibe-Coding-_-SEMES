# 공통 상태 형식 (read_status()의 반환값)

모든 드라이버의 `read_status()`는 아래 키를 가진 dict를 반환합니다.
수집기와 대시보드는 장비 종류를 몰라도 이 형식만 보고 동작합니다.

| 키 | 값 | 비고 |
|---|---|---|
| `equipment` | `"CHILLER-01"`, `"CLEANER-01"`, `"ROBOT-01"` | 장비 ID |
| `state` | `"IDLE"`, `"RUN"`, `"ALARM"`, `"OFFLINE"` | 로봇의 `MOVING`은 `"RUN"`으로 변환. `OFFLINE`은 수집기가 연결 실패 시 기록 |
| `temp` | float 또는 `None` | 칠러·세정 장비 (℃) |
| `pressure` | float 또는 `None` | 세정 장비만 (kPa) |
| `alarm_code` | 문자열 또는 `None` | 예: `"C101"`, `"B201"`, `"R201"` |
| `alarm_text` | 문자열 또는 `None` | 예: `"Coolant level low"` |
| `detail` | 문자열 | 로봇 위치·웨이퍼 유무 등. 없으면 `""` |

## 예

```python
{"equipment": "CHILLER-01", "state": "RUN", "temp": 18.6, "pressure": None,
 "alarm_code": None, "alarm_text": None, "detail": ""}

{"equipment": "CLEANER-01", "state": "ALARM", "temp": 25.4, "pressure": 85.1,
 "alarm_code": "B201", "alarm_text": "Nozzle pressure low", "detail": ""}

{"equipment": "ROBOT-01", "state": "RUN", "temp": None, "pressure": None,
 "alarm_code": None, "alarm_text": None, "detail": "position=PM1 wafer=N moving_to=PM2"}
```

## 예외

| 상황 | 예외 (drivers/base.py) |
|---|---|
| 연결 실패, 연결 끊김, 응답 시간 초과 | `ConnectionLost` |
| 응답 형식·체크섬 오류 | `ProtocolError` |
| 장비가 보낸 오류 응답 (`ERR,...`, `0xEE`, `"ok":false`) | `DeviceError` |
