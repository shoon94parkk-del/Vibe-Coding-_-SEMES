"""공통 장비 상태를 검사한다. 올바르면 빈 리스트를 반환한다."""

import math

EQUIPMENT_IDS = ("CHILLER-01", "CLEANER-01", "ROBOT-01")
STATES = ("IDLE", "RUN", "ALARM", "OFFLINE")
KEYS = {"equipment", "state", "temp", "pressure", "alarm_code", "alarm_text", "detail"}


def validate_status(status) -> list[str]:
    if not isinstance(status, dict):
        return ["상태는 dict여야 합니다."]
    errors = []
    missing = KEYS - status.keys()
    unknown = status.keys() - KEYS
    if missing:
        errors.append("필수 키 누락: " + ", ".join(sorted(missing)))
    if unknown:
        errors.append("알 수 없는 키: " + ", ".join(sorted(map(str, unknown))))
    if status.get("equipment") not in EQUIPMENT_IDS:
        errors.append("equipment가 등록된 장비 ID가 아닙니다.")
    if status.get("state") not in STATES:
        errors.append("state는 IDLE/RUN/ALARM/OFFLINE이어야 합니다.")
    for key in ("temp", "pressure"):
        value = status.get(key)
        if value is None:
            continue
        valid = isinstance(value, (int, float)) and not isinstance(value, bool)
        if valid:
            try:
                valid = math.isfinite(value)
            except OverflowError:
                valid = False
        if not valid:
            errors.append(f"{key}는 유한한 숫자 또는 None이어야 합니다.")
    for key in ("alarm_code", "alarm_text"):
        if status.get(key) is not None and not isinstance(status[key], str):
            errors.append(f"{key}는 문자열 또는 None이어야 합니다.")
    if (status.get("alarm_code") is None) != (status.get("alarm_text") is None):
        errors.append("알람 코드와 설명은 함께 있거나 함께 없어야 합니다.")
    if not isinstance(status.get("detail"), str):
        errors.append("detail은 문자열이어야 합니다.")
    return errors
