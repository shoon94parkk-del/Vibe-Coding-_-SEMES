"""12-1 재검토: 외부 접속 없이 임시 DB와 가짜 소켓으로 검증한다."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3

import pytest

from review import status_exporter as exporter


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "fab.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(
            "CREATE TABLE readings(ts TEXT, equipment TEXT, state TEXT, "
            "temp REAL, pressure REAL, detail TEXT, connected INTEGER)"
        )
        connection.executemany(
            "INSERT INTO readings VALUES(?, ?, ?, ?, ?, ?, ?)",
            [
                ("2026-12-01 08:00:00", "CHILLER-01", "RUN", 18.5, None, "", 1),
                ("2026-12-01 08:00:01", "CHILLER-01", "RUN", 18.6, None, "", 1),
                ("2026-12-01 08:00:01", "CLEANER-01", "RUN", 25.3, 101.3, "", 1),
            ],
        )
        connection.commit()
    return path


class FakeSocket:
    def __init__(self, chunks: list[bytes | BaseException]) -> None:
        self.chunks = list(chunks)
        self.sent = bytearray()
        self.timeouts: list[float] = []
        self.closed = False

    def __enter__(self) -> "FakeSocket":
        return self

    def __exit__(self, *exc: object) -> None:
        self.closed = True

    def sendall(self, data: bytes) -> None:
        self.sent.extend(data)

    def settimeout(self, timeout: float) -> None:
        self.timeouts.append(timeout)

    def recv(self, size: int) -> bytes:
        if not self.chunks:
            return b""
        chunk = self.chunks.pop(0)
        if isinstance(chunk, BaseException):
            raise chunk
        if len(chunk) > size:
            self.chunks.insert(0, chunk[size:])
        return chunk[:size]


def local_config() -> exporter.ReportConfig:
    return exporter.ReportConfig("127.0.0.1", "demo", "시험용-가상-비밀번호", use_tls=False)


def test_SQL_삽입문자열이_조회조건을_바꾸지_않는다(db_path: Path) -> None:
    before = db_path.read_bytes()
    assert exporter.find_readings("CHILLER-01' OR 1=1 --", 10, db_path=db_path) == []
    rows = exporter.find_readings("CHILLER-01", 1, db_path=db_path)
    assert len(rows) == 1 and rows[0][3] == 18.6
    assert db_path.read_bytes() == before


def test_DB는_읽기전용이고_없는파일을_만들지_않는다(db_path: Path) -> None:
    with closing(exporter.get_conn(db_path)) as connection:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            connection.execute("DELETE FROM readings")
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")
    missing = db_path.parent / "missing.db"
    with pytest.raises(sqlite3.OperationalError):
        exporter.get_conn(missing)
    assert not missing.exists()


@pytest.mark.parametrize("limit", [-1, 0, exporter.MAX_ROWS + 1, "2", True])
def test_조회개수에_상한과_타입검사를_적용한다(limit: object) -> None:
    with pytest.raises(ValueError):
        exporter.find_readings("CHILLER-01", limit)


def test_응답문자열을_실행하지_않는다(tmp_path: Path) -> None:
    marker = tmp_path / "must_not_exist"
    payload = f"__import__('pathlib').Path({str(marker)!r}).touch()"
    with pytest.raises(ValueError):
        exporter.parse_reply(payload)
    assert not marker.exists()
    assert exporter.parse_reply('{"ok": true}') == {"ok": True}
    for invalid in ('[]', '{"ok": 1}', '{"ok": false}', '{}'):
        with pytest.raises(ValueError):
            exporter.parse_reply(invalid)


def test_분할응답과_시간제한_소켓정리를_확인한다(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    fake = FakeSocket([b'{"ok":', b'true}\n'])
    calls: list[tuple[object, float]] = []

    def connect(address: object, *, timeout: float) -> FakeSocket:
        calls.append((address, timeout))
        return fake

    monkeypatch.setattr(exporter.socket, "create_connection", connect)
    config = local_config()
    assert exporter.send_report([("가상 행",)], config) == {"ok": True}
    assert calls == [(("127.0.0.1", 7000), 1.0)]
    assert fake.closed and all(0 < value <= 1.0 for value in fake.timeouts)
    request = json.loads(fake.sent)
    assert request["rows"] == [["가상 행"]]
    assert request["password"] == config.password
    assert config.password not in repr(config)
    output = capsys.readouterr()
    assert config.password not in output.out + output.err


@pytest.mark.parametrize("chunks, exception", [
    ([b'{"ok":', b''], ConnectionError),
    ([TimeoutError("가상 시간 초과")], TimeoutError),
    ([b'x' * (exporter.MAX_REPLY_BYTES + 1)], ValueError),
])
def test_오류때도_소켓을_닫는다(
    monkeypatch: pytest.MonkeyPatch, chunks: list[bytes | BaseException], exception: type,
) -> None:
    fake = FakeSocket(chunks)
    monkeypatch.setattr(exporter.socket, "create_connection", lambda *a, **kw: fake)
    with pytest.raises(exception):
        exporter.send_report([], local_config())
    assert fake.closed


def test_TLS를_기본사용하고_원격평문접속은_거부한다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = exporter.load_config({
        "REPORT_HOST": "report.example.test", "REPORT_USER": "demo",
        "REPORT_PASSWORD": "가상-비밀",
    })
    raw = FakeSocket([])
    wrapped = FakeSocket([b'{"ok":true}\n'])
    hostnames: list[str] = []

    class FakeTLS:
        def wrap_socket(self, sock: FakeSocket, *, server_hostname: str) -> FakeSocket:
            assert sock is raw
            hostnames.append(server_hostname)
            return wrapped

    monkeypatch.setattr(exporter.socket, "create_connection", lambda *a, **kw: raw)
    monkeypatch.setattr(exporter.ssl, "create_default_context", FakeTLS)
    assert exporter.send_report([], config) == {"ok": True}
    assert hostnames == ["report.example.test"] and raw.closed and wrapped.closed
    with pytest.raises(ValueError):
        exporter.ReportConfig("report.example.test", "demo", "가상", use_tls=False)
    with pytest.raises(ValueError):
        exporter.load_config({})


def test_실패를_숨기지_않고_주기와_DB_재사용을_지킨다(
    monkeypatch: pytest.MonkeyPatch, db_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    original_get_conn = exporter.get_conn
    connections: list[sqlite3.Connection] = []
    outcomes = iter([OSError("비밀값을 포함할 수도 있는 하위 오류"), {"ok": True}, {"ok": True}])
    sleeps: list[float] = []

    def connect(path: str | Path) -> sqlite3.Connection:
        connection = original_get_conn(path)
        connections.append(connection)
        return connection

    def send(rows: object, config: exporter.ReportConfig) -> dict[str, bool]:
        result = next(outcomes)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(exporter, "get_conn", connect)
    monkeypatch.setattr(exporter, "send_report", send)
    result = exporter.run_forever(
        db_path=db_path, config=local_config(), interval=2.0, max_cycles=3, sleep=sleeps.append,
    )
    assert result == (2, 1) and sleeps == [2.0, 2.0]
    assert len(connections) == 1
    with pytest.raises(sqlite3.ProgrammingError):
        connections[0].execute("SELECT 1")
    error = capsys.readouterr().err
    assert "OSError" in error and "비밀값" not in error


@pytest.mark.parametrize("interval", [0.0, -1.0, 3601.0, float("nan")])
def test_반복주기_범위를_제한한다(interval: float) -> None:
    with pytest.raises(ValueError):
        exporter.run_forever(config=local_config(), interval=interval, max_cycles=1)


def test_전송행수_초과는_접속전에_거부한다(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("제한 초과 요청은 소켓을 열면 안 됩니다.")

    monkeypatch.setattr(exporter.socket, "create_connection", forbidden)
    with pytest.raises(ValueError):
        exporter.send_report(([index] for index in range(exporter.MAX_REPORT_ROWS + 1)), local_config())
