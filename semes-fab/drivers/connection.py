"""TCP lifecycle and bounded request/response operations.

Retries apply only to opening a connection: one initial attempt followed by
three retries after 1, 2 and 4 seconds. A sent request is NEVER replayed. After
EOF, a timeout or malformed framing, the next request opens a fresh socket.
"""

import math
import socket
import time

from .base import ConnectionLost, ProtocolError


class ConnectionManager:
    def __init__(
        self, host, port, timeout=1.0, sock=None, *, connect_fn=None,
        sleep_fn=None, clock_fn=None, retry_delays=(1.0, 2.0, 4.0),
        stop_event=None,
    ):
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise ProtocolError("timeout must be a positive number of seconds")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ProtocolError("timeout must be a positive number of seconds")
        if any(isinstance(delay, bool) or not isinstance(delay, (int, float))
               or not math.isfinite(delay) or delay < 0 for delay in retry_delays):
            raise ProtocolError("retry delays must be non-negative seconds")
        self.host, self.port = host, port
        self.timeout = float(timeout)
        self.sock = sock
        # Supplying a socket is also an isolation boundary for fake tests.
        # Reconnect only when the caller explicitly supplied a connector.
        self._injected_without_connector = sock is not None and connect_fn is None
        self.retry_delays = tuple(retry_delays)
        self.stop_event = stop_event
        self.connect_count = 0
        self._connect_fn = connect_fn or socket.create_connection
        self._sleep_fn = sleep_fn
        self._clock = clock_fn or time.monotonic
        self._line_buffer = bytearray()

    def _check_stop(self):
        if self.stop_event is not None and self.stop_event.is_set():
            raise ConnectionLost("connection shutdown requested")

    @staticmethod
    def _set_timeout(sock, timeout):
        # The exercise's minimal FakeSocket deliberately has no settimeout().
        setter = getattr(sock, "settimeout", None)
        if callable(setter):
            setter(timeout)

    @staticmethod
    def _close_socket(sock):
        if sock is None:
            return
        shutdown = getattr(sock, "shutdown", None)
        if callable(shutdown):
            try:
                shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        try:
            sock.close()
        except OSError:
            pass

    def _pause(self, delay, deadline=None):
        self._check_stop()
        if deadline is not None:
            delay = min(delay, self.remaining(deadline))
        if self._sleep_fn is not None:
            self._sleep_fn(delay)
        elif self.stop_event is not None:
            self.stop_event.wait(delay)
        else:
            time.sleep(delay)
        self._check_stop()
        if deadline is not None:
            self.remaining(deadline)

    def connect(self, *, deadline=None):
        """Connect with backoff, optionally sharing an absolute time budget."""
        self._check_stop()
        if deadline is not None:
            self.remaining(deadline)
        if self.sock is not None:
            return self.sock
        if self._injected_without_connector:
            raise ConnectionLost(
                "injected socket is closed; provide connect_fn for explicit reconnection"
            )
        last_error = None
        for attempt in range(len(self.retry_delays) + 1):
            self._check_stop()
            if attempt:
                self._pause(self.retry_delays[attempt - 1], deadline)
            connect_timeout = self.timeout
            if deadline is not None:
                connect_timeout = min(connect_timeout, self.remaining(deadline))
            candidate = None
            self.connect_count += 1
            try:
                candidate = self._connect_fn(
                    (self.host, self.port), timeout=connect_timeout
                )
                self._check_stop()
                remaining = self.timeout
                if deadline is not None:
                    remaining = min(remaining, self.remaining(deadline))
                self._set_timeout(candidate, remaining)
            except ConnectionLost:
                self._close_socket(candidate)
                raise
            except OSError as exc:
                self._close_socket(candidate)
                last_error = exc
                if deadline is not None:
                    self.remaining(deadline)
                continue
            self.sock = candidate
            self._line_buffer.clear()
            return candidate
        raise ConnectionLost(
            f"{self.host}:{self.port} connection failed after "
            f"{len(self.retry_delays) + 1} attempts: {last_error}"
        ) from last_error

    def close(self):
        """Discard the socket and any old response bytes; safe to repeat."""
        sock, self.sock = self.sock, None
        self._line_buffer.clear()
        self._close_socket(sock)

    def remaining(self, deadline):
        self._check_stop()
        remaining = deadline - self._clock()
        if remaining <= 0:
            raise ConnectionLost("response deadline exceeded")
        return remaining

    def receive(self, deadline, size=4096):
        """Receive within the same deadline, even if bytes arrive slowly."""
        active = self.sock
        if active is None:
            raise ConnectionLost("connection is closed")
        self._set_timeout(active, self.remaining(deadline))
        data = active.recv(size)
        self.remaining(deadline)
        if not data:
            raise ConnectionLost("peer closed the connection before a full response")
        return data

    def exchange(self, payload, receive_response, *, deadline=None):
        """Send once, sharing an optional deadline with connect and backoff."""
        try:
            active = self.connect(deadline=deadline)
            response_deadline = self._clock() + self.timeout
            if deadline is not None:
                response_deadline = min(response_deadline, deadline)
            self._set_timeout(active, self.remaining(response_deadline))
            active.sendall(payload)
            self.remaining(response_deadline)
            result = receive_response(self, response_deadline)
            self.remaining(response_deadline)
            return result
        except (ConnectionLost, ProtocolError):
            self.close()
            raise
        except OSError as exc:
            self.close()
            raise ConnectionLost(f"TCP communication failed: {exc}") from exc

    def request_line(self, payload, delimiter=b"\n", max_bytes=65536, *, deadline=None):
        """Read one terminated line and retain the following buffered bytes."""
        if not delimiter:
            raise ProtocolError("line delimiter cannot be empty")

        def read_line(manager, deadline):
            while True:
                position = self._line_buffer.find(delimiter)
                if position >= 0:
                    if position > max_bytes:
                        raise ProtocolError("response line is too long")
                    line = bytes(self._line_buffer[:position])
                    if delimiter == b"\r\n" and (b"\r" in line or b"\n" in line):
                        raise ProtocolError("response line must use CRLF termination")
                    del self._line_buffer[:position + len(delimiter)]
                    return line
                pending_cr = False
                if delimiter == b"\r\n":
                    if b"\n" in self._line_buffer or b"\r" in self._line_buffer[:-1]:
                        raise ProtocolError("response line must use CRLF termination")
                    # Only CR, the valid first delimiter byte, can extend a
                    # maximum-length unfinished line. Ordinary data cannot.
                    pending_cr = self._line_buffer.endswith(b"\r")
                if len(self._line_buffer) > max_bytes + int(pending_cr):
                    raise ProtocolError("response line is too long")
                self._line_buffer.extend(manager.receive(deadline))

        return self.exchange(payload, read_line, deadline=deadline)
