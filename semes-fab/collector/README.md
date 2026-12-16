# collector/ — 11차시에 ChatGPT로 `collector.py`를 만듭니다

첨부할 파일: `drivers/base.py`, `drivers/chiller.py`, `drivers/cleaner.py`, `drivers/robot.py`,
`specs/STATUS_FORMAT.md`, `specs/DB_SCHEMA.md`

요구사항
1. 장비 3종을 1초마다 순회하며 `read_status()`
2. 결과를 `fab.db`의 readings에 한 줄씩 저장 (`PRAGMA journal_mode=WAL`)
3. 예외(DriverError)면 `close()` 후 `state=OFFLINE, connected=0`으로 저장하고 다음 장비 계속, 다음 주기에 다시 연결
4. ALARM으로 바뀌는 순간에만 alarms에 한 줄
5. Ctrl+C면 연결을 닫고 종료

실행: `python -m collector.collector`
