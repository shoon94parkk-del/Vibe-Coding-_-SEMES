# Python 요약 자료 (이 과정에서 쓰는 것만)

ChatGPT가 만든 코드를 **읽고 검증**하기 위한 최소한의 문법입니다. 외울 필요는 없고 옆에 두고 봅니다.

## 1. 실행 기본 (Anaconda Prompt)
```
cd c:\semes_temp\semes-fab         프로젝트 루트로 이동 (항상 여기서 실행)
python run_all.py                  파일 실행
python -m drivers.chiller          패키지 안의 모듈 실행 (drivers/chiller.py)
python -m pytest tests -q          테스트 실행
streamlit run dashboard/app.py     대시보드 실행
Ctrl+C                             실행 중인 프로그램 종료
```
`ModuleNotFoundError: No module named 'drivers'` → 프로젝트 루트가 아닌 곳에서 실행한 것입니다.

## 1-1. 명령줄 인자와 다른 프로그램 실행 (4차시 도구)
```python
import os, subprocess, sys
sys.argv                                  # python set_mode.py robot drop → ['set_mode.py', 'robot', 'drop']
sys.exit(1)                               # 종료 코드 1로 끝내기 (0 = 정상)
ROOT = os.path.dirname(os.path.abspath(__file__))   # 이 파일이 있는 폴더 (실행 위치와 무관)
os.path.join(ROOT, "sims", "modes", "robot.txt")

p = subprocess.Popen([sys.executable, "sims/sim_chiller.py"])   # 다른 파이썬 프로그램을 별도 프로세스로
p.poll()          # 실행 중이면 None, 끝났으면 종료 코드
p.terminate()     # 종료 요청
p.wait(timeout=3) # 끝날 때까지 기다림 (시간 초과 시 subprocess.TimeoutExpired)
p.kill()          # 강제 종료
```
`try: ... except KeyboardInterrupt:` 로 Ctrl+C를 잡고, `finally:`에서 자식 프로세스를 정리합니다.

## 2. 문자열과 바이트
```python
"TEMP?\r\n".encode("ascii")      # str → bytes  b'TEMP?\r\n'
b"TEMP,18.5".decode("ascii")      # bytes → str
"TEMP,18.5".split(",")            # ['TEMP', '18.5']
float("18.5")                     # 18.5 (숫자가 아니면 ValueError)
bytes.fromhex("02 01 10 11 03")   # 16진수 문자열 → bytes
b"\x02\x01".hex(" ")              # '02 01'
data[0]                           # bytes의 한 바이트는 int (0~255)
```

## 3. struct (바이너리 숫자)
```python
import struct
struct.unpack(">HH", b"\x00\xfd\x03\xf5")   # (253, 1013)  > 빅엔디안, H 2바이트 부호 없음
struct.pack(">H", 0xB201)                    # b'\xb2\x01'
a ^ b                                        # XOR (체크섬)
```

## 4. TCP 소켓
```python
import socket
s = socket.create_connection(("127.0.0.1", 5001), timeout=1.0)   # 타임아웃은 '초'
s.sendall(b"TEMP?\r\n")
buf = b""
while b"\r\n" not in buf:          # TCP는 나눠 올 수 있다 → 끝 표시가 올 때까지 모은다
    chunk = s.recv(1024)
    if not chunk:                  # b"" = 상대가 연결을 끊음
        raise ConnectionError("끊김")
    buf += chunk
s.close()
```
`socket.timeout`(= `TimeoutError`)은 시간 초과, `ConnectionRefusedError`는 서버가 꺼져 있음.

## 5. 클래스와 추상 클래스
```python
from abc import ABC, abstractmethod

class EquipmentDriver(ABC):
    def __init__(self, equipment, host, port):
        self.equipment = equipment             # self = 이 객체 자신
    @abstractmethod
    def read_status(self) -> dict: ...         # 자식 클래스가 반드시 구현

class ChillerDriver(EquipmentDriver):          # 상속
    def __init__(self, host="127.0.0.1", port=5001, sock=None):
        super().__init__("CHILLER-01", host, port)
        self.sock = sock                       # 테스트에서 가짜 소켓을 넣을 수 있게
    def read_status(self):
        return {"equipment": self.equipment, "state": "RUN"}

with ChillerDriver() as d:                     # __enter__/__exit__: 끝나면 자동 close
    print(d.read_status())
```

## 6. 예외
```python
class DriverError(Exception): pass
class ConnectionLost(DriverError): pass

try:
    value = float(text)
except ValueError as e:
    raise ProtocolError(f"형식 오류: {text!r}") from e    # 원인을 이어서 다시 던짐
finally:
    sock.close()                                         # 성공·실패와 상관없이 실행
```
`except:` + `pass` 는 오류를 숨기므로 쓰지 않습니다.

## 7. JSON
```python
import json
json.dumps({"cmd": "status"})          # dict → '{"cmd": "status"}'
json.loads('{"ok": true}')             # str → {'ok': True}   (true/null → True/None)
```

## 8. pytest
```python
import pytest

def test_정상_응답():                    # test_로 시작하는 함수가 테스트
    assert parse("TEMP,18.5") == 18.5

def test_오류_응답():
    with pytest.raises(DeviceError):    # 이 예외가 나야 통과
        parse("ERR,SIMULATED")
```
실패 메시지 전체를 ChatGPT에 붙여 넣되, **"테스트 기대값은 바꾸지 마"**를 꼭 붙입니다.

## 9. sqlite3
```python
import sqlite3
conn = sqlite3.connect("fab.db")
conn.execute("PRAGMA journal_mode=WAL")
conn.execute("INSERT INTO readings VALUES (?,?,?,?,?,?,?)", (ts, eq, state, t, p, d, 1))  # ? 자리표시자
conn.commit()
rows = conn.execute("SELECT * FROM alarms ORDER BY rowid DESC LIMIT 20").fetchall()
```

## 10. Streamlit
```python
import streamlit as st
st.title("제목"); st.metric("CHILLER-01", "RUN"); st.line_chart(df); st.dataframe(df)

@st.cache_resource                 # DB 연결은 한 번만 만들어 재사용
def get_conn(): return sqlite3.connect("fab.db", check_same_thread=False)

@st.fragment(run_every="2s")      # 이 함수 영역만 2초마다 다시 실행 (Streamlit 1.37 이상)
def live(): ...
```
버전 확인: `streamlit version`
