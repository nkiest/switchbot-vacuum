"""Cleaning reports for the diagnostics download, with everything private hidden.

Hidden by default; a value is shown only when a rule below allows it. Diagnostics files get
attached to public issues, so a rule that shows more needs a planted-secret test.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

MAX_INT = 99_999  # larger numbers are times, sizes or IDs
MAX_MS = 86_400_000  # a duration in ms (one day): keys ending in duration, cleanTime, timeMs
# Durations seen in reports (ms); other time fields could hold a time of day.
_DURATIONS = frozenset({"cleantime", "timems", "clean_time", "time_ms"})
_CLOCK_WORDS = frozenset({"time", "times", "stamp", "timestamp", "start", "end", "begin", "finish", "date", "day", "hour", "minute", "clock"})
MAX_CODE = 9_999  # a number or digit text under a key that ends in code, error and so on (seen: 2003-3019)
MAX_DEPTH = 4
MAX_ITEMS = 3  # dicts shown from a list
MAX_LIST = 8  # longest list of plain values shown
MAX_KEYS = 60
MAX_RECORDS = 20
MAX_REPLY = 60_000

# Never shown, whatever else the key says (matched anywhere in the key).
_SECRET = (
    "token", "secret", "passw", "cred", "policy", "auth", "signature", "signed", "session", "cookie", "access",
    "apikey", "serial", "uuid", "guid", "ssid", "email", "phone", "address", "verif",
    "sharecode", "invitecode", "paircode", "bindcode", "otpcode", "smscode", "activationcode", "zipcode", "postalcode",
    "postcode", "pwd", "login", "captcha", "coupon", "redeem", "security",
)
# Never shown (matched as whole words): identifiers and coordinates.
_SECRET_WORDS = frozenset(
    "sign mac sn ip pin lat lng lon x y z cx cy w h left right top bottom theta angle heading yaw "
    "pos pose position point points coord coords coordinate coordinates origin "
    "startx starty endx endy posx posy xy xyz loc location place pt pts px py pz sx sy ex ey rect "
    "box bbox bounds cell vertex latitude longitude rotation orientation "
    "invite share pair pairing bind binding otp sms activation activate postal zip pass".split()
)
# Hidden, except that a small number or a boolean is shown when the key also has a wanted word.
_PRIVATE = (
    "account", "user", "owner", "member", "url", "uri", "path", "file", "resource", "bucket",
    "region", "host", "room", "map", "device", "product", "zone", "wifi", "nick", "label", "title",
)
_PRIVATE_ENDINGS = ("id", "ids", "name", "names", "key", "keys")
_WANTED = (
    "error", "err", "fault", "fail", "reason", "result", "code", "status", "state", "stop",
    "finish", "abort", "cancel", "end", "type", "action", "trigger", "mode", "msg", "message", "warn", "alarm",
)
# Text is shown only under a wanted, code or side key, and only if every word is one of these.
# Place words (room, main, station, house...) are left out: a room name could be made of them.
_VOCABULARY = frozenset(
    "a abort aborted abnormal access action after all and anti app at auto bad battery be "
    "blocked brush bumper button by cancel cancelled cannot change charge charging check clean "
    "cleaning cliff cloud collect collecting complete completed control debris detected device "
    "dirty dock docked docking done dry drying dust empty end ended error errors failed "
    "fail failure fault faults filter find finish finished for found from full go has "
    "in inactive is it laser lid located low lost manual manually may mop moved navigation no "
    "none normal not of off offline ok on or out pad pause paused path please position recharge "
    "remote resume return returning roller robot run sensor sewage side sleep standby "
    "start started state stop stopped stuck success suspended sweep sweeping system tangle "
    "tangled tank task the time timed timeout timer to trapped unable unknown user vacuum voice "
    "water wet wheel wheels where with err bin dustbin entangled jammed interrupted "
    "interrupt obstacle lidar motor fan overheat network cable missing lift lifted wire".split()
)
# A key is shown only if every word of it is one of these (or a number); any other key is dropped,
# so a dict keyed by a person's or a place's name shows nothing.
_KEY_WORDS = frozenset(
    "id ids name names key keys data list record records page count total time times ms sec secs duration "
    "estimate history param params custom force order no water station rooms resource md5 area level fan "
    "suction mode clean info detail details value values type version firmware result results task timestamp "
    "md access source stops active repair pause paused success inactive wheel wheels lidar brush robot bin dust battery sensor motor custom force no water station order errorcode errcode faultcode statuscode item items other track note notes text desc description stamp start end begin finish percent num number index idx seq size flag enable enabled disable disabled "
    "is has can need sweep plan plans segment segments speed power current temp temperature passes "
    "token secret password passwd pwd session cookie signature serial uuid guid email phone address md5 "
    "credential credentials policy apikey api ssid verify verification".split()
)
# Parts of a robot as well as coordinates: "leftWheelError" is a fault, "errorLeft" may be a place.
_LIST_ENDINGS = frozenset("code codes error errors err fault faults".split())
_SIDES = frozenset("left right top bottom angle".split())
_CODE_ENDINGS = frozenset("code codes error errors err fault faults reason reasons status state".split())
_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}|\d{1,4}")
_ID_LIKE = re.compile(r"\d{4,}|(?=[0-9A-Fa-f]*\d)[0-9A-Fa-f]{8,}")
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
_TEXT = re.compile(r"[A-Za-z][A-Za-z _.,!?'()-]{0,119}")


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


class Redactor:
    """Holds the names that must never be shown (rooms and device of this account)."""

    def __init__(self, known: Iterable[Any] = ()) -> None:
        names = {_squash(n) for n in known if isinstance(n, str)}
        self._known = {n for n in names if len(n) >= 3}

    def _is_known(self, text: str) -> bool:
        squashed = _squash(text)
        return any(name in squashed for name in self._known)

    def _key_class(self, key: str) -> str:
        """Return drop (not even the key), secret, limited (small numbers only), side, code, wanted or plain."""
        if not _KEY.fullmatch(key) or (not key.isdigit() and (
                _ID_LIKE.search(key) or sum(c.isdigit() for c in key) > 2)):
            return "drop"
        if self._is_known(key):
            return "drop"
        low, words = key.lower(), _words(key)
        if sum(len(w) == 1 and not w.isdigit() for w in words) > 1 or not all(
                w.isdigit() or len(w) == 1 or w in _KEY_WORDS or w in _WANTED or w in _CODE_ENDINGS
                or w in _SECRET_WORDS or w in _PRIVATE or w in _PRIVATE_ENDINGS for w in words):
            return "drop"
        ends_as_code = bool(words) and words[-1] in _CODE_ENDINGS
        banned = _SECRET_WORDS.intersection(words)
        side = bool(banned) and banned <= _SIDES and ends_as_code
        if any(s in low for s in _SECRET) or (banned and not side) or low.endswith("mac"):
            return "secret"
        wanted = any(w in words or w + "s" in words for w in _WANTED) or any(low.startswith(w) for w in ("error", "fault"))
        if any(p in low for p in _PRIVATE) or low.endswith(_PRIVATE_ENDINGS):
            return "limited" if wanted else "secret"
        if side:
            return "side"
        if ends_as_code:
            return "code"
        if words and (words[-1] == "duration" or low in _DURATIONS):
            return "duration"
        if any(w in _CLOCK_WORDS for w in words):  # a time of day or a date: never shown
            return "secret"
        return "wanted" if wanted else "plain"

    def _scalar(self, value: Any, kind: str, no_text: bool = False) -> Any:
        if value is None or isinstance(value, bool):
            return value
        # Only plain counts go past four digits: text-like fields could hold a postcode or a PIN.
        cap = {"duration": MAX_MS, "plain": MAX_INT}.get(kind, MAX_CODE)
        if isinstance(value, int):
            return value if 0 <= value <= cap or (kind != "duration" and -cap <= value < 0) else "<int>"
        if isinstance(value, float):
            if kind in ("code", "wanted", "limited", "side") and value.is_integer() and abs(value) <= MAX_CODE:
                return int(value)
            return "<float>"
        if isinstance(value, str):
            if kind in ("code", "wanted") and re.fullmatch(r"-?[0-9]{1,4}", value):
                return value
            if kind in ("wanted", "code", "side") and not no_text and _TEXT.fullmatch(value) and not self._is_known(value) \
                    and all(w in _VOCABULARY for w in _words(value)):
                return value
            return "<str>"
        return f"<{type(value).__name__}>"

    def redact(self, value: Any, kind: str = "plain", depth: int = 0, no_text: bool = False) -> Any:
        """Return the shape of a value: key names, small numbers, booleans and fault words."""
        if isinstance(value, dict):
            if depth >= MAX_DEPTH:
                return f"<dict {len(value)}>"
            out: dict[str, Any] = {}
            dropped = max(0, len(value) - MAX_KEYS)
            for key, item in list(value.items())[:MAX_KEYS]:
                cls = self._key_class(key) if isinstance(key, str) else "drop"
                if cls == "drop":
                    dropped += 1
                elif cls == "secret":
                    out[key] = "<hidden>"
                else:
                    if cls == "code" and isinstance(item, list) and _words(key)[-1] in _LIST_ENDINGS:
                        cls = "list"
                    out[key] = self.redact(item, cls, depth + 1, no_text or kind == "limited")
            if dropped:
                out["<dropped keys>"] = dropped
            return out
        if isinstance(value, list):
            dicts = [v for v in value if isinstance(v, dict)]
            if dicts and depth < MAX_DEPTH:
                return {"<list>": len(value),
                        "<items>": [self.redact(v, kind, depth + 1, no_text) for v in dicts[:MAX_ITEMS]]}
            # Other lists can be coordinates or names: shown only under a key ending in code, error...
            if value and kind == "list" and len(value) <= MAX_LIST \
                    and all(type(v) is int and 0 < v <= MAX_CODE for v in value):
                return list(value)
            return f"<list {len(value)}>"
        return self._scalar(value, kind, no_text)

    def record(self, record: dict[str, Any]) -> dict[str, Any]:
        """Redact one report and add its start date (not the time: the file may be posted)."""
        result = self.redact(record)
        stamp = record.get("timestamp")
        if type(stamp) in (int, float) and 1_500_000_000_000 < stamp < 4_000_000_000_000:
            result["<started>"] = datetime.fromtimestamp(stamp / 1000, UTC).strftime("%Y-%m-%d")
        return result

    def reply(self, result: Any, page: int) -> dict[str, Any]:
        """Turn the cloud's answer into the service response."""
        data = result.get("data") if isinstance(result, dict) else None
        records = data.get("recordList") if isinstance(data, dict) else None
        if not isinstance(records, list):
            out = {"status": "no_list", "shape": self.redact(result)}
        else:
            shown = [self.record(r) for r in records[:MAX_RECORDS] if isinstance(r, dict)]
            out = {"status": "ok", "page": page, "count": len(records), "records": shown}
            while shown and len(json.dumps(out)) > MAX_REPLY:
                shown.pop()
                out["truncated"] = True
        return out if len(json.dumps(out)) <= MAX_REPLY else {"status": "too_big"}
