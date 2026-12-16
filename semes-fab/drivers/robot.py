"""ROBOT-01: LF-terminated JSON and a recoverable TCP connection.

robot_legacy.py remains unchanged for characterization exercises. This driver
uses seconds, assembles fragmented JSON and replaces (including clears) alarms
on every successful status response.
"""

import json
import math
import sys
import time

from .base import (
    ConnectionLost, DeviceError, DriverError, EquipmentDriver, ProtocolError,
)
from .connection import ConnectionManager


STATIONS = ("LP1", "PM1", "PM2", "LL")
DEFAULT_ROUTE = ("LP1", "PM1", "PM2", "LL", "LP1")


class RobotDriver(EquipmentDriver):
    def __init__(
        self, host="127.0.0.1", port=5003, timeout=1.0, sock=None, *,
        connect_fn=None, sleep_fn=None, clock_fn=None,
        retry_delays=(1.0, 2.0, 4.0), stop_event=None,
    ):
        super().__init__("ROBOT-01", host, port)
        self.timeout = timeout
        self.connection = ConnectionManager(
            host, port, timeout, sock, connect_fn=connect_fn,
            sleep_fn=sleep_fn, clock_fn=clock_fn, retry_delays=retry_delays,
            stop_event=stop_event,
        )
        self.last_state = "UNKNOWN"
        self.last_position = None
        self.last_alarm = None
        self._clock = clock_fn or time.monotonic

    @property
    def sock(self):
        return self.connection.sock

    def connect(self):
        self.connection.connect()

    def close(self):
        self.connection.close()

    def _invalid(self, message):
        self.close()
        raise ProtocolError(message)

    def _request(self, payload, *, deadline=None):
        message = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        data = self.connection.request_line(
            message.encode("utf-8") + b"\n", deadline=deadline
        )
        try:
            reply = json.loads(data.decode("utf-8"))
        except (UnicodeError, ValueError) as exc:
            self.close()
            raise ProtocolError("robot response is not valid UTF-8 JSON") from exc
        if not isinstance(reply, dict) or type(reply.get("ok")) is not bool:
            self._invalid("robot response must be an object with a boolean ok")
        if reply["ok"] is False:
            error = reply.get("error")
            if not isinstance(error, str) or not error:
                self._invalid("robot error response is missing its error name")
            raise DeviceError(error)
        return reply

    def get_status(self, *, deadline=None):
        """Return validated robot fields, retaining the raw MOVING state."""
        reply = self._request({"cmd": "status"}, deadline=deadline)
        required = {"state", "position", "wafer", "alarm"}
        if not required.issubset(reply):
            self._invalid("robot status is missing required fields")
        state, position = reply["state"], reply["position"]
        if not isinstance(state, str) or state not in {"IDLE", "MOVING", "ALARM"}:
            self._invalid(f"invalid robot state: {state!r}")
        if not isinstance(position, str) or position not in STATIONS:
            self._invalid(f"invalid robot position: {position!r}")
        if type(reply["wafer"]) is not bool:
            self._invalid("robot wafer field must be boolean")
        alarm = reply["alarm"]
        if alarm is not None:
            if (not isinstance(alarm, dict)
                    or not isinstance(alarm.get("code"), str) or not alarm["code"]
                    or not isinstance(alarm.get("text"), str) or not alarm["text"]):
                self._invalid("invalid robot alarm object")
            alarm = {"code": alarm["code"], "text": alarm["text"]}
        if (state == "ALARM") != (alarm is not None):
            self._invalid("robot state and alarm fields disagree")
        moving_to = reply.get("moving_to")
        if moving_to is not None and (
            not isinstance(moving_to, str) or moving_to not in STATIONS
        ):
            self._invalid("invalid robot moving_to position")

        # Assign None as well: the legacy client retained a cleared alarm.
        self.last_state, self.last_position, self.last_alarm = state, position, alarm
        status = {
            "state": state, "position": position,
            "wafer": reply["wafer"], "alarm": alarm,
        }
        if moving_to is not None:
            status["moving_to"] = moving_to
        return status

    def read_status(self):
        status = self.get_status()
        alarm = status["alarm"]
        detail = (
            f"position={status['position']} "
            f"wafer={'Y' if status['wafer'] else 'N'}"
        )
        if status.get("moving_to") is not None:
            detail += f" moving_to={status['moving_to']}"
        return {
            "equipment": self.equipment,
            "state": "RUN" if status["state"] == "MOVING" else status["state"],
            "temp": None, "pressure": None,
            "alarm_code": alarm["code"] if alarm is not None else None,
            "alarm_text": alarm["text"] if alarm is not None else None,
            "detail": detail,
        }

    @staticmethod
    def _check_station(station):
        if not isinstance(station, str) or station not in STATIONS:
            raise DeviceError(f"BAD_POSITION: {station!r}")

    def move(self, to):
        """Send a move once; never replay after an uncertain response."""
        self._check_station(to)
        self._request({"cmd": "move", "to": to})
        return True

    def reset_alarm(self):
        self._request({"cmd": "reset"})
        return True

    reset = reset_alarm

    def wait_until_idle(self, timeout=10.0, poll_interval=0.2):
        if (isinstance(timeout, bool) or not isinstance(timeout, (int, float))
                or not math.isfinite(timeout) or timeout <= 0):
            raise ProtocolError("motion timeout must be positive seconds")
        if (isinstance(poll_interval, bool)
                or not isinstance(poll_interval, (int, float))
                or not math.isfinite(poll_interval) or poll_interval <= 0):
            raise ProtocolError("poll interval must be positive seconds")
        deadline = self._clock() + timeout
        try:
            while True:
                self.connection.remaining(deadline)
                # Connect, retry waits and send/receive all share this deadline.
                status = self.get_status(deadline=deadline)
                # Parsing and validation are also part of the motion budget.
                self.connection.remaining(deadline)
                if status["state"] == "IDLE":
                    return status
                if status["state"] == "ALARM":
                    raise DeviceError("ALARM while waiting for IDLE")
                self.connection._pause(poll_interval, deadline)
        except ConnectionLost as exc:
            self.close()
            if self._clock() >= deadline:
                raise ConnectionLost(
                    "robot did not become idle before motion deadline"
                ) from exc
            raise

    def move_and_wait(self, to, timeout=10.0, poll_interval=0.2):
        self.move(to)
        status = self.wait_until_idle(timeout, poll_interval)
        if status["position"] != to:
            raise DeviceError(f"robot stopped at {status['position']}, expected {to}")
        return status

    def transfer(self, src, dst):
        self._check_station(src)
        self._check_station(dst)
        if self.get_status()["position"] != src:
            self.move_and_wait(src)
        self.move_and_wait(dst)
        return self.get_status()

    def run_route(self, route=None):
        route = tuple(DEFAULT_ROUTE if route is None else route)
        for station in route:
            self._check_station(station)
        visited = []
        for station in route:
            self.move_and_wait(station)
            visited.append(station)
        return visited


def main():
    driver = RobotDriver()
    try:
        driver.connect()
        for index in range(5):
            print(json.dumps(driver.read_status(), ensure_ascii=False), flush=True)
            if index < 4:
                time.sleep(1)
        return 0
    except DriverError as exc:
        print(f"ROBOT-01: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        driver.close()


if __name__ == "__main__":
    sys.exit(main())
