"""Diagnostics download: the robot's status and its cleaning reports, with private data hidden.

People attach this file to public issues, so it holds no login, device name, MAC address,
room name, map or position: entry data is limited to the device type, and the reports go
through the redactor (redact.py), which shows only key names, small numbers and fault words.
"""
from __future__ import annotations

import json
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DEVICE_TYPE_K10, DEVICE_TYPE_K10PRO, DOMAIN
from .coordinator import SwitchBotS10Coordinator
from .redact import _VOCABULARY, Redactor

_STATUS_KEYS = ("online", "battery", "work_status", "error_code")
# Values seen from the cloud; any other value shows as "other" (entity state keeps it as sent).
_RESULTS = frozenset({"success", "fail", "fault_timeout", "check_fail", "button_recharge"})
_ACTIONS = frozenset({"clean_all", "clean_rooms", "clean_area", "clean_zone"})
_SOURCES = frozenset({"app", "button"})
_MAP_KEYS = ("route_available", "route_status", "robot_position_available")


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry. Never raises for a cloud or redaction failure."""
    device_type = entry.data.get("device_type", "")
    out: dict[str, Any] = {
        "entry": {
            "device_type": device_type if isinstance(device_type, str) and len(device_type) <= 40 else None,
            "fields": sorted(k for k in entry.data if isinstance(k, str)),
        },
    }
    coordinator: SwitchBotS10Coordinator | None = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if coordinator is None:
        out["status"] = "not_loaded"
        return out
    data = coordinator.data or {}
    rooms = coordinator.rooms
    redactor = Redactor([*rooms, *rooms.values(), *_account_names(hass, entry, coordinator)])
    out["status"] = {k: _plain(data.get(k)) for k in _STATUS_KEYS}
    out["status"]["room_count"] = len(rooms)
    out["status"]["firmware"] = _version(data.get("firmware"))
    for key in ("clean_mode", "clean_summary"):  # raw cloud dicts: only once room names can be masked
        out["status"][key] = _safe(redactor, data.get(key)) if rooms else "<rooms_not_loaded>"
    attributes = (coordinator.map_data or {}).get("attributes") or {}
    out["map"] = {"loaded": coordinator.map_data is not None} | {
        k: _plain(attributes.get(k), text=True) for k in _MAP_KEYS
    }
    if device_type in (DEVICE_TYPE_K10, DEVICE_TYPE_K10PRO):
        return out
    out["last_job"] = _public_job(coordinator.last_job, redactor)
    out["failed_job"] = _public_job(coordinator.failed_job, redactor)
    out["reports"] = await _reports(coordinator, redactor, bool(rooms))
    return out


def _plain(value: Any, text: bool = False) -> Any:
    """Keep booleans, small numbers and (for this integration's own map states) enum text."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int) and -99_999 <= value <= 99_999:
        return value
    if text and isinstance(value, str) and re.fullmatch(r"[a-z][a-z_]{0,39}", value):
        return value
    return f"<{type(value).__name__}>"


def _account_names(hass: HomeAssistant, entry: ConfigEntry, coordinator: SwitchBotS10Coordinator) -> list[Any]:
    """Every name this account and robot are known by: they must never appear in the file."""
    names: list[Any] = [entry.title, coordinator.device_name, coordinator.device_mac, coordinator.user_id,
                        entry.data.get("device_mac")]
    username = entry.data.get("username")
    if isinstance(username, str):
        names += [username, username.split("@")[0]]
    try:
        device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, coordinator.device_mac)})
    except Exception:  # noqa: BLE001 - without the registry, the names above still apply
        device = None
    if device is not None:
        names += [device.name, device.name_by_user]
    return names


def _public_job(job: dict[str, Any] | None, redactor: Redactor) -> dict[str, Any] | None:
    """A job without free-form text, and its start as a date only.

    result, action and source keep a value seen before, or one made only of fault words
    (the masked "Manually stop" result); anything else reads "other".
    """
    if not job:
        return None
    out = dict(job)
    for key, allowed in (("result", _RESULTS), ("action", _ACTIONS), ("source", _SOURCES)):
        value = out.get(key)
        if value is not None and value not in allowed and not (
                all(w in _VOCABULARY for w in value.split("_")) and not redactor._is_known(value)):
            out[key] = "other"
    started = out.get("started")
    out["started"] = started[:10] if isinstance(started, str) else None
    return out


# Either up to four short parts (1, 1.2.3, v1.0.42), or exactly three short parts
# followed by a 6-digit build (the S10's 1.1.062.260319).
_VERSION_RE = r"[vV]?[0-9]{1,4}(?:(?:\.[0-9]{1,4}){0,3}|(?:\.[0-9]{1,4}){2}\.[0-9]{6})"


def _version(value: Any) -> Any:
    """Keep a firmware version such as 1.2.3 or 1.1.062.260319; describe anything else.

    S10 builds end in a 6-digit build number, so a last part of exactly 6
    digits is kept after exactly three short parts. A bare long number, a
    5-digit last part such as a ZIP code, or 6 digits after only two parts
    (a date or a postal code) is not taken as a version and is hidden.
    """
    if isinstance(value, str) and re.fullmatch(_VERSION_RE, value):
        return value
    return _plain(value) if not isinstance(value, str) else "<str>"


def _safe(redactor: Redactor, value: Any) -> Any:
    try:
        return redactor.redact(value)
    except Exception as exc:  # noqa: BLE001 - only the type, never the message
        return f"<redaction failed: {type(exc).__name__}>"


async def _reports(coordinator: SwitchBotS10Coordinator, redactor: Redactor, rooms_loaded: bool) -> dict[str, Any]:
    """Return the newest page of cleaning reports, redacted."""
    if not rooms_loaded:  # room names could not be masked
        return {"status": "rooms_not_loaded"}
    try:
        records = await coordinator.async_get_clean_records()
    except Exception as exc:  # noqa: BLE001 - messages can hold a URL, so only the type
        return {"status": "request_failed", "error": type(exc).__name__}
    try:
        reply = redactor.reply({"data": {"recordList": records}}, 0)
        json.dumps(reply)
    except Exception as exc:  # noqa: BLE001 - as above
        return {"status": "redaction_failed", "error": type(exc).__name__}
    return reply
