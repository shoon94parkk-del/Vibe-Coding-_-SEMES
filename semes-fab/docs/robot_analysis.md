# 로봇 레거시 분석 — 9차시, 9-1~9-3

분석 대상은 [drivers/robot_legacy.py](../drivers/robot_legacy.py), 비교 사양은
[specs/C_robot.md](../specs/C_robot.md)이다. 이 문서는 **원본의 실제 동작**을 설명한다.
원본 코드는 수정하지 않았으며, 고친 구현은 별도 파일인
[drivers/robot.py](../drivers/robot.py)에 있다.

## 1. 호출 흐름

| 진입점 | 내부 호출 | 실제 동작 |
|---|---|---|
| `connect()` | `socket → settimeout → connect` | 소켓 변수가 이미 있으면 연결 상태를 확인하지 않고 반환한다. |
| `get_status()` | `_request → _send → _recv` | 상태를 읽고 마지막 알람을 캐시한다. 캐시가 있으면 반환 상태를 ALARM으로 덮어쓴다. |
| `move(to)` | 목적지 검증 → `_request` → 이력 | LP1·PM1·PM2·LL만 허용한다. 성공 응답을 받은 뒤 move 이력을 남긴다. |
| `reset()` | `_request` → 이력 | reset 성공 뒤 True를 반환하지만 알람 캐시를 지우지 않는다. |
| `wait_until_idle()` | `get_status` 반복 | IDLE이면 반환, ALARM이면 예외, 그 외 상태는 0.2초 쉬고 다시 읽는다. |
| `move_and_wait(to)` | `move → wait_until_idle` | 이동을 요청한 뒤 IDLE이 될 때까지 기다린다. |
| `transfer(src, dst)` | 현재 상태 → 필요시 src 이동 → dst 이동 → 최종 상태 | 출발 위치가 이미 src라면 src 이동만 생략한다. |
| `run_route(route)` | 각 역의 `move_and_wait` | 기본 LP1→PM1→PM2→LL→LP1을 순서대로 돈다. 빈 리스트도 기본 경로로 바뀐다. |
| `close()` | `sock.close` → 참조 제거 → 이력 | close에서 예외가 나면 뒤의 참조 제거와 이력 기록은 실행되지 않는다. |

`_send`는 UTF-8 JSON 뒤에 LF를 붙인다. 반면 `_recv`는 LF를 모으지 않고
`recv(4096)` 한 번의 결과 전체를 `json.loads`에 넘긴다.
`_request`는 응답의 `ok`가 거짓이면 오류 횟수를 늘리고
`RobotCommandError`를 던진다. 통신·디코딩·JSON 예외는 그대로 전파된다.

## 2. transfer() 순서도 — 9-1

```mermaid
flowchart TD
    A["transfer(src, dst)"] --> B["get_status"]
    B --> C{"현재 위치가 src인가"}
    C -->|예| E["move_and_wait(dst)"]
    C -->|아니오| D["move_and_wait(src)"]
    D --> E
    E --> F["transfer 이력 기록"]
    F --> G["get_status 결과 반환"]
    B -. 예외 .-> X["즉시 호출자에게 전파"]
    D -. 예외 .-> X
    E -. 예외 .-> X
    G -. 예외 .-> X
```

코드의 `transfer` 본문과 대조한 결과, **위 순서도에서 빠지거나 틀린 분기는 없음**.
확인 근거는 다음과 같다.

1. `if status["position"] != src` 안에 src 이동만 있으므로 출발 위치가 같아도 dst 이동은 수행한다.
2. transfer 이력은 dst 이동과 IDLE 대기까지 성공한 뒤 기록한다. 최종 상태 조회가 실패하면
   이력은 남아 있지만 함수는 예외를 낸다.
3. 함수 안에 `try/except`나 롤백이 없으므로 어느 통신 단계에서든 실패하면 이후 단계는 진행하지 않는다.

원본 주석의 “Pick a wafer … place …”만 보고 실제 집기·놓기 동작까지 구현했다고
해석하면 안 된다. 제공 코드에는 별도의 그리퍼 명령, wafer 존재 검사, 이송 보상 동작이 없다.
이 차이는 주석과 실행 코드의 범위를 구분한 검토 결과이며, 존재하지 않는 명령을 추가하지 않았다.

## 3. 상태 흐름 — 장비의 정상 규칙과 다른 캐시 동작

다음은 장비 사양의 이상적인 상태도가 아니라, `get_status()`가 호출자에게 반환하는
**레거시의 캐시 포함 상태**이다. 장비가 정상으로 복귀해도 캐시 때문에 ALARM으로 남을 수 있다.

```mermaid
stateDiagram-v2
    state "초기 UNKNOWN" as Unknown
    state "반환 IDLE" as Idle
    state "반환 MOVING" as Moving
    state "캐시로 반환 ALARM" as Alarm
    [*] --> Unknown
    Unknown --> Idle: IDLE 응답, 알람 없음
    Unknown --> Moving: MOVING 응답, 알람 없음
    Idle --> Moving: 이동 중 상태 응답
    Moving --> Idle: 이동 완료 상태 응답
    Unknown --> Alarm: 알람 객체 수신
    Idle --> Alarm: 알람 객체 수신
    Moving --> Alarm: 알람 객체 수신
    Alarm --> Alarm: 정상 또는 alarm null 응답
    Alarm --> Alarm: reset 성공
```

`last_state`에는 실제 응답 상태가 저장되므로 `summary()["state"]`와
`get_status()["state"]`가 서로 다를 수도 있다. 초기 상태와 표시용 상태가
같은 개념이라고 가정하지 않아야 한다.

## 4. 의심 지점과 동작 고정 테스트

아래 줄 번호는 수정하지 않은 원본 기준이다. 테스트는 버그가 있는 현재 동작을 먼저
기록하는 용도이며, 테스트가 통과한다고 레거시가 올바르다는 뜻은 아니다.
실제 테스트는 [tests/test_robot_legacy.py](../tests/test_robot_legacy.py)에 있다.

| 위치 | 문제와 발생 상황 | 고정할 관찰 또는 테스트 |
|---|---|---|
| 생성자 31행, connect 47행 | `timeout=3000`을 소켓에 그대로 전달한다. 초 단위이므로 3초가 아니라 3,000초이다. | `test_legacy_uses_three_thousand_seconds_not_three_seconds` |
| _recv 68~72행 | 한 번의 recv만 사용한다. 잘린 JSON은 디코딩 실패, 두 응답이 붙으면 추가 데이터 오류가 난다. | `test_legacy_single_recv_cannot_parse_fragmented_json` |
| get_status 92~102행 | truthy 알람만 저장하고 null에는 캐시를 지우지 않는다. | `test_legacy_keeps_alarm_after_device_reports_recovery` |
| close 52~56행 | close 예외가 참조 정리보다 먼저 발생하면 닫힌/고장 난 소켓 참조가 남는다. | `test_legacy_close_failure_retains_the_socket_reference` — 추가 결함 1 |
| _recv 68~71행, is_connected 58~59행 | EOF가 나도 소켓 참조를 제거하지 않아 is_connected가 True이다. 다음 _send도 재접속하지 않는다. | `test_legacy_eof_still_claims_to_be_connected` — 추가 결함 2 |
| _send 62~66행 | sendall의 BrokenPipeError 등도 참조를 남긴다. 연결 변수 존재와 실제 연결 상태가 다르다. | 위 EOF 문제와 동일한 자원 상태 관리 결함 후보 |
| connect 46~49행 | 연결 실패 시 로컬 변수의 소켓을 명시적으로 닫지 않는다. | 실패 경로의 자원 정리 필요 |
| wait_until_idle 116~125행 | 벽시계 time.time을 사용하고, 내부 get_status가 오래 막히면 10초 바깥 제한을 넘긴다. | 단조 시계와 전체 대기 시간 제한 필요 |
| get_status 99행, format_status 158~164행 | `bool("false")`는 True가 된다. 잘못된 필드 모양은 KeyError/TypeError를 유발할 수 있다. | 입력 타입과 필수 필드 검증 필요 |
| reset 111~114행 | reset 성공이 알람 캐시 해제로 연결되지 않는다. | 실제 장비 복귀 후 알람 캐시 갱신 필요 |

9-2의 추가 두 테스트는 원본을 고치지 않고 close 예외와 EOF 이후의 실제 동작을 확인한다.
개선 구현은 연결 관리자, LF 버퍼, 1초 기본 제한, 새로운 상태의 알람 값 반영을 사용하며
레거시와 별도 테스트로 검증한다.

확인 명령:

```console
python -m pytest tests/test_robot_legacy.py -q
```

원본 보존 확인용 Git blob SHA-1:
`cdfb4947ccca446995b1e4ce24d3461bb1b91a69`.
이번 작업에서 해시가 원본과 일치함을 확인했다.

## 5. 300자 이내 인수인계 메모 — 9-3

> LegacyRobotClient는 UTF-8 JSON+LF로 로봇을 제어한다. move_and_wait(to)는 move(to) 후 IDLE까지 상태를 폴링한다. 잘못된 목적지는 ValueError, 장비 거절·대기 중 ALARM은 RobotCommandError, IDLE 대기 초과는 TimeoutError다. 통신/JSON 오류도 그대로 전파한다. 기본 timeout=3000초와 알람 캐시 잔존 문제가 있으므로 운영용은 개선 RobotDriver를 사용한다.

**사람 확인 대기:** 짝이 위 메모만 읽고 잘못된 목적지, 장비 거절, 대기 중 알람,
IDLE 대기 초과, 통신 오류의 다섯 경우를 설명하는 활동은 아직 수행하지 않았다.
실제 설명을 들은 뒤 코드와 대조해야 9-3의 대면 완료 기준을 충족한다.
