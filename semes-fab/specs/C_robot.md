# 장비 C: 이송 로봇 ROBOT-01 가상 통신 사양

> 교육용 가상 장비입니다. 실제 장비·제품과 관계없습니다.

## 1. 연결
- 전송: TCP, `127.0.0.1:5003`
- 요청과 응답: UTF-8 JSON 한 줄, 줄 끝 LF(`\n`)
- 한 연결에서 여러 요청을 보낼 수 있습니다.
- 응답 제한 시간: 1초

## 2. 요청과 응답

| 요청 | 정상 응답 | 실패 응답 |
|---|---|---|
| `{"cmd":"status"}` | `{"ok":true,"state":"IDLE","position":"LP1","wafer":false,"alarm":null}` | |
| `{"cmd":"move","to":"PM1"}` | `{"ok":true}` | `{"ok":false,"error":"BUSY"}` 이동 중, `"ALARM"` 알람 중, `"BAD_POSITION"` |
| `{"cmd":"reset"}` | `{"ok":true}` | |
| 그 밖의 요청 | | `{"ok":false,"error":"UNKNOWN_COMMAND"}` |

- `state`: `IDLE`, `MOVING`, `ALARM`
- `position`: `LP1`, `PM1`, `PM2`, `LL`
- `alarm`: 알람이 없으면 `null`, 있으면 `{"code":"R201","text":"Gripper vacuum fail"}`
- 이동에는 2초가 걸리며, 그동안 `state`는 `MOVING`입니다.
- 알람은 장비 상태를 따릅니다. 장비가 알람에서 벗어나면 `alarm`은 다시 `null`입니다.

## 3. 시뮬레이터 모드 (`sims/modes/robot.txt`)

| 모드 | 동작 |
|---|---|
| `normal` | 대기 4초 후 LP1→PM1→PM2→LL→LP1 순서로 자동 이동 (화면 확인용) |
| `alarm` | `state`가 `ALARM`, `alarm`은 R201 |
| `delay` | 모든 응답이 2초 늦게 도착 |
| `error` | 모든 요청에 `{"ok":false,"error":"SIMULATED"}` |
| `drop` | 요청을 받으면 응답하지 않고 연결을 끊음 |
