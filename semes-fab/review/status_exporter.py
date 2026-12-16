"""12-1 실습: 읽기 전용 DB와 제한된 JSON 전송을 사용하는 개선 예제.

원본의 서버 주소로 접속하지 않는다. REPORT_HOST / REPORT_USER /
REPORT_PASSWORD 환경 변수가 있어야 실행된다. 실제 리포트 서버 사양은
제공되지 않았으므로 JSON 한 줄 요청·응답은 이 예제의 명시적 계약이다.
"""

import argparse
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import closing, ExitStack
from dataclasses import dataclass, field
from itertools import islice
import json
import math
import os
from pathlib import Path
import socket
import sqlite3
import ssl
import sys
import time


DB_PATH = Path(__file__).resolve().parents[1] / "fab.db"
EQUIPMENT = ("CHILLER-01", "CLEANER-01", "ROBOT-01")
MAX_ROWS = 1000
MAX_REPORT_ROWS = MAX_ROWS * len(EQUIPMENT)
MAX_REPLY_BYTES = 65536
MAX_REPORT_BYTES = 1024 * 1024
Row = tuple[object, ...]


@dataclass(frozen=True)
class ReportConfig:
    """인증 정보는 환경에서 받고 비밀번호는 객체 표시에서도 제외한다."""

    host: str
    user: str
    password: str = field(repr=False)
    port: int = 7000
    timeout: float = 1.0
    use_tls: bool = True

    def __post_init__(self) -> None:
        if not self.host or not self.user or not self.password:
            raise ValueError("REPORT_HOST, REPORT_USER, REPORT_PASSWORD가 필요합니다.")
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("REPORT_PORT는 1~65535 사이 정수여야 합니다.")
        if not math.isfinite(self.timeout) or not 0 < self.timeout <= 60:
            raise ValueError("REPORT_TIMEOUT은 0초 초과, 60초 이하여야 합니다.")
        if not self.use_tls and self.host not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("TLS 없는 전송은 로컬 실습 서버에만 허용합니다.")


def load_config(environ: Mapping[str, str] | None = None) -> ReportConfig:
    """환경 변수를 읽으며 비밀값이나 기존의 가상 사내 주소를 기본값으로 쓰지 않는다."""
    env = os.environ if environ is None else environ
    tls = env.get("REPORT_TLS", "1")
    if tls not in {"0", "1"}:
        raise ValueError("REPORT_TLS는 0 또는 1이어야 합니다.")
    return ReportConfig(
        host=env.get("REPORT_HOST", "").strip(),
        user=env.get("REPORT_USER", ""),
        password=env.get("REPORT_PASSWORD", ""),
        port=int(env.get("REPORT_PORT", "7000")),
        timeout=float(env.get("REPORT_TIMEOUT", "1.0")),
        use_tls=tls == "1",
    )


def get_conn(db_path: str | Path = DB_PATH) -> sqlite3.Connection:
    """존재하는 DB만 읽기 전용으로 열고 없으면 오류를 낸다."""
    uri = Path(db_path).expanduser().resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=1.0)
    try:
        connection.execute("PRAGMA query_only = ON")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def _validate_limit(limit: int) -> None:
    if type(limit) is not int or not 1 <= limit <= MAX_ROWS:
        raise ValueError(f"조회 개수는 1~{MAX_ROWS} 사이 정수여야 합니다.")


def find_readings(
    equipment: str, limit: int, *, conn: sqlite3.Connection | None = None,
    db_path: str | Path = DB_PATH,
) -> list[Row]:
    """장비명과 개수를 SQL 값으로 바인딩하며 소유한 연결만 닫는다."""
    _validate_limit(limit)
    if not isinstance(equipment, str) or not equipment:
        raise ValueError("장비명을 문자열로 지정하세요.")
    if conn is None:
        with closing(get_conn(db_path)) as owned:
            return find_readings(equipment, limit, conn=owned)
    sql = (
        "SELECT ts, equipment, state, temp, pressure, detail, connected "
        "FROM readings WHERE equipment = ? ORDER BY ts DESC, rowid DESC LIMIT ?"
    )
    return conn.execute(sql, (equipment, limit)).fetchall()


def export_all(
    limit: int = 100, *, conn: sqlite3.Connection | None = None,
    db_path: str | Path = DB_PATH,
) -> list[Row]:
    """장비별 제한 개수만 읽고 세 장비가 하나의 DB 연결을 공유한다."""
    _validate_limit(limit)
    if conn is None:
        with closing(get_conn(db_path)) as owned:
            return export_all(limit, conn=owned)
    return [row for equipment in EQUIPMENT
            for row in find_readings(equipment, limit, conn=conn)]


def parse_reply(text: str) -> dict[str, object]:
    """외부 문자열을 실행하지 않고 명시된 JSON 승인 응답만 해석한다."""
    result = json.loads(text)
    if not isinstance(result, dict) or type(result.get("ok")) is not bool:
        raise ValueError("응답은 bool 형식의 ok 키가 있는 JSON 객체여야 합니다.")
    if not result["ok"]:
        raise ValueError("리포트 서버가 요청을 거부했습니다.")
    return result


def _receive_reply(client: socket.socket, timeout: float) -> str:
    """LF까지 모으며 응답 크기와 전체 응답 대기 제한을 지킨다."""
    buffer = bytearray()
    deadline = time.monotonic() + timeout
    while b"\n" not in buffer:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("리포트 응답 시간 제한을 초과했습니다.")
        client.settimeout(remaining)
        chunk = client.recv(min(4096, MAX_REPLY_BYTES + 1 - len(buffer)))
        if not chunk:
            raise ConnectionError("JSON 응답이 끝나기 전에 연결이 종료되었습니다.")
        buffer.extend(chunk)
        line_size = buffer.find(b"\n") if b"\n" in buffer else len(buffer)
        if line_size > MAX_REPLY_BYTES:
            raise ValueError("리포트 응답 크기 제한을 초과했습니다.")
    return bytes(buffer).split(b"\n", 1)[0].decode("utf-8")


def _make_report(rows: Iterable[Sequence[object]], config: ReportConfig) -> bytes:
    selected = list(islice(rows, MAX_REPORT_ROWS + 1))
    if len(selected) > MAX_REPORT_ROWS:
        raise ValueError("한 번에 전송할 행 수를 초과했습니다.")
    body = {"user": config.user, "password": config.password, "rows": selected}
    try:
        packet = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8") + b"\n"
    except (TypeError, ValueError) as exc:
        raise ValueError("리포트 행을 JSON으로 변환할 수 없습니다.") from exc
    if len(packet) > MAX_REPORT_BYTES:
        raise ValueError("한 번에 전송할 데이터 크기를 초과했습니다.")
    return packet


def send_report(
    rows: Iterable[Sequence[object]], config: ReportConfig | None = None
) -> dict[str, object]:
    """기본 TLS 연결로 JSON 한 줄을 보내고 자원은 성공·실패 모두 정리한다."""
    settings = load_config() if config is None else config
    packet = _make_report(rows, settings)
    with ExitStack() as stack:
        client = stack.enter_context(socket.create_connection(
            (settings.host, settings.port), timeout=settings.timeout
        ))
        if settings.use_tls:
            client = stack.enter_context(ssl.create_default_context().wrap_socket(
                client, server_hostname=settings.host
            ))
        client.settimeout(settings.timeout)
        client.sendall(packet)
        return parse_reply(_receive_reply(client, settings.timeout))


def run_forever(
    *, db_path: str | Path = DB_PATH, config: ReportConfig | None = None,
    interval: float = 10.0, max_cycles: int | None = None, limit: int = 100,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[int, int]:
    """실패도 기록하고 1~3600초 간격으로 재시도하며 DB 연결은 재사용한다."""
    if not math.isfinite(interval) or not 1 <= interval <= 3600:
        raise ValueError("전송 간격은 1~3600초 사이여야 합니다.")
    if max_cycles is not None and (type(max_cycles) is not int or max_cycles < 1):
        raise ValueError("실행 횟수는 1 이상의 정수여야 합니다.")
    _validate_limit(limit)
    settings = load_config() if config is None else config
    succeeded = failed = 0
    with closing(get_conn(db_path)) as connection:
        while max_cycles is None or succeeded + failed < max_cycles:
            try:
                send_report(export_all(limit, conn=connection), settings)
                succeeded += 1
            except (OSError, ValueError, sqlite3.Error) as exc:
                failed += 1
                print(f"리포트 전송 실패: {type(exc).__name__}", file=sys.stderr)
            if max_cycles is None or succeeded + failed < max_cycles:
                sleep(interval)
    return succeeded, failed


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="가상 리포트 서버에 상태를 전송합니다.")
    parser.add_argument("--db", type=Path, default=DB_PATH)
    parser.add_argument("--interval", type=float, default=10.0)
    parser.add_argument("--limit", type=int, default=100)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--cycles", type=int, default=1)
    group.add_argument("--forever", action="store_true")
    args = parser.parse_args(argv)
    try:
        sent, failed = run_forever(
            db_path=args.db, interval=args.interval, limit=args.limit,
            max_cycles=None if args.forever else args.cycles,
        )
    except KeyboardInterrupt:
        print("리포트 전송을 종료합니다.")
        return 0
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"설정 또는 DB 오류: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(f"리포트 전송 결과: 성공 {sent}회, 실패 {failed}회")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
