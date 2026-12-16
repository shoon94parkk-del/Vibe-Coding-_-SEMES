"""CLEANER-01: binary framing, sensor conversion and common status."""

import json
import struct
import sys
import time

from .base import (
    ConnectionLost, DeviceError, DriverError, EquipmentDriver, ProtocolError,
)
from .cleaner_protocol import FrameBuffer, decode_frame, encode_frame
from .connection import ConnectionManager


STATE_NAMES = {0: "IDLE", 1: "RUN", 2: "ALARM"}
ERROR_NAMES = {1: "checksum error", 2: "unknown command", 3: "device internal error"}
ALARM_NAMES = {0xB201: "Nozzle pressure low"}


class CleanerDriver(EquipmentDriver):
    def __init__(
        self, host="127.0.0.1", port=5002, timeout=1.0, sock=None, *,
        connect_fn=None, sleep_fn=None, clock_fn=None,
        retry_delays=(1.0, 2.0, 4.0), stop_event=None,
    ):
        super().__init__("CLEANER-01", host, port)
        self.timeout = timeout
        self.connection = ConnectionManager(
            host, port, timeout, sock, connect_fn=connect_fn,
            sleep_fn=sleep_fn, clock_fn=clock_fn, retry_delays=retry_delays,
            stop_event=stop_event,
        )
        self._frames = FrameBuffer()

    @property
    def sock(self):
        return self.connection.sock

    def connect(self):
        self.connection.connect()

    def close(self):
        self._frames.clear()
        self.connection.close()

    def _invalid(self, message):
        self.close()
        raise ProtocolError(message)

    def _request(self, command, expected_length):
        def receive_frame(manager, deadline):
            while True:
                frame = self._frames.pop_frame()
                if frame is not None:
                    return decode_frame(frame)
                self._frames.feed(manager.receive(deadline))

        try:
            response_command, data = self.connection.exchange(
                encode_frame(command), receive_frame
            )
        except (ConnectionLost, ProtocolError):
            self.close()
            raise
        if response_command == 0xEE:
            if len(data) != 1:
                self._invalid("ERROR response must contain one error code")
            raise DeviceError(
                f"cleaner error 0x{data[0]:02X}: "
                f"{ERROR_NAMES.get(data[0], 'unknown device error')}"
            )
        if response_command != (command | 0x80):
            self._invalid(f"unexpected cleaner response CMD 0x{response_command:02X}")
        if len(data) != expected_length:
            self._invalid("invalid cleaner response DATA length")
        return data

    def read_state(self):
        state = self._request(0x10, 1)[0]
        if state not in STATE_NAMES:
            self._invalid(f"unknown cleaner state: {state}")
        return STATE_NAMES[state]

    def read_sensor(self):
        temperature, pressure = struct.unpack(">HH", self._request(0x11, 4))
        return temperature / 10.0, pressure / 10.0

    def read_alarm(self):
        code = int.from_bytes(self._request(0x12, 2), "big")
        if code == 0:
            return None, None
        alarm_code = f"{code:04X}"
        return alarm_code, ALARM_NAMES.get(code, f"Unknown alarm {alarm_code}")

    def read_status(self):
        state = self.read_state()
        temperature, pressure = self.read_sensor()
        alarm_code, alarm_text = self.read_alarm()
        return {
            "equipment": self.equipment, "state": state,
            "temp": temperature, "pressure": pressure,
            "alarm_code": alarm_code, "alarm_text": alarm_text, "detail": "",
        }


def main():
    driver = CleanerDriver()
    try:
        driver.connect()
        for index in range(5):
            print(json.dumps(driver.read_status(), ensure_ascii=False), flush=True)
            if index < 4:
                time.sleep(1)
        return 0
    except DriverError as exc:
        print(f"CLEANER-01: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        driver.close()


if __name__ == "__main__":
    sys.exit(main())
