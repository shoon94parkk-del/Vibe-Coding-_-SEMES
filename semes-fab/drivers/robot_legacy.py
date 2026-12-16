"""ROBOT-01 transfer robot client.

Legacy module kept for the line controller. Talks to the robot over TCP/JSON.
See specs/C_robot.md for the protocol.
"""
import json
import socket
import time

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5003
RECV_SIZE = 4096
POLL_INTERVAL = 0.2
MOVE_TIMEOUT = 10

STATIONS = {
    "LP1": "Load Port 1",
    "PM1": "Process Module 1",
    "PM2": "Process Module 2",
    "LL": "Load Lock",
}

ROUTE = ["LP1", "PM1", "PM2", "LL", "LP1"]


class RobotCommandError(Exception):
    pass


class LegacyRobotClient:
    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT, timeout=3000):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sock = None
        self.history = []
        self.last_state = "UNKNOWN"
        self.last_position = None
        self.last_alarm = None
        self.error_count = 0

    # ------------------------------------------------------------ connection
    def connect(self):
        if self.sock is not None:
            return
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect((self.host, self.port))
        self.sock = s
        self._log("connect", f"{self.host}:{self.port}")

    def close(self):
        if self.sock is not None:
            self.sock.close()
            self.sock = None
            self._log("close", "")

    def is_connected(self):
        return self.sock is not None

    # --------------------------------------------------------------- low level
    def _send(self, payload):
        if self.sock is None:
            self.connect()
        line = json.dumps(payload) + "\n"
        self.sock.sendall(line.encode("utf-8"))

    def _recv(self):
        data = self.sock.recv(RECV_SIZE)
        if not data:
            raise ConnectionError("robot closed the connection")
        return json.loads(data.decode("utf-8"))

    def _request(self, payload):
        self._send(payload)
        reply = self._recv()
        if not reply.get("ok", False):
            self.error_count += 1
            raise RobotCommandError(reply.get("error", "UNKNOWN"))
        return reply

    def _log(self, event, info):
        self.history.append((time.strftime("%H:%M:%S"), event, info))
        if len(self.history) > 200:
            self.history = self.history[-200:]

    # ---------------------------------------------------------------- commands
    def get_status(self):
        reply = self._request({"cmd": "status"})
        self.last_state = reply.get("state", "UNKNOWN")
        self.last_position = reply.get("position")
        if reply.get("alarm"):
            self.last_alarm = reply["alarm"]
        status = {
            "state": self.last_state,
            "position": self.last_position,
            "station": STATIONS.get(self.last_position, "?"),
            "wafer": bool(reply.get("wafer")),
            "alarm": self.last_alarm,
        }
        if self.last_alarm:
            status["state"] = "ALARM"
        return status

    def move(self, to):
        if to not in STATIONS:
            raise ValueError(f"unknown station: {to}")
        self._request({"cmd": "move", "to": to})
        self._log("move", to)

    def reset(self):
        self._request({"cmd": "reset"})
        self._log("reset", "")
        return True

    def wait_until_idle(self, timeout=MOVE_TIMEOUT):
        start = time.time()
        while time.time() - start < timeout:
            status = self.get_status()
            if status["state"] == "IDLE":
                return status
            if status["state"] == "ALARM":
                raise RobotCommandError("ALARM while waiting")
            time.sleep(POLL_INTERVAL)
        raise TimeoutError("robot did not become idle")

    def move_and_wait(self, to):
        self.move(to)
        return self.wait_until_idle()

    def transfer(self, src, dst):
        """Pick a wafer at src and place it at dst."""
        status = self.get_status()
        if status["position"] != src:
            self.move_and_wait(src)
        self.move_and_wait(dst)
        self._log("transfer", f"{src}->{dst}")
        return self.get_status()

    def run_route(self, route=None):
        route = route or ROUTE
        visited = []
        for station in route:
            self.move_and_wait(station)
            visited.append(station)
        return visited

    # ------------------------------------------------------------------ report
    def summary(self):
        return {
            "state": self.last_state,
            "position": self.last_position,
            "alarm": self.last_alarm,
            "errors": self.error_count,
            "events": len(self.history),
        }

    def format_status(self, status=None):
        status = status or self.get_status()
        alarm = status.get("alarm")
        alarm_text = f"{alarm['code']} {alarm['text']}" if alarm else "-"
        wafer = "Y" if status.get("wafer") else "N"
        return (f"[ROBOT-01] state={status['state']:<6} pos={status['position']:<4} "
                f"wafer={wafer} alarm={alarm_text}")

    def dump_history(self, last=20):
        for ts, event, info in self.history[-last:]:
            print(ts, event, info)


def main():
    client = LegacyRobotClient()
    client.connect()
    try:
        for _ in range(5):
            print(client.format_status())
            time.sleep(1)
    finally:
        client.close()


if __name__ == "__main__":
    main()
