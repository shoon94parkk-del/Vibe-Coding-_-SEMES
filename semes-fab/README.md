# SEMES ChatGPT 바이브코딩 실습 패키지 (semes-fab)

가상 장비 3종 → 드라이버 → 수집기 → SQLite(fab.db) → Streamlit 대시보드를 2일 동안 **ChatGPT에 직접 지시해서** 만듭니다.
**모든 장비와 데이터는 가상입니다. 실제 코드·로그·장비 정보·사내 주소는 ChatGPT에 넣지 않습니다.**

## 실습 진행 방식 (모든 차시 공통)

1. **사양서 읽기**: `specs/`의 해당 사양서와 완료 기준을 확인합니다.
2. **직접 지시**: 사양서를 첨부하고 `templates.txt`의 [신규 기능]으로 ChatGPT에 지시합니다.
3. **실행·검증**: 내 PC에서 실행하고 테스트로 확인합니다. 오류는 [오류 수정]으로 고칩니다.
4. **시간 초과 시 정답**: 정해진 시간 안에 못 끝내면 강사 공유 폴더 `answers/`에서 해당 차시 정답을 받아 다음으로 넘어갑니다.
5. **차이 비교**: 내 코드와 정답을 [정답과 비교]로 ChatGPT에 비교시키고, "내 지시문에 무엇이 빠졌는지" 메모합니다.

정답은 이 패키지에 들어 있지 않습니다. 필요할 때만 공유 폴더에서 가져옵니다.

## 0. 준비 (1~2차시)
1. ZIP을 `c:\semes_temp`에 풀어 `c:\semes_temp\semes-fab` 폴더가 되게 합니다.
2. Anaconda Prompt를 열고 프로젝트 루트로 이동합니다. **이후 모든 명령은 여기서 실행합니다.**
   ```
   cd c:\semes_temp\semes-fab
   python --version
   python -m pip install pytest streamlit pandas
   streamlit version          (1.37 이상이어야 합니다)
   ```
3. 코드 편집: Jupyter Notebook(`jupyter notebook` 실행 → semes-fab 폴더 → 파일 열기/New→Text File) 또는 VS Code.
   `.py` 파일로 저장하고, **실행은 항상 Anaconda Prompt에서** 합니다(노트북 셀에서 서버를 실행하지 않습니다).
4. ChatGPT 프로젝트를 만들고 `specs/` 사양서를 업로드, 4차시에 `docs/CHATGPT_PROJECT_INSTRUCTIONS.txt`를 지침에 붙여 넣습니다.

## 1. 폴더 구성 (제공되는 것)

| 경로 | 내용 |
|---|---|
| `specs/` | 장비 A·B·C 사양, 공통 상태 형식, DB 구조, 실습 도구 사양 2개(TOOL_*) |
| `sims/` | 시뮬레이터 3종(완성본, 수정하지 않음)과 `modes/` 모드 파일 |
| `drivers/base.py` | 공통 드라이버 인터페이스 |
| `drivers/robot_legacy.py` | 9차시 분석용 레거시 로봇 코드 |
| `tests/` | `test_set_mode.py`(4차시), `test_cleaner_frames.py`(6차시), `test_status_check.py`(연습 4-2) 제공 테스트, `test_chiller.py`(7차시 작성용 틀) |
| `00_baseline/task_B` | 13차시 ChatGPT 활용 과제 (세정 장비 로그 요약) |
| `review/` | 12차시 리뷰용 코드와 체크리스트 |
| `exercises/` | 차시별 연습문제 3개씩(`exercises/README.md`)과 제공 파일 — 실습을 일찍 끝냈을 때 |
| `docs/` | Python 요약, ChatGPT 지침, 차시별 체크리스트, PC 정리표 |
| `templates.txt` | 프롬프트 템플릿 ([신규 기능] [오류 수정] [코드 리뷰] [정답과 비교] [맥락 재시작]) |
| `results/time_record.csv` | 13차시 활용 과제 시간 기록 |

## 2. ChatGPT로 직접 만들 파일

| 차시 | 파일 | 사양·완료 기준 |
|---|---|---|
| 4 | `set_mode.py`, `run_all.py` | `specs/TOOL_set_mode.md`, `specs/TOOL_run_all.md` |
| 5 | `drivers/chiller.py` | `specs/A_chiller.md`, `specs/STATUS_FORMAT.md` |
| 6 | `drivers/cleaner_protocol.py`, `drivers/cleaner.py` | `specs/B_cleaner.md`, `tests/test_cleaner_frames.py` |
| 7 | `tests/test_chiller.py` | 정상·ERR·나눠 도착·타임아웃·끊김 |
| 9~10 | 동작 고정 테스트, `drivers/connection.py`, `drivers/robot.py` | `specs/C_robot.md` |
| 11 | `collector/collector.py` | `specs/DB_SCHEMA.md`, `collector/README.md` |
| 14~15 | `dashboard/app.py` | `dashboard/README.md` |

## 2-1. ChatGPT가 만든 파일을 프로젝트에 저장하기 (모든 차시 공통)
기준 폴더는 항상 `c:\semes_temp\semes-fab`이고, 파일 위치는 사양서·지시문에 적힌 경로 그대로입니다
(예: `set_mode.py`는 루트, `drivers/chiller.py`는 drivers 폴더).

- **다운로드 링크가 있을 때**: 링크 클릭 → 다운로드 폴더에 저장됨 → 탐색기로 정해진 위치로 옮기기
  (Prompt: `move %USERPROFILE%\Downloads\set_mode.py c:\semes_temp\semes-fab\`).
  같은 이름이 있으면 `set_mode (1).py`처럼 저장되니 이름을 확인합니다.
- **코드 블록만 있을 때 (Jupyter)**: 코드 블록의 복사 버튼 → Jupyter에서 해당 폴더 → New → Text File → 붙여 넣기 → 이름 변경 → Ctrl+S
- **메모장**: 붙여 넣기 → 다른 이름으로 저장 → 파일 형식 "모든 파일", 인코딩 "UTF-8"

저장 확인: `dir set_mode.py` → `python set_mode.py` → 해당 테스트 실행 → 통과하면 백업

흔한 실수: `set_mode.py.txt`로 저장됨(탐색기 보기 → "파일 확장명" 켜기) · 다운로드 폴더나 다른 하위 폴더에 저장됨 · 코드 일부만 복사됨

ChatGPT가 "실행·테스트까지 확인하겠다"고 해도, 그것은 ChatGPT 쪽 환경입니다. **실행과 테스트는 항상 내 PC의 Anaconda Prompt에서** 합니다.

## 3. 시뮬레이터 실행과 모드 변경
```
python run_all.py                   (4차시에 만든 도구) 3종을 한 창에서 실행, Ctrl+C로 모두 종료
python set_mode.py cleaner alarm    (4차시에 만든 도구) 모드 변경: normal · alarm · delay · error · drop
python set_mode.py all normal       모두 정상으로
```
도구가 없을 때:
```
python sims/sim_chiller.py          창 3개에서 하나씩 (sim_cleaner.py 5002, sim_robot.py 5003)
echo alarm > sims\modes\chiller.txt
```
모드는 실행 중에 바꿔도 다음 요청부터 반영됩니다. drop 모드에서도 시뮬레이터는 꺼지지 않고, normal로 돌리면 다시 접속됩니다.

## 4. 차시별 확인 명령

| 차시 | 명령 |
|---|---|
| 4 | `python -m pytest tests/test_set_mode.py -q`, `python run_all.py` |
| 5 | `python -m drivers.chiller` (시뮬레이터 실행 상태에서) |
| 6 | `python -m pytest tests/test_cleaner_frames.py -q` → `python -m drivers.cleaner` |
| 7 | `python -m pytest tests/test_chiller.py -q` |
| 9~10 | `python -m pytest tests -q` → `python -m drivers.robot` |
| 11 | 창1 `python run_all.py` · 창2 `python -m collector.collector` · 창3 확인 명령(`specs/DB_SCHEMA.md`) |
| 13 | `python -m pytest 00_baseline/task_B -q` |
| 14~15 | 창3 `streamlit run dashboard/app.py` |

## 5. 백업 (Git 대신)
기능 하나가 동작하면 폴더째 복사합니다.
```
xcopy /E /I /Y c:\semes_temp\semes-fab c:\semes_temp\backup\05_chiller_ok
```
정답을 받을 때도 먼저 내 코드를 백업한 뒤 덮어씁니다. 그래야 [정답과 비교]를 할 수 있습니다.
ChatGPT가 제공 테스트를 바꾸지 않았는지 백업본과 비교합니다:
```
fc tests\test_cleaner_frames.py c:\semes_temp\backup\06_cleaner_ok\tests\test_cleaner_frames.py
```

## 6. 자주 나는 오류
| 증상 | 해결 |
|---|---|
| `No module named 'drivers'` | 프로젝트 루트(`semes-fab`)에서 실행했는지 확인 |
| ConnectionLost(연결 실패), `ConnectionRefusedError` | 시뮬레이터가 켜져 있는지 확인 |
| 포트 사용 중 / 포트를 열 수 없음 | 이미 실행 중인 시뮬레이터가 있음 → 그 창에서 Ctrl+C, 안 보이면 작업 관리자에서 python.exe 종료 |
| 모드를 바꿨는데 반응 없음 | `python set_mode.py`(또는 `type sims\modes\chiller.txt`)로 현재 모드 확인 |
| `st.fragment` 오류 | `python -m pip install -U streamlit` (1.37 이상) |
| `database is locked` | 수집기가 WAL 모드로 DB를 여는지 확인 |
