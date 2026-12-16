"""실습 5-3. 실행: python -m tools.watch_chiller [--count 5]"""

import argparse
import time

from drivers.base import ConnectionLost, DriverError
from drivers.chiller import ChillerDriver


def watch(driver=None, count=None, sleep_fn=time.sleep, output=print):
    driver = driver or ChillerDriver()
    attempt = 0
    try:
        while count is None or attempt < count:
            delay = 1.0
            try:
                driver.connect()
                temperature = driver.read_temp()
                if temperature > 19.0:
                    output(f"[경고] CHILLER-01 {temperature:.1f}℃: 기준 19.0℃ 초과")
                else:
                    output(f"[정상] CHILLER-01 {temperature:.1f}℃")
            except ConnectionLost as exc:
                driver.close()
                delay = 3.0
                output(f"[재연결] {exc}; 3초 후 다시 연결합니다.")
            except DriverError as exc:
                output(f"[장비/통신 오류] {exc}")
            attempt += 1
            if count is None or attempt < count:
                sleep_fn(delay)
    except KeyboardInterrupt:
        output("온도 감시 종료.")
    finally:
        driver.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="칠러 온도 감시 및 연결 복구")
    parser.add_argument("--count", type=int, help="지정 횟수만 확인 (생략하면 계속 실행)")
    args = parser.parse_args(argv)
    if args.count is not None and args.count < 1:
        parser.error("--count는 1 이상이어야 합니다.")
    watch(count=args.count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
