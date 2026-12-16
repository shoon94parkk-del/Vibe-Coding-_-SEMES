# SEMES 가상 팹 실습

실제 프로젝트 루트는 **semes-fab/** 입니다. 가상 시뮬레이터 → 드라이버 → 수집기 → SQLite → Streamlit 화면을 연결합니다.

## 시작

Anaconda Prompt에서 다음 순서로 실행합니다.

~~~bat
cd semes-fab
python -m pip install -r requirements.txt
python -m pytest tests 00_baseline/task_B exercises/03 -q
~~~

프로젝트 폴더에서 창을 세 개 열어 각각 실행합니다.

~~~bat
python run_all.py
python -m collector.collector
python -m streamlit run dashboard/app.py
~~~

## 자료

- [실습 실행 순서](semes-fab/docs/LAB_GUIDE.md)
- [실습별 구현·검증 현황](semes-fab/docs/COURSE_PROGRESS.md)
- [추가 연습 풀이](semes-fab/docs/exercise_notes.md)
- [로봇 레거시 분석](semes-fab/docs/robot_analysis.md)
- [화면 설계](semes-fab/docs/dashboard_design.md)
- [원본 실습 안내](semes-fab/README.md)

저장소 최상위의 set_mode.py, run_all.py, chiller_client.py는 같은 이름의 semes-fab 파일을 실행하는 호환 진입점입니다.
사양서·제공 테스트·시뮬레이터·분석용 레거시 원본은 보존합니다.
