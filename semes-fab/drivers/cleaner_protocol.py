"""Binary framing from specs/B_cleaner.md (stdlib only)."""

from .base import ProtocolError


STX = 0x02
ETX = 0x03
MAX_DATA_BYTES = 4


def checksum(data):
    value = 0
    for byte in data:
        value ^= byte
    return value


def encode_frame(cmd, data=b""):
    if isinstance(cmd, bool) or not isinstance(cmd, int) or not 0 <= cmd <= 255:
        raise ProtocolError("CMD must be one byte")
    if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_DATA_BYTES:
        raise ProtocolError("DATA must contain zero to four bytes")
    body = bytes((len(data) + 1, cmd)) + bytes(data)
    return bytes((STX,)) + body + bytes((checksum(body), ETX))


def decode_frame(frame):
    if not isinstance(frame, (bytes, bytearray)) or len(frame) < 5:
        raise ProtocolError("frame is too short")
    if frame[0] != STX:
        raise ProtocolError("invalid STX")
    length = frame[1]
    if not 1 <= length <= MAX_DATA_BYTES + 1 or len(frame) != length + 4:
        raise ProtocolError("invalid frame length")
    if frame[-1] != ETX:
        raise ProtocolError("invalid ETX")
    expected = checksum(frame[1:-2])
    if frame[-2] != expected:
        raise ProtocolError(
            f"checksum mismatch: expected {expected:02X}, received {frame[-2]:02X}"
        )
    return frame[2], bytes(frame[3:-2])


class FrameBuffer:
    """Append with feed(); pop one validated frame, keeping any later frames.

    Bytes before STX are noise. Once a frame starts, invalid LEN/CHK/ETX is a
    protocol error rather than a silent resynchronization. DATA can contain
    STX or ETX, so the frame boundary is determined by LEN.
    """

    def __init__(self):
        self._buffer = bytearray()

    def clear(self):
        self._buffer.clear()

    def feed(self, data):
        if not isinstance(data, (bytes, bytearray)):
            raise ProtocolError("received frame data must be bytes")
        self._buffer.extend(data)
        if len(self._buffer) > 65536:
            self.clear()
            raise ProtocolError("frame receive buffer is too large")

    def pop_frame(self):
        start = self._buffer.find(bytes((STX,)))
        if start < 0:
            self.clear()
            return None
        if start:
            del self._buffer[:start]
        if len(self._buffer) < 2:
            return None
        length = self._buffer[1]
        if not 1 <= length <= MAX_DATA_BYTES + 1:
            self.clear()
            raise ProtocolError("invalid frame length")
        total = length + 4
        if len(self._buffer) < total:
            return None
        frame = bytes(self._buffer[:total])
        try:
            decode_frame(frame)
        except ProtocolError:
            self.clear()
            raise
        del self._buffer[:total]
        return frame

    pop = pop_frame
