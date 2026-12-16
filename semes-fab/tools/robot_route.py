"""실습 10-2. 실행: python -m tools.robot_route"""

from drivers.base import DeviceError, DriverError
from drivers.robot import RobotDriver

ROUTE = ("LP1", "PM1", "PM2", "LL")


def run_route(driver=None, output=print):
    driver = driver or RobotDriver()
    try:
        driver.connect()
        # 시뮬레이터의 자동 이동이 진행 중이면 처음에 IDLE을 기다린다.
        driver.wait_until_idle()
        for number, destination in enumerate(ROUTE, 1):
            driver.move_and_wait(destination)
            output(f"{number}/4: {destination} 도착, IDLE 확인")
        output("경로 4단계 완료.")
        return 0
    except DeviceError as exc:
        if "ALARM" in str(exc).upper():
            output(f"ALARM으로 중단: {exc}")
        elif "BUSY" in str(exc).upper():
            output(f"BUSY로 중단: {exc}")
        else:
            output(f"장비 오류로 중단: {exc}")
        return 1
    except DriverError as exc:
        output(f"통신 오류로 중단: {exc}")
        return 1
    except KeyboardInterrupt:
        output("사용자가 경로 실행을 중단했습니다.")
        return 130
    finally:
        driver.close()


if __name__ == "__main__":
    raise SystemExit(run_route())
