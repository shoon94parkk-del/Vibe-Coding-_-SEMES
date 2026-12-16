# 차시별 완료 기준 체크리스트

각 차시 [필수]를 끝내면 체크하고 백업합니다. [심화]는 시간이 남으면 하거나 과제로 합니다.
정해진 시간 안에 [필수]를 못 끝내면 강사 공유 폴더 `answers/`의 해당 차시 정답을 받고, [정답과 비교]로 차이를 정리한 뒤 넘어갑니다.

## 1일차
### 1~2차시 환경·첫 실행
- [ ] `c:\semes_temp\semes-fab`에서 `python --version`, `streamlit version`(1.37 이상) 확인
- [ ] ChatGPT 프로젝트 생성, 사양서 5개 업로드
- [ ] ChatGPT가 만든 에코 서버·클라이언트를 Prompt 창 2개에서 실행 → `HELLO` 출력

### 3차시 사양서 읽기
- [ ] A_chiller.md의 모호한 점 2개 이상 정리 (예: 소문자 명령, ERR 처리, 시간 초과 처리)

### 4차시 지침·인터페이스·실습 도구
- [ ] 프로젝트 지침 붙여 넣기 (`docs/CHATGPT_PROJECT_INSTRUCTIONS.txt`)
- [ ] `drivers/base.py`와 `specs/STATUS_FORMAT.md` 읽고 공통 형식 설명 가능
- [ ] [필수] `set_mode.py` 직접 지시 → `python -m pytest tests/test_set_mode.py -q` 통과 (10분)
- [ ] [필수] `run_all.py` 직접 지시 → 3종 listening, Ctrl+C 후 바로 재실행 가능 (15분)
- [ ] [필수] 시간 초과 시 정답을 받고 [정답과 비교]로 차이 3가지 메모 (5분)

### 5차시 장비 A
- [ ] [필수] 내가 만든 `run_all.py`로 시뮬레이터 실행, `set_mode.py`로 모드 전환 확인
- [ ] [필수] `drivers/chiller.py` → `python -m drivers.chiller`로 상태 5회 출력
- [ ] [필수] 생성자가 `sock=` 인자로 가짜 소켓을 받을 수 있음
- [ ] [필수] alarm 모드: `state=ALARM`, `alarm_code=C101` / drop 모드: `ConnectionLost`
- [ ] [심화] error 모드: `DeviceError` / delay 모드: 1초 후 `ConnectionLost`

### 6차시 장비 B
- [ ] [필수] `drivers/cleaner_protocol.py` → `tests/test_cleaner_frames.py` 전부 통과
- [ ] [필수] `drivers/cleaner.py` → 온도·압력 정상 출력
- [ ] [심화] error 모드 `DeviceError`, 나눠 오는 프레임 테스트 추가

### 7차시 테스트
- [ ] [필수] `tests/test_chiller.py`에 정상·ERR·나눠 도착·타임아웃·끊김 5개 테스트 통과
- [ ] [필수] ChatGPT가 테스트 기대값을 바꾸지 않았는지 백업본과 비교

### 보충(30분)·8차시
- [ ] 5~7차시 미완료 항목 해결, 조 편성, 대시보드 화면 아이디어 메모

## 2일차
### 9차시 레거시 분석
- [ ] [필수] robot_legacy.py의 호출 흐름·의심 지점 목록 (조원과 비교)
- [ ] [필수] 현재 동작을 고정하는 FakeSocket 테스트 통과 (고치지 않음)
- [ ] [심화] Mermaid 상태 흐름도

### 10차시 로봇 드라이버·연결 관리자
- [ ] [필수] 의심 지점마다 재현 테스트 → 실패 확인 → 수정 → 통과
- [ ] [필수] `drivers/connection.py`(재시도 1·2·4초, 타임아웃 1초)
- [ ] [필수] `drivers/robot.py`(공통 인터페이스 + 연결 관리자) → `python -m drivers.robot`
- [ ] [필수] 로봇 drop → normal 전환 시 자동 재접속 확인
- [ ] [심화] 장비 A·B에도 연결 관리자 적용

### 11차시 수집기
- [ ] [필수] `collector/collector.py` 실행, readings에 장비 3종 기록 확인
- [ ] [필수] 로봇 drop 시 로봇만 OFFLINE, 나머지 수집 계속, normal로 돌리면 복귀
- [ ] [필수] cleaner alarm 시 alarms에 한 줄만 추가
- [ ] [심화] delay 모드에서 수집 주기 영향 측정

### 12차시 리뷰
- [ ] [필수] `review/status_exporter.py`를 ChatGPT로 리뷰 → 체크리스트로 사람이 확인
- [ ] [필수] 동료 조 drivers/collector 리뷰 결과 전달
- [ ] [심화] 팀 규칙 초안

### 13차시 ChatGPT 활용 과제·설계
- [ ] 과제 B를 ChatGPT로 20분 풀고 `results/time_record.csv`에 기록
- [ ] 대시보드 화면 설계서(영역·데이터·새로고침 주기) 작성

### 14~15차시 대시보드
- [ ] [필수] 상태 카드 3개(OFFLINE은 "연결 끊김")
- [ ] [필수] 온도·압력 추이 차트
- [ ] [필수] 알람 목록 최신 20건
- [ ] [필수] `st.fragment(run_every="2s")` 자동 새로고침, DB 읽기 전용
- [ ] [필수] alarm·drop·normal 전환이 화면에 반영되는지 시연 리허설
- [ ] [선택] 장비 필터, 알람 강조, CSV 내보내기 등

### 16차시
- [ ] 발표 4분, PC 정리 확인표(`docs/PC_CLEANUP_CHECKLIST.md`) 제출
