# 교안 실습 구현·검증 기록

**2026-12-16 (한국 시간)** — 교안 본 실습과 추가 연습 30개, 저장소에만 있는 추가 연습 6개의 코드·풀이를 작성했다.
전체 자동 테스트는 **206 passed**, 실제 제공 시뮬레이터의 **3종 × 5개 모드** 검증도 통과했다.
화면은 Streamlit AppTest로 검증했으며 Windows 브라우저의 실제 조작과 사람 참여 활동은 아래에 구분했다.

- 실행 순서: [LAB_GUIDE.md](LAB_GUIDE.md)
- 추가 연습 36개 번호별 산출물·완료 기준: [exercise_notes.md](exercise_notes.md)
- 기계 판독용 검증 결과: [validation.json](../results/validation.json)
- 기준 원본: 저장소 커밋 59bb636317dc2ca138c79fc442aa7cd0faf2918d

### 작업 중 추가된 원격 코드 통합

업로드 직전 main에 칠러 드라이버가 추가된 커밋 12a95627096d6b7cca053df785cdd8a9b8530079를 발견했다.
그 커밋을 부모로 이어가며, 새 코드의 소수 한 자리 온도·RUN/ALARM 상태·ASCII 문자·CRLF·
4096바이트 제한·알람 공백 검증과 주입 소켓의 실제 네트워크 접속 방지를 공통 연결 계층 기반 구현에 통합했다.
추가 실습의 ID/RESET, 재연결, 전체 응답 제한시간 기능은 함께 유지한다.

## 1. 본 실습 진행 결과

| 순서 | 실습 | 완성한 내용 | 확인 결과 |
|---|---|---|---|
| 1 | TCP 에코 | [echo_server.py](../echo_server.py), [echo_client.py](../echo_client.py) | 한 연결의 hello/temp?/bye, 시각 포함 3줄, 두 번째 클라이언트 재접속 |
| 2 | 사양 읽기·질문 만들기 | [사양 검토·가상화 지시문](exercise_notes.md) | A/B 사양의 모호한 점, 네 요소 요청, 민감한 정보 없는 예제 |
| 3 | 잘못된 파싱 수정 | [broken_parse.py](../exercises/03/broken_parse.py) | 원본 6개 실패를 재현한 뒤 6개 통과 |
| 4 | 모드·실행·상태 도구 | [set_mode.py](../set_mode.py), [run_all.py](../run_all.py), [status_check.py](../drivers/status_check.py) | 장애 모드 강조, 선택 실행, 중복 실행 거부, 공통 dict 검증 |
| 5 | 칠러 | [chiller_client.py](../chiller_client.py), [chiller.py](../drivers/chiller.py) | ASCII/CRLF 누적 수신, ID·온도·상태·알람·RESET |
| 6 | 세정 장비 | [cleaner_protocol.py](../drivers/cleaner_protocol.py), [cleaner.py](../drivers/cleaner.py) | LEN 기준 프레임, XOR, 조각·합침·잡음·장비 오류 |
| 7 | 테스트와 수정 검증 | [tests](../tests), [변이 검사 풀이](exercise_notes.md) | 가짜 소켓, 경계값, 오류 분류, 임시 버그 삽입 후 실패·복구 |
| 8 | 작업 분할·원본 보존 | 사양→통신→장비→수집→화면 순서 | 보호 대상 21개 원본 해시 일치, 원본 파일 누락 0 |
| 9 | 로봇 레거시 분석 | [robot_analysis.md](robot_analysis.md), [test_robot_legacy.py](../tests/test_robot_legacy.py) | timeout 단위·부분 수신·알람 잔존·정리 결함, transfer 흐름, 인수인계 |
| 10 | 연결 관리자·로봇 개선 | [connection.py](../drivers/connection.py), [robot.py](../drivers/robot.py) | 재연결, LF 누적 수신, 현재 알람 반영, 이동 전체 제한시간 |
| 11 | 수집·DB·장애 복구 | [collector.py](../collector/collector.py), [report.py](../tools/report.py) | 장비별 독립 수집, WAL, OFFLINE, 알람 전이 기록, 통계·보존 기간 |
| 12 | 코드 리뷰·팀 규칙 | [status_exporter.py](../review/status_exporter.py), [team_rules.md](team_rules.md) | 환경 변수·SQL 매개변수·JSON·TLS·자원 정리, 회귀 19개 |
| 13 | 로그 집계·화면 설계 | [task_b.py](../00_baseline/task_B/task_b.py), [dashboard_design.md](dashboard_design.md), [mini_app.py](../exercises/13/mini_app.py) | 기본 계약 보존, 선택적 연속 알람 집계, 위젯·설계 조건 |
| 14 | 상태·차트·알람 화면 | [app.py](../dashboard/app.py), [data.py](../dashboard/data.py) | 읽기 전용 DB, 상태 카드, 최근 10분 차트, 최신 20건 알람 |
| 15 | 화면 고도화·통합 | 같은 대시보드 | 장비 선택, 수집 중단 경고, UTF-8-SIG CSV, 실제 수집 DB AppTest |
| 16 | 시연·정리 | [4분 시연·종료 안내](LAB_GUIDE.md) | 재현 가능한 명령 제공, 실제 발표·PC 정리는 사용자 확인 대기 |

추가 연습의 세부 대응은 exercise_notes의 36행 표를 기준으로 한다. 번호 누락·중복·초과 없이 원본 문제와 대조했다.
과제 B의 시간 기록은 AI 에이전트가 측정한 56.030초임을 별도로 표시했으며 사람의 실습 시간으로 기록하지 않았다.

## 2. 전체 자동 테스트

프로젝트 루트에서 실행:

~~~bat
python -m pytest tests 00_baseline/task_B exercises/03 -q
~~~

실제 결과:

~~~text
206 passed in 5.30s
~~~

실패 0, 오류 0, 건너뛴 테스트 0. 실행 환경은 Linux / Python 3.12.16 /
pytest 9.2.0 / Streamlit 1.68.0 / pandas 3.1.2다. 실행 시간은 PC에 따라 달라진다.

| 검사 파일 | 통과 수 |
|---|---:|
| tests/test_set_mode.py | 8 |
| tests/test_status_check.py | 8 |
| tests/test_cleaner_frames.py | 15 |
| tests/test_chiller.py | 39 |
| tests/test_cleaner.py | 15 |
| tests/test_connection.py | 13 |
| tests/test_robot.py | 29 |
| tests/test_robot_legacy.py | 7 |
| tests/test_collector.py | 10 |
| tests/test_dashboard.py | 8 |
| tests/test_exercise_tools.py | 19 |
| tests/test_status_exporter.py | 19 |
| 00_baseline/task_B/test_task_b.py | 8 |
| 00_baseline/task_B/test_task_b_streak.py | 2 |
| exercises/03/test_broken_parse.py | 6 |
| **합계** | **206** |

제공된 고정 테스트 5개는 수정하지 않았다. tests/test_chiller.py의 원본은 실행 테스트가 없는 작성용 틀이므로 실제 검증 사례를 채웠다.
specs 7개, sims와 모드 7개, base/robot_legacy 2개, 고정 테스트 5개의 Git blob SHA-1이 기준 원본과 일치한다.

### 실패를 먼저 확인한 수정

- broken_parse 원본 6개 실패 → 구현 수정 → 6개 통과.
- task_B 원본 8개 실패 → 기본 집계와 선택 확장 구현 → 기존 8개와 새 2개 통과.
- 로봇 원본의 timeout=3000, 조각 JSON, 정상 복귀 후 알람 잔존을 임시 테스트 3개로 재현했다. 원본은 분석용으로 보존했다.
- 7-3은 임시 칠러 복사본에서 ERR를 ProtocolError로 잘못 분류했다. 기존 테스트 실패를 확인하고 복구 후 통과했다. 배포 소스는 변경되지 않았다.
- 로봇 이동 제한시간이 연결·재시도까지 포함되도록 수정했다. 새 가짜 시계 회귀 4개는 수정 전 실패, 수정 후 통과했다.
- 보존 기간 정리 전 알람 상태 복원, 신호 처리기의 잠금 회피, 소유 워커의 연결 정리에 각각 회귀 테스트를 추가하고 수정 전 실패·수정 후 통과를 확인했다.
- 원격 칠러 변경 통합에는 26개 검사를 추가했다. 통합 전 23개 실패·정상 경계 3개 통과를 확인하고 통합 후 전부 통과했다. 기존 테스트 기대값은 바꾸지 않았다.

## 3. 실제 시뮬레이터 통합 확인

이 절의 “실제”는 저장소에 제공된 교육용 시뮬레이터 프로세스와 TCP 통신을 실행했다는 뜻이다.
물리 장비에는 연결하지 않았다. 검증용 DB·로그는 임시 위치에 만들었고 모든 프로세스를 종료한 뒤 모드 파일을 원래 normal 값으로 복원했다.

| 항목 | 관측 결과 |
|---|---|
| 모드 | 칠러·세정·로봇 각각 normal/alarm/error/delay/drop, 총 15조합 통과 |
| delay | 기본 1초 제한에서 각각 약 1.002 / 1.001 / 1.001초에 ConnectionLost |
| 복구 | drop/delay→normal 뒤 새 연결에서 상태 복구, 알람 필드 정상 해제 |
| CLI | 세 드라이버의 모듈 실행이 각각 상태 dict 5개 출력 |
| 보조 도구 | 칠러 경고·끊김·복구, 로봇 LP1→PM1→PM2→LL, ALARM 중단 |
| 선택 실행 | 칠러만 시작, 사용 중 포트 중복 거부, 종료 직후 전체 재실행 |
| 수집 격리 | 로봇 delay를 3.3초 유지하는 동안 칠러·세정 readings가 각각 3건 증가 |
| 알람 | alarm 유지 중 중복 없음, normal→alarm 재진입 후 총 2건 |
| DB·조회 | WAL, 장비 3종 보고서, 수집 중단/재시작 시 stale 판정 전환 |
| 최종 로봇 재확인 | 이동 제한 0.2초 설정에서 0.201초에 실패하고 소켓 폐기, 정상 4단계 경로 완료 |
| 최종 수집 종료 | 로봇 delay 중 Ctrl+C, 0.116초에 종료, 예상 밖 오류 없음 |
| 최종 화면 | 실제 수집 DB를 AppTest로 렌더링, 카드 3개·OFFLINE·알람·장비 선택·차트 확인 |
| 원격 칠러 통합 후 | 장비 3종 정상 읽기, 칠러 5개 모드·ID·RESET·복구 재확인, delay 1.018초, 포트 해제 |
| 정리 | 포트 해제 확인, 모드 3개 normal 복원 |

단위 테스트에서는 화면 5초 경고 경계·수집 재개 후 해제, 선택 유지, 최신 알람 20건,
CSV BOM, 없는 DB를 생성하지 않는 처리와 읽기 전용 연결도 확인했다.

## 4. 구현 정책과 실제 확인이 남은 항목

- 연결 재시도는 최초 1회와 1·2·4초 뒤 추가 3회, 총 4회다. 전송한 RESET/MOVE는 자동 재전송하지 않는다.
- 로봇 이동 대기는 연결·재시도·송수신·상태 해석에 동일한 전체 제한시간을 적용한다.
- task_B의 max_alarm_streak는 include_streak=True일 때만 추가해 원래 반환 dict 계약을 보존한다.
- exporter의 실제 서버 계약은 제공되지 않았다. 개선본의 JSON+LF는 명시한 교육용 계약이며 임시 DB·가짜 소켓으로 검증했다. 실제 리포트 서버 연동 완료로 보지 않는다.
- Windows/Anaconda와 사용자의 브라우저에서 2초 자동 갱신·CSV 다운로드를 직접 실행해 보는 확인은 남아 있다. AppTest 결과를 실제 브라우저 조작 결과로 표시하지 않았다.
- 짝과의 설명·동료 리뷰, 강사 정답 비교, 새 대화에서 팀 규칙 확인, 발표, 사용자 PC 파일 정리·로그아웃은 사람 확인 항목이다. 안내와 산출물은 준비했다.
- 교안 p.120의 로봇 명령 테이블, 설정 가능한 임계값, 알람 구간 CSV, 장비 상세 페이지는 선택 제안으로 남겼다. 필수·추가 연습 30개와는 별도다.

드라이버·수집기·도구의 실행 코드는 표준 라이브러리를 사용한다.
프로젝트에서 허용한 외부 패키지는 테스트의 pytest와 화면의 Streamlit/pandas이며 [requirements.txt](../requirements.txt)에 기록했다.
