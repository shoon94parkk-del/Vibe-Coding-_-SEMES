# SEMES 가상 팹 실습

실제 프로젝트 루트는 **semes-fab/** 입니다. 가상 시뮬레이터 → 드라이버 → 수집기 → SQLite → Streamlit 화면을 연결합니다.

## PC에 설치하지 않고 브라우저에서 시작

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/shoon94parkk-del/Vibe-Coding-_-SEMES?quickstart=1)

1. 위 버튼을 누르고 GitHub에 로그인합니다.
2. **Create codespace**를 누릅니다. 머신 선택 화면이 나오면 **2-core**로 시작합니다.
3. 자동 설치와 실행이 끝나면 대시보드에서 **실습 시작**을 누릅니다.

화면이 자동으로 열리지 않으면 Codespaces 아래쪽 **PORTS → 8501 → Open in Browser**를 누릅니다.
다음에는 같은 버튼에서 **Resume this codespace**로 이어서 사용합니다.
Python·Anaconda 설치와 프로젝트 다운로드가 필요 없습니다.

**마칠 때:** 대시보드의 **전체 종료** 후 [Codespaces 목록](https://github.com/codespaces)에서
해당 항목의 **⋯ → Stop codespace**를 누릅니다. 브라우저 탭만 닫으면 클라우드는 계속 실행됩니다.
개인 계정에는 무료 사용량이 있지만 잔여량·초과 요금은 GitHub 계정에 따라 달라집니다.
[클라우드 실행 안내](semes-fab/docs/CLOUD_GUIDE.md)

## PC에서 실행할 때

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

PC에서 마칠 때는 왼쪽 **대시보드 종료**를 누릅니다. 장비만 멈추고 화면을 유지하려면 **전체 종료**를 사용합니다.
Codespaces에서는 위의 **전체 종료 → Stop codespace** 순서로 마칩니다.
브라우저 탭만 닫으면 대시보드 프로그램은 계속 실행됩니다.

저장소 최상위의 set_mode.py, run_all.py, chiller_client.py는 같은 이름의 semes-fab 파일을 실행하는 호환 진입점입니다.
사양서·제공 테스트·시뮬레이터·분석용 레거시 원본은 보존합니다.
