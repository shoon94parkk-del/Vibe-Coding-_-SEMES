# 연습문제 13-1: Streamlit 미니앱

이 폴더에 `mini_app.py`를 ChatGPT로 만듭니다.

- 장비 선택 상자(CHILLER-01 / CLEANER-01 / ROBOT-01)와 기간 슬라이더(1~10분)
- fab.db의 readings에서 선택한 장비·기간의 행을 표로 보여 주기
- fab.db는 프로젝트 루트에 있으므로, 이 파일 위치 기준으로 `../../fab.db`를 찾게 합니다

실행 (프로젝트 루트에서, 수집기가 실행 중이어야 합니다):
```
streamlit run exercises/13/mini_app.py
```
위젯을 바꿀 때마다 스크립트 전체가 다시 실행되어 표가 바뀌는 것을 확인합니다.
