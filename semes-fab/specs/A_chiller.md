# 장비 A: 칠러 CHILLER-01 가상 통신 사양

> 교육용 가상 장비입니다. 실제 장비·제품과 관계없습니다.

## 1. 연결
- 전송: TCP, `127.0.0.1:5001`
- 문자: ASCII
- 명령과 응답은 한 줄이며, 줄 끝은 CRLF(`\r\n`)입니다.
- 명령은 대문자입니다.
- 한 연결에서 여러 명령을 차례로 보낼 수 있습니다. 명령 하나를 보내고 응답을 받은 뒤 다음 명령을 보냅니다.
- 정상 상태에서는 1초 안에 응답합니다.

## 2. 명령

| 명령 | 정상 응답 | 설명 |
|---|---|---|
| `ID?` | `ID,CHILLER-01` | 장비 ID |
| `TEMP?` | `TEMP,18.5` | 냉각수 온도(℃), 소수 1자리 |
| `STATE?` | `STATE,RUN` / `STATE,ALARM` | 운전 상태 (`IDLE`은 이번 시뮬레이터에서 사용하지 않음) |
| `ALARM?` | `ALARM,NONE` 또는 `ALARM,C101,Coolant level low` | 알람 코드와 설명 |
| `RESET` | `OK` | 알람 해제 요청 |

## 3. 오류 응답

| 응답 | 의미 |
|---|---|
| `ERR,UNKNOWN_COMMAND` | 모르는 명령 |
| `ERR,SIMULATED` | 장비 내부 오류(error 모드) |

`ERR`로 시작하는 응답은 장비가 보낸 오류입니다.

## 4. 시뮬레이터 모드 (`sims/modes/chiller.txt`)

| 모드 | 동작 |
|---|---|
| `normal` | `STATE,RUN`, 온도 18.0~19.0℃에서 조금씩 변함 |
| `alarm` | `STATE,ALARM`, `ALARM,C101,Coolant level low`, 온도 21~22℃ |
| `delay` | 모든 응답이 2초 늦게 도착 |
| `error` | 모든 명령에 `ERR,SIMULATED` |
| `drop` | 명령을 받으면 응답하지 않고 연결을 끊음 (서버는 계속 실행) |

모드 변경: `python set_mode.py chiller alarm` (4차시에 만든 도구) 또는 Anaconda Prompt에서 `echo alarm > sims\modes\chiller.txt`

## 5. 통신 예

```
→ TEMP?\r\n        ← TEMP,18.6\r\n
→ STATE?\r\n       ← STATE,RUN\r\n
→ ALARM?\r\n       ← ALARM,NONE\r\n
→ temp?\r\n        ← ERR,UNKNOWN_COMMAND\r\n
```
