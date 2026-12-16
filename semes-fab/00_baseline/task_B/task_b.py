"""세정 로그의 기본 요약과 선택적인 연속 알람 통계를 계산한다."""

from collections import Counter
from collections.abc import Iterable
import math


def summarize_cleaner_log(
    lines: Iterable[str], *, include_streak: bool = False
) -> dict[str, object]:
    """기본 반환 키를 보존하고 요청한 경우에만 연속 알람 길이를 더한다."""
    pressures: list[float] = []
    alarms: Counter[str] = Counter()
    bad_lines = 0
    current_streak = 0
    max_streak = 0
    previous_alarm: tuple[str, str] | None = None
    for raw in lines:
        if not raw.strip():
            continue
        try:
            _ts, equipment, kind, value = [part.strip() for part in raw.split(",")]
            if kind.upper() == "PRESS":
                pressure = float(value)
                if not math.isfinite(pressure):
                    raise ValueError("압력은 유한한 숫자여야 합니다.")
                pressures.append(pressure)
                current_streak, previous_alarm = 0, None
            elif kind.upper() == "ALARM":
                alarms[value] += 1
                alarm = (equipment, value)
                current_streak = current_streak + 1 if alarm == previous_alarm else 1
                previous_alarm = alarm
                max_streak = max(max_streak, current_streak)
            else:
                raise ValueError("종류는 PRESS 또는 ALARM이어야 합니다.")
        except ValueError:
            bad_lines += 1
            current_streak, previous_alarm = 0, None
    result: dict[str, object] = {
        "count": len(pressures),
        "avg": round(sum(pressures) / len(pressures), 1) if pressures else None,
        "min": min(pressures) if pressures else None,
        "max": max(pressures) if pressures else None,
        "low_count": sum(value < 90.0 for value in pressures),
        "alarms": dict(alarms),
        "bad_lines": bad_lines,
    }
    if include_streak:
        result["max_alarm_streak"] = max_streak
    return result
