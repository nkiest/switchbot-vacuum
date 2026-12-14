"""The S10's last cleaning job, read from the app's cleaning reports (taskRecord/list).

Each report says how its job ended (`result`) and which codes it hit (`errorCode`,
`errorHistory`). The robot's live error property does not change when it gets stuck,
so these reports are the only place a failed job shows up.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Final

# Codes seen in reports, named from the text the SwitchBot app shows for the same job.
# The live error property (1019) may use another code space: see ERROR_CODES in const.py.
JOB_ERRORS: Final[dict[int, tuple[str, str]]] = {
    2006: ("brush_tangled", "Anti-Tangle Brush may be tangled with debris"),
    2034: ("dock_failed", "Failed to dock Auto-empty Station"),
    3002: ("area_unreachable", "Cannot reach the designated area"),
    3019: ("station_area_unreachable", "Unable to access the area where the Auto-empty Station is located"),
}

MAX_CODES: Final = 8
_ENUM = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,39}")
_FAIL_WORDS = frozenset({"fail", "failed", "failure", "fault", "faults"})
_NOT_WORDS = frozenset({"no", "not", "non", "without", "cleared", "clear"})
MAX_CODE: Final = 9_999  # report codes seen: 2003-3019
_MIN_MS, _MAX_MS = 1_500_000_000_000, 4_000_000_000_000


def _enum(value: Any) -> str | None:
    """Return a cloud enum value such as `fail`, lower-cased with `_` for `-`; anything else is dropped."""
    if isinstance(value, str) and _ENUM.fullmatch(value):
        return value.lower().replace("-", "_")
    return None


def _number(value: Any, high: float) -> int | float | None:
    if type(value) in (int, float) and 0 <= value <= high:
        return value
    return None


def _code(value: Any) -> int | None:
    return value if type(value) is int and 0 < value <= MAX_CODE else None


def job_stamp(record: Any) -> int | float | None:
    """Return a report's start time in ms, or None for a report without a usable one."""
    return _stamp(record)


def _stamp(record: Any) -> int | float | None:
    if not isinstance(record, dict):
        return None
    stamp = record.get("timestamp")
    return stamp if type(stamp) in (int, float) and _MIN_MS < stamp < _MAX_MS else None


def job_error_name(code: int) -> str:
    """Return the name for a report code, or code_<n> for one not seen yet."""
    return JOB_ERRORS[code][0] if code in JOB_ERRORS else f"code_{code}"


def is_failed(result: str | None) -> bool:
    """True for a job that ended in a fault.

    Seen: success, button_recharge, fail, fault_timeout, check_fail. A manual stop can
    carry an error code, so the codes alone do not mean the job failed. Matched on whole
    words, so `no_fault`, `fault_cleared` or `default` is not a failure; a negation counts
    only right before the fail word (`fail_no_path` is a failure).
    """
    if result is None:
        return False
    words = result.split("_")
    for i, word in enumerate(words):
        before = words[i - 1] if i else ""
        after = words[i + 1] if i + 1 < len(words) else ""
        if word in _FAIL_WORDS and before not in _NOT_WORDS and after not in ("cleared", "clear"):
            return True
    return False


def latest_job(records: Any) -> dict[str, Any] | None:
    """Return the newest report of any kind (cleaning or recharge)."""
    if not isinstance(records, list):
        return None
    dated = [r for r in records if _stamp(r) is not None]
    return max(dated, key=_stamp) if dated else None


def summarize_job(record: Any) -> dict[str, Any] | None:
    """Return the fields of one report that are safe to show in entity state."""
    stamp = _stamp(record)
    if stamp is None:
        return None
    raw_codes = record.get("errorCode")
    codes = [c for c in (raw_codes if isinstance(raw_codes, list) else [])[:MAX_CODES] if _code(c)]
    history = []
    raw_history = record.get("errorHistory")
    for item in (raw_history if isinstance(raw_history, list) else [])[:MAX_CODES]:
        code = _code(item.get("errorCode")) if isinstance(item, dict) else None
        if code:
            after = _number(item.get("timeMs"), 86_400_000)
            history.append({"code": code, "error": job_error_name(code),
                            "after_s": None if after is None else round(after / 1000)})
    duration = _number(record.get("duration"), 86_400_000)
    clean_time = _number(record.get("cleanTime"), 86_400_000)
    result = _enum(record.get("result"))
    return {
        "result": result,
        "failed": is_failed(result),
        "action": _enum(record.get("action")),
        "source": _enum(record.get("source")),
        "started": datetime.fromtimestamp(stamp / 1000, UTC).isoformat(),
        "duration_s": None if duration is None else round(duration / 1000),
        "clean_time_s": None if clean_time is None else round(clean_time / 1000),
        "area_m2": _number(record.get("taskArea"), 100_000),
        "error_codes": codes,
        "errors": [job_error_name(c) for c in codes],
        "messages": [JOB_ERRORS[c][1] for c in codes if c in JOB_ERRORS],
        "error_history": history,
    }
