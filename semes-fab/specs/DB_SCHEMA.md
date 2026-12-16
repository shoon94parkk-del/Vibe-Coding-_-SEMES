# SQLite 데이터베이스 스키마

- 파일: 프로젝트 루트의 `fab.db` (수집기가 처음 실행될 때 만듭니다)
- 설치할 것 없음: Python에 `sqlite3`가 기본 포함되어 있습니다.
- 쓰는 쪽은 수집기 하나, 대시보드는 읽기만 합니다.

```sql
-- 수집기가 DB를 처음 열 때 한 번 실행 (쓰는 동안에도 대시보드가 읽을 수 있게)
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS readings (
  ts TEXT NOT NULL,          -- 'YYYY-MM-DD HH:MM:SS' (PC 현지 시각)
  equipment TEXT NOT NULL,   -- CHILLER-01 / CLEANER-01 / ROBOT-01
  state TEXT NOT NULL,       -- IDLE / RUN / ALARM / OFFLINE
  temp REAL,
  pressure REAL,
  detail TEXT,
  connected INTEGER NOT NULL -- 1 연결, 0 끊김
);

CREATE TABLE IF NOT EXISTS alarms (
  ts TEXT NOT NULL,
  equipment TEXT NOT NULL,
  code TEXT NOT NULL,
  message TEXT
);
```

## 기록 규칙
- `readings`: 1초마다 장비별로 한 줄씩. 연결 실패면 `state='OFFLINE'`, `connected=0`.
- `alarms`: 장비 상태가 **ALARM이 아니다가 ALARM으로 바뀌는 순간에만** 한 줄 (알람이 계속되는 동안 매초 쌓지 않음).

## 확인 명령 (Anaconda Prompt, 프로젝트 루트)

```
python -c "import sqlite3; c=sqlite3.connect('fab.db'); print(c.execute('select ts, equipment, state, connected from readings order by rowid desc limit 6').fetchall())"
python -c "import sqlite3; c=sqlite3.connect('fab.db'); print(c.execute('select * from alarms order by rowid desc limit 5').fetchall())"
```
