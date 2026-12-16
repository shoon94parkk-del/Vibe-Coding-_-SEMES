# dashboard/ — 14~15차시에 ChatGPT로 `app.py`를 만듭니다

첨부할 파일: 13차시 화면 설계서, `specs/DB_SCHEMA.md`, `specs/STATUS_FORMAT.md`

필수 기능 (하나씩 만들고, 동작하면 백업)
1. 장비 상태 카드 3개 — RUN 초록, ALARM 빨강, OFFLINE은 회색 "연결 끊김"
2. 온도·압력 추이 차트 (최근 10분)
3. 알람 목록 최신 20건
4. `@st.fragment(run_every="2s")`로 바뀌는 영역만 2초마다 새로고침, DB 연결은 `@st.cache_resource`

제약: fab.db는 읽기만 한다(장비에 직접 연결하지 않음). 파일 전체로 받는다.

실행: `streamlit run dashboard/app.py` (수집기가 실행 중이어야 데이터가 보입니다)
