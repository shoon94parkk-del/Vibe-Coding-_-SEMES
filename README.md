# SEMES 가상 팹 실습

실제 프로젝트 루트는 **semes-fab/** 입니다. 가상 시뮬레이터 → 드라이버 → 수집기 → SQLite → Streamlit 화면을 연결합니다.

## 시작

Anaconda Prompt에서 한 번 설치한 뒤 대시보드를 실행합니다.

~~~bat
cd semes-fab
python -m pip install -r requirements.txt
python start_dashboard.py
~~~

이후에는 브라우저에서 **실습 시작**을 누릅니다. 장비 3개와 수집기를 함께 켜고,
모드 변경·정상 복원·수집 중지/재개·종료·퀴즈·검사를 화면에서 처리합니다.

Windows에서 Python과 패키지가 준비되어 있으면 semes-fab의 **start_dashboard.bat**를 더블클릭해도 됩니다.
더블클릭으로 실행되지 않으면 Anaconda Prompt에서 위 명령을 사용합니다.

| 왼쪽 화면 | 하는 일 |
|---|---|
| 실시간 모니터 | 장비 상태·차트·알람·CSV 확인 |
| 실습 제어 | 시작·종료, 장비 모드 변경, 정상 복원, 수집 잠시 멈춤/재개 |
| 진단 퀴즈 | 가상 기록을 보고 판단, 힌트, 정답·해설 |
| 검사·로그 | 전체 기능 검사와 실행 기록 확인 |

## 자료

- [대시보드로 전부 진행하기](semes-fab/docs/DASHBOARD_GUIDE.md)
- [실습 실행 순서](semes-fab/docs/LAB_GUIDE.md)
- [실습별 구현·검증 현황](semes-fab/docs/COURSE_PROGRESS.md)
- [추가 연습 풀이](semes-fab/docs/exercise_notes.md)
- [로봇 레거시 분석](semes-fab/docs/robot_analysis.md)
- [화면 설계](semes-fab/docs/dashboard_design.md)
- [원본 실습 안내](semes-fab/README.md)

## 가상 데이터로 진단 퀴즈 풀기

시뮬레이터를 켜지 않고, 장비 기록을 보고 원인을 추리하는 6문제를 풀 수 있습니다.
대시보드의 왼쪽 **화면 → 진단 퀴즈**를 선택합니다.

문제 → 두 단계 힌트 → 내 판단 확인 → 해설 순서입니다.
[퀴즈 실행 안내](semes-fab/docs/QUIZ_GUIDE.md)

마칠 때는 왼쪽 **대시보드 종료**를 누릅니다. 장비만 멈추고 화면을 유지하려면 **전체 종료**를 사용합니다.
브라우저 탭만 닫으면 대시보드 프로그램은 계속 실행됩니다.

저장소 최상위의 set_mode.py, run_all.py, chiller_client.py는 같은 이름의 semes-fab 파일을 실행하는 호환 진입점입니다.
사양서·제공 테스트·시뮬레이터·분석용 레거시 원본은 보존합니다.
