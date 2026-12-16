"""Print the last five minutes of equipment statistics without writing the DB."""

import argparse
import os
from pathlib import Path
import sqlite3
import sys

from dashboard.data import ReadStore


ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description="장비별 최근 수집 통계를 조회합니다.")
    parser.add_argument("--db", type=Path, default=Path(os.environ.get("SEMES_DB_PATH", ROOT / "fab.db")))
    parser.add_argument("--minutes", type=int, choices=range(1, 61), default=5, metavar="1..60")
    args = parser.parse_args(argv)
    try:
        with ReadStore(args.db) as store:
            rows = store.report(minutes=args.minutes)
    except (OSError, sqlite3.Error) as exc:
        print(f"보고서 조회 오류: {exc}", file=sys.stderr)
        return 1
    print(f"최근 {args.minutes}분 장비별 통계")
    print(f"{'장비':<14} {'평균 온도(℃)':>12} {'OFFLINE 횟수':>12} {'알람 개수':>10}")
    for row in rows:
        average = "—" if row["avg_temp"] is None else f"{row['avg_temp']:.1f}"
        print(f"{row['equipment']:<14} {average:>12} {row['offline_count']:>12} {row['alarm_count']:>10}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
