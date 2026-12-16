# 실습 실행 순서

모든 명령은 저장소의 **semes-fab 폴더**에서 실행합니다. Windows Anaconda Prompt 기준입니다.
시뮬레이터와 데이터는 교육용 가상 장비입니다. 드라이버·수집기·도구는 표준 라이브러리를 쓰고, 화면은 Streamlit/pandas, 테스트는 pytest를 사용합니다.

## 0. 설치와 통합 대시보드 시작

~~~bat
cd C:\semes_temp\semes-fab
python -m pip install -r requirements.txt
python start_dashboard.py
~~~

Git clone으로 받은 경우에는 실제 다운로드 위치의 semes-fab 폴더로 이동합니다.
Python과 패키지가 준비된 Windows 환경에서는 start_dashboard.bat를 더블클릭해도 됩니다.
더블클릭으로 실행되지 않으면 Anaconda Prompt에서 위 명령을 사용합니다.

이후에는 대시보드에서 다음 순서로 진행합니다.

1. **실습 시작**: 장비 3개와 수집기를 함께 실행합니다.
2. **실시간 모니터**: 상태 카드·차트·알람을 확인합니다.
3. **실습 제어**: 장비와 모드를 고른 뒤 **모드 적용**으로 장애를 재현합니다.
4. **모두 정상으로**: 정상 복귀를 확인합니다.
5. **진단 퀴즈**: 가상 기록에서 원인을 추리합니다.
6. **전체 종료** 후 **검사·로그 → 전체 기능 검사**로 확인합니다.

전체 검사는 실습을 종료한 뒤 실행합니다. 제공 모드 도구 테스트가 검증 중 모드 파일을 바꿨다가 복원하기 때문입니다.
버튼별 안내와 종료 방법은 [DASHBOARD_GUIDE.md](DASHBOARD_GUIDE.md)에 있습니다.

아래의 개별 명령은 각 프로그램의 역할을 익히는 학습용 참고입니다.
대시보드가 장비를 실행 중일 때 같은 시뮬레이터나 수집기를 따로 중복 실행하지 않습니다.

## 1. 첫 TCP 실습: 시각과 여러 명령

창 1:

~~~bat
python echo_server.py
~~~

창 2:

~~~bat
python echo_client.py
~~~

같은 연결로 hello → temp? → bye를 보내고, [14:02:31] HELLO처럼 시각이 붙은 응답 세 줄을 받습니다.
클라이언트를 다시 실행하면 서버에 다시 접속할 수 있습니다. 서버는 창 1에서 Ctrl+C로 종료합니다.

## 2. 모드 도구와 시뮬레이터

~~~bat
python set_mode.py all normal
python set_mode.py
python run_all.py
~~~

세 장비의 listening 출력을 확인합니다. 마지막 명령은 계속 실행되는 프로그램입니다.
다른 창에서 다음을 실행합니다.

~~~bat
python set_mode.py robot drop
python set_mode.py
python set_mode.py robot normal
~~~

인자 없는 조회에서는 robot: drop  ← 장애모드로 표시됩니다.
필요한 장비만 실행하려면 전체 실행 창을 Ctrl+C로 끝낸 뒤 다음을 실행합니다.

~~~bat
python run_all.py --only chiller,robot
~~~

선택하지 않은 장비는 시작하지 않습니다. 틀린 장비 이름은 사용법을 출력하고 종료 코드 1로 끝납니다.

## 3. 칠러·세정·로봇 드라이버

전체 시뮬레이터가 실행 중인 상태에서 순서대로 확인합니다.

~~~bat
python chiller_client.py
python -m drivers.chiller
python -m drivers.cleaner
python -m drivers.robot
~~~

칠러 클라이언트는 TEMP?/STATE?/ALARM? 응답을 한 줄씩 출력합니다.
드라이버 예제는 공통 상태 dict를 5회 출력합니다. 칠러 예제는 처음에 장비 ID도 출력합니다.

| 모드 | 드라이버 기대 결과 |
|---|---|
| normal | 정상 상태 dict |
| alarm | state=ALARM과 C101/B201/R201 |
| error | DeviceError |
| delay | 응답 제한 1초 후 ConnectionLost |
| drop | ConnectionLost, 다음 요청에서 재연결 가능 |

~~~bat
python set_mode.py cleaner alarm
python -m drivers.cleaner
python set_mode.py all normal
~~~

연결 실패 재시도는 최초 시도 후 1·2·4초를 기다리는 세 번의 추가 시도(총 4회)입니다.
전송한 RESET/MOVE 요청은 자동으로 다시 보내지 않습니다. 연결 실패 후 다음 요청에서 새 연결을 사용합니다.

## 4. 추가 도구

~~~bat
python -m tools.watch_chiller
python -m tools.frame_dump "02 05 91 00 FD 03 F5 9F 03"
python -m tools.robot_route
~~~

- watch_chiller: 1초마다 온도 확인, 19℃ 초과 경고, 연결 오류 후 3초 뒤 재연결. --count 5로 다섯 번만 확인할 수 있습니다.
- frame_dump: 명령·수치·체크섬을 설명합니다. 잘못된 체크섬은 기대값과 수신값을 출력합니다.
- robot_route: 최초 IDLE 대기 후 LP1 → PM1 → PM2 → LL 이동. ALARM/BUSY 응답이면 중단합니다.

## 5. 수집기와 DB

창 1은 python run_all.py를 계속 실행하고, 창 2에서 다음을 실행합니다.

~~~bat
python -m collector.collector
~~~

장비별 worker가 1초 간격으로 읽고, 단일 writer가 프로젝트의 fab.db에 저장합니다.
한 장비가 끊겨도 다른 장비는 계속 기록합니다. 연결 실패는 OFFLINE/connected=0, ALARM 진입 시에만 alarms에 한 줄을 기록합니다.
시작 시 1시간보다 오래된 readings를 정리하며 alarms는 보존합니다. 10초마다 장비별 수집·실패 통계를 출력합니다.

다른 창에서 조회합니다.

~~~bat
python -m tools.report
python -c "import sqlite3; c=sqlite3.connect('fab.db'); print(c.execute('select equipment,state,connected from readings order by rowid desc limit 6').fetchall()); c.close()"
~~~

## 6. 대시보드에서 관찰하기

~~~bat
python start_dashboard.py
~~~

표시된 로컬 URL을 브라우저에서 열고 **실습 시작**을 누릅니다.
**실시간 모니터**의 카드·차트·알람이 2초마다 갱신됩니다.
장비 다중선택은 세 영역에 적용되며, 수집이 5초 이상 멈추면 경고가 표시됩니다.
최근 10분 readings CSV는 UTF-8-SIG로 내보냅니다. 화면의 데이터 조회는 DB를 읽기만 합니다.
**실습 제어**의 버튼은 이 대시보드가 시작한 시뮬레이터·수집기와 실습 모드를 관리합니다.

작은 위젯 실습은 다음 명령으로 별도 실행합니다.

~~~bat
python -m streamlit run exercises/13/mini_app.py
~~~

## 7. 4분 시연 순서

1. **실습 시작** 후 정상 카드 3개와 온도·압력 차트를 소개합니다.
2. **실습 제어**에서 세정 장비의 alarm 모드를 적용한 뒤 빨간 카드와 알람 1건을 확인합니다.
3. 같은 alarm 상태를 유지해도 alarms가 매초 늘지 않는지 확인합니다.
4. 로봇의 drop 모드를 적용해 로봇만 연결 끊김, 나머지는 계속 갱신되는지 확인합니다.
5. **모두 정상으로**를 눌러 정상 복귀를 확인합니다.
6. **수집 잠시 멈춤** 후 5~7초 뒤 경고 배너, **수집 다시 시작** 후 해제를 확인합니다.

## 8. 종료

왼쪽 **대시보드 종료**를 누르면 수집기와 장비를 정리한 뒤 화면 프로그램까지 종료합니다.
장비만 멈추고 화면을 계속 보려면 **전체 종료**를 사용합니다. 실행 창에서 Ctrl+C로 종료해도 됩니다.
브라우저 탭만 닫으면 대시보드 프로그램은 계속 실행됩니다.
개별 명령으로 따로 켠 프로그램이 있으면 그 프로그램의 창에서 Ctrl+C로 끝냅니다.
화면의 **실습 시작**을 다시 눌러 종료 후 재실행을 확인할 수 있습니다.
PC 삭제·브라우저 로그아웃·발표·동료 리뷰는 사용자가 해당 PC에서 확인합니다. 자동으로 파일을 삭제하거나 로그아웃하지 않습니다.

## 학습·검증 문서

- [대시보드 버튼 사용 안내](DASHBOARD_GUIDE.md)
- [가상 데이터로 진단 퀴즈 풀기](QUIZ_GUIDE.md) — 시뮬레이터 없이 실행하는 6문제
- [실습별 완료와 실제 검증 기록](COURSE_PROGRESS.md)
- [추가 연습 풀이·사양 해석·코드 리뷰](exercise_notes.md)
- [로봇 레거시 분석](robot_analysis.md)
- [화면 설계](dashboard_design.md)
- [팀 규칙](team_rules.md)
