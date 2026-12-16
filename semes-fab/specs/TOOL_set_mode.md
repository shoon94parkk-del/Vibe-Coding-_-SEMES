# 실습 도구 1: set_mode.py (4차시, 10분)

시뮬레이터의 모드를 명령 한 줄로 바꾸는 도구입니다. 이 사양서를 ChatGPT에 첨부하고 직접 지시해서 만드세요.

## 배경
- 시뮬레이터 3종은 요청을 받을 때마다 `sims/modes/<장비>.txt` 파일을 읽어 동작 모드를 정합니다.
- 장비: `chiller`, `cleaner`, `robot`
- 모드: `normal`, `alarm`, `delay`, `error`, `drop`
- 파일 내용은 모드 이름 한 단어입니다(앞뒤 공백·줄바꿈은 무시됨).

## 만들 파일
프로젝트 루트의 `set_mode.py` (표준 라이브러리만 사용)

## 동작

| 실행 | 결과 |
|---|---|
| `python set_mode.py` | 세 장비의 현재 모드를 한 줄씩 출력하고 종료 코드 0 |
| `python set_mode.py robot drop` | `sims/modes/robot.txt`를 `drop`으로 바꾸고, 세 장비의 현재 모드를 출력, 종료 코드 0 |
| `python set_mode.py all normal` | 세 장비 모두 `normal` |
| 장비나 모드 이름이 틀림, 인자 개수가 틀림 | 사용법을 출력하고 종료 코드 1, **파일은 바꾸지 않음** |

## 조건
- 어느 폴더에서 실행해도 **set_mode.py가 있는 폴더 기준**의 `sims/modes/`를 바꿔야 합니다.
- 파일은 UTF-8로, `모드이름` + 줄바꿈으로 씁니다.
- 모드 파일이 없거나 읽을 수 없으면 현재 모드를 `normal`로 표시합니다.

## 완료 기준
1. 제공 테스트 통과: `python -m pytest tests/test_set_mode.py -q`
2. 시뮬레이터를 켠 상태에서 `python set_mode.py chiller alarm` → 시뮬레이터 응답이 바뀜

## 막혔을 때
- 10분이 지나면 강사 공유 폴더 `answers/04_tools/set_mode.py`를 받아 다음으로 넘어갑니다.
- 받은 정답과 내 코드를 `templates.txt`의 **[정답과 비교]**로 ChatGPT에 비교시킵니다.
- 도구 없이도 실습은 계속할 수 있습니다: Anaconda Prompt에서 `echo alarm > sims\modes\chiller.txt`
