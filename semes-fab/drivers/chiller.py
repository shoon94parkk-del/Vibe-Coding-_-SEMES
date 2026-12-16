"""CHILLER-01: ASCII commands and CRLF responses."""

import json
import math
import re
import sys
import time

from .base import DeviceError, DriverError, EquipmentDriver, ProtocolError
from .connection import ConnectionManager


class ChillerDriver(EquipmentDriver):
    _MAX_LINE_BYTES = 4096

    def __init__(
        self, host="127.0.0.1", port=5001, timeout=1.0, sock=None, *,
        connect_fn=None, sleep_fn=None, clock_fn=None,
        retry_delays=(1.0, 2.0, 4.0), stop_event=None,
    ):
        super().__init__("CHILLER-01", host, port)
        self.timeout = timeout
        self.connection = ConnectionManager(
            host, port, timeout, sock, connect_fn=connect_fn,
            sleep_fn=sleep_fn, clock_fn=clock_fn, retry_delays=retry_delays,
            stop_event=stop_event,
        )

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

    def _request(self, command):
        try:
            response = self.connection.request_line(
                command.encode("ascii") + b"\r\n", delimiter=b"\r\n",
                max_bytes=self._MAX_LINE_BYTES,
            ).decode("ascii")
        except UnicodeError as exc:
            self.close()
            raise ProtocolError("chiller response is not ASCII") from exc
        if any(ord(char) < 32 or ord(char) > 126 for char in response):
            self._invalid("chiller response must be printable ASCII without controls")
        if response.startswith("ERR"):
            raise DeviceError(response)
        return response

    def _value(self, command, prefix):
        response = self._request(command)
        expected = prefix + ","
        if not response.startswith(expected):
            self._invalid(f"expected {prefix} response, received {response!r}")
        return response[len(expected):]

    def read_id(self):
        identity = self._value("ID?", "ID")
        if identity != self.equipment:
            self._invalid(f"unexpected equipment ID: {identity!r}")
        return identity

    def read_temp(self):
        value = self._value("TEMP?", "TEMP")
        if re.fullmatch(r"[+-]?[0-9]+\.[0-9]", value) is None:
            self._invalid(f"invalid chiller temperature: {value!r}")
        temperature = float(value)
        if not math.isfinite(temperature):
            self._invalid("chiller temperature must be finite")
        return temperature

    def read_state(self):
        state = self._value("STATE?", "STATE")
        if state not in {"RUN", "ALARM"}:
            self._invalid(f"invalid chiller state: {state!r}")
        return state

    def read_alarm(self):
        response = self._request("ALARM?")
        if response == "ALARM,NONE":
            return None, None
        parts = response.split(",", 2)
        if (len(parts) != 3 or parts[0] != "ALARM" or not parts[1]
                or any(char.isspace() for char in parts[1])
                or parts[1] == "NONE" or not parts[2].strip()):
            self._invalid(f"invalid chiller alarm: {response!r}")
        return parts[1], parts[2]

    def reset_alarm(self):
        """Send RESET once. Its outcome is unknown if the connection is lost."""
        response = self._request("RESET")
        if response != "OK":
            raise DeviceError(f"RESET was not acknowledged: {response!r}")
        return True

    def read_status(self):
        temperature = self.read_temp()
        state = self.read_state()
        alarm_code, alarm_text = self.read_alarm()
        return {
            "equipment": self.equipment, "state": state,
            "temp": temperature, "pressure": None,
            "alarm_code": alarm_code, "alarm_text": alarm_text, "detail": "",
        }


def main():
    driver = ChillerDriver()
    try:
        driver.connect()
        print(driver.read_id(), flush=True)
        for index in range(5):
            print(json.dumps(driver.read_status(), ensure_ascii=False), flush=True)
            if index < 4:
                time.sleep(1)
        return 0
    except DriverError as exc:
        print(f"CHILLER-01: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        driver.close()


if __name__ == "__main__":
    sys.exit(main())
