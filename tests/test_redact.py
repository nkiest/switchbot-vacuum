"""Planted-secret tests for the redactor and the diagnostics download (all values are made up)."""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from custom_components.switchbot_vacuum import coordinator as coord_mod
from custom_components.switchbot_vacuum import diagnostics as diag_mod
from custom_components.switchbot_vacuum.const import DEVICE_TYPE_K10, DEVICE_TYPE_K10PRO, DOMAIN
from custom_components.switchbot_vacuum.diagnostics import async_get_config_entry_diagnostics
from custom_components.switchbot_vacuum.job_record import summarize_job
from custom_components.switchbot_vacuum.redact import Redactor

R = Redactor(["ROOM_001", "Hobby Den", "Robin's Room", "kitchen", "S10 Test", None, "ab"])


@pytest.mark.parametrize("text", [
    "Stuck in Robins Kitchen", "Living Room Robin", "Kitchen", "AKIAIOSFODNNEXAMPLE", "AKIAIOSFODNN7EXAMPLE",
    "eyJhbGciOiJI.eyJzdWIi.SflKxwRJSM", "SBTESTSERIAL", "user 192.168.7.9", "a1b2c3001122", "A1-B2-C3-00-11-22",
    "https://host/x", "brush@error", "Home_Wifi", "brush\nerror", "error café", "brush error hunter", "Hobby Den",
])
@pytest.mark.parametrize("key", ["message", "reason", "errorMsg", "note", "data"])
def test_text_with_any_unknown_word_is_hidden(key, text):
    assert R.redact({key: text}) == {key: "<str>"}


@pytest.mark.parametrize("text", [
    "Anti-Tangle Brush may be tangled with debris", "Device error detected", "Cleaning complete", "clean_all",
    "backToCharge".replace("backTo", "go"), "manualStop",
])
def test_fault_words_are_shown(text):
    assert R.redact({"msg": text}) == {"msg": text}
    assert R.redact({"detail": text}) == {"detail": "<str>"}  # text only under wanted, code or side keys


@pytest.mark.parametrize("text", ["Unable to access the area where the Auto-empty Station is located.", "Main Room", "Wash Room",
                                  "Main Entrance", "Home Base", "Main House"])
def test_place_words_are_hidden(text):
    # A room may be named with these; Fable's probes, 2026-12-13.
    assert R.redact({"msg": text, "mode": text, "desc": text}) == {"msg": "<str>", "mode": "<str>", "desc": "<str>"}


@pytest.mark.parametrize("key", [
    "accessToken", "sessiontoken", "secret", "password", "awsCredentials", "policy", "authCode", "signature", "cookie",
    "apikey", "serialCode", "uuidCode", "guidCode", "ssidCode", "emailCode", "phoneCode", "addressCode", "verifyCode",
    "mac", "deviceMac", "robotmac", "sn", "ip", "pin", "x", "endX", "start_y", "startx", "lat", "left", "errorPoint", "points",
    "pose", "stopPos", "account", "userId", "owner", "url", "filePath", "resource", "bucket", "region", "host", "room",
    "mapData", "device", "product", "zone", "wifi", "nick", "label", "title", "taskID", "taskid", "ids", "name", "names", "keys",
    "tokenCode", "sessionCode", "accessCode", "apikeyCode", "userCount", "memberCount", "uriCount", "pathCount", "fileCount",
    "doorkey", "errorLeft", "errorTop", "stopAngle", "errorXY", "errorLoc", "errorCell", "errorRect", "errorBox", "errorPt", "latitude", "px", "sx",
    "sharecode", "zipcode", "OTPcode", "smscode", "shareCode", "inviteCode", "pairCode", "bindCode", "otpCode", "smsCode", "activationCode", "zipCode", "postalCode",
    "rotation", "orientation", "stopPlace", "errorLocation", "leftX", "sign", "signedUrl", "topPosError", "signedCode", "macNow",
    *[f"{w}Count" for w in "lng lon z cx cy w h right bottom theta heading yaw position coord coords coordinate "
      "coordinates origin starty endx endy posx posy xyz pts py pz sy ex ey bbox bounds vertex longitude".split()],
])
@pytest.mark.parametrize("value", [5, 2003, "brush", [1, 2], {"code": 1}, True])
def test_private_keys_hide_every_kind_of_value(key, value):
    # Hidden, or dropped with its name when a word of the key is not a known field word.
    assert R.redact({key: value}) in ({key: "<hidden>"}, {"<dropped keys>": 1})


@pytest.mark.parametrize("key", ["errorId", "faultID", "deviceError", "mapError", "roomStatus", "faultName", "leftWheelError", "topLidarFault", "userCancel"])
def test_limited_keys_show_only_small_numbers(key):
    assert R.redact({key: 14}) == {key: 14} and R.redact({key: True}) == {key: True}
    assert R.redact({key: 123456}) == {key: "<int>"}
    # Robot-side keys show fault words; private keys (roomStatus) never show text: a stale room name may be all vocabulary.
    side = key in ("leftWheelError", "topLidarFault")
    assert R.redact({key: "brush stuck"}) == {key: "brush stuck" if side else "<str>"} and R.redact({key: "Robin"}) == {key: "<str>"}
    assert R.redact({key: "main room"}) == {key: "<str>"}
    nested = {key: {"status": "dock stuck", "items": [{"mode": "dock"}]}}
    assert R.redact(nested) == ({key: {"status": "dock stuck", "items": {"<list>": 1, "<items>": [{"mode": "dock"}]}}} if side
                                else {key: {"status": "<str>", "items": {"<list>": 1, "<items>": [{"mode": "<str>"}]}}})
    assert R.redact({key: "2003"}) == {key: "<str>"} and R.redact({key: [14, 15]}) == {key: "<list 2>"}
    assert R.redact({key: {"code": 1, "name": "brush", "x": 1}}) == {key: {"code": 1, "name": "<hidden>", "x": "<hidden>"}}
    assert R.redact({key: [{"code": 1}]}) == {key: {"<list>": 1, "<items>": [{"code": 1}]}}


@pytest.mark.parametrize("key", ["statusMsg", "successMsg", "activeError", "inactiveReason", "repairError", "robotPause"])
def test_secret_words_match_whole_words_only(key):
    assert R.redact({key: 14}) == {key: 14}


@pytest.mark.parametrize("key", [
    "ROOM_001", "room001Code", "hobbyDen", "kitchen", "kitchenCount", "robinsroom", "0011223344", "a1b2c3001122", "job123456", "abcdefa1", "q1w2e3",
    "a b", "a-b", "", "_x", "x" * 50,
])
def test_dropped_keys_are_not_named(key):
    assert R.redact({key: 1}) == {"<dropped keys>": 1}


@pytest.mark.parametrize("key", ["ErrorCode", "errCode2", "fault1", "reason_2", "e1", "1019", "endReason", "stopCode", "errorcode"])
def test_code_like_keys_are_shown(key):
    assert R.redact({key: 2003}) == {key: 2003}


def test_lists():
    for key in ("errCodes", "codes", "faults", "errors", "errorCode"):
        assert R.redact({key: [2003, 14]}) == {key: [2003, 14]}
        for mixed in ([2003, "brush"], [2003, 12345], [2003, None], [161, 178, 195, 0, 17, 34], [2003.0]):
            assert R.redact({key: mixed}) == {key: f"<list {len(mixed)}>"}
    for key in ("state", "stopReason", "status", "reasons"):  # a MAC as bytes, an x/y pair
        assert R.redact({key: [161, 178, 195, 1, 17, 34]}) == {key: "<list 6>"}
    for key in ("stopArea", "endArea", "stops", "result"):  # can be coordinates
        assert R.redact({key: [120, 340]}) in ({key: "<list 2>"}, {key: "<hidden>"})
    assert R.redact({"codes": [1] * 9}) == {"codes": "<list 9>"} and R.redact({"codes": []}) == {"codes": "<list 0>"}
    assert R.redact({"codes": [[1, 2]]}) == {"codes": "<list 1>"}
    assert R.redact({"track": [1, 2]}) == {"track": "<list 2>"} and R.redact([1, 2]) == "<list 2>"
    out = R.redact({"items": [{"code": 1}, "x", {"name": "n"}, {"a": 1}, {"b": 2}]})
    assert out == {"items": {"<list>": 5, "<items>": [{"code": 1}, {"name": "<hidden>"}, {"a": 1}]}}


def test_numbers_and_odd_values():
    assert R.redact({"error": 14.0, "a": 14.0, "b": 1.5, "code": 1.5, "c": float("nan"), "err": float("inf"), "result": 3.0}) == {
        "error": 14, "a": "<float>", "b": "<float>", "code": "<float>", "c": "<float>", "err": "<float>", "result": 3}
    assert R.redact({"a": -99_999, "b": 100_000, "c": b"x", "d": None}) == {"a": -99_999, "b": "<int>", "c": "<bytes>", "d": None}
    assert R.redact({"stopCode": "2003", "endCode": "20031299", "note": "2003", "result": "200312", "mode": "2003"}) == {
        "stopCode": "2003", "endCode": "<str>", "note": "<str>", "result": "<str>", "mode": "2003"}
    assert R.redact({"errorCode": 9_999, "code": 10_000, "result": 100_000, "endCode": "1002003", "stopCode": "54321"}) == {
        "errorCode": 9_999, "code": "<int>", "result": "<int>", "endCode": "<str>", "stopCode": "<str>"}
    assert Redactor(["Water"]).redact({"msg": "water low"}) == {"msg": "<str>"}
    assert R.redact({1: "x"}) == {"<dropped keys>": 1}
    assert R.redact({"a": {"b": {"c": {"d": {"code": 1}}}}}) == {"a": {"b": {"c": {"d": "<dict 1>"}}}}
    wide = R.redact({f"count{i}": 1 for i in range(70)})
    assert wide["<dropped keys>"] == 10 and len(wide) == 61


def test_start_time():
    assert R.record({"timestamp": 1795811950123}) == {"timestamp": "<hidden>", "<started>": "2026-11-27"}
    for stamp in (None, True, float("nan"), float("inf"), 10**30, "1", 5):
        assert "<started>" not in R.record({"timestamp": stamp})


@pytest.mark.parametrize("text", ["ERR_MAIN_BRUSH", "dustbin full", "Dust bin missing", "wheel_jammed", "obstacle", "lidar blocked"])
def test_more_fault_words(text):
    shown = "<str>" if text == "ERR_MAIN_BRUSH" else text  # "main" is a place word now
    assert R.redact({"reason": text, "detail": text}) == {"reason": shown, "detail": "<str>"}


def _setup(reply=None, status=200, error=None, json_error=None, device_type="WoSweeperOrigin"):
    coord = object.__new__(coord_mod.SwitchBotS10Coordinator)
    coord.wonderlab_endpoint = "https://host"
    coord.device_mac = "A1B2C3001122"
    coord.device_name = coord.user_id = None  # as in production: set_device() is never called
    coord._rooms = {"ROOM_001": "Hobby Den"}
    coord.data = {"online": True, "battery": 80, "work_status": 1, "error_code": 6,
                  "firmware": "1.0.42", "clean_mode": {"fanLevel": 2, "roomName": "Hobby Den"},
                  "clean_summary": {"clean_area": 12}, "rooms": coord._rooms}
    coord.map_data = {"attributes": {"route_available": True, "route_status": "available",
                                     "robot_position_available": False, "robot_position": {"x": 1}}}
    # Planted: a source that looks like an ID, an action that looks like a name.
    coord.failed_job = None
    coord.last_job = summarize_job({"timestamp": 1_796_000_000_000, "result": "fail", "source": "a8b9c0d1e2f3",
                                    "action": "robin_smith", "errorCode": [3019], "duration": 60_000})
    coord._ensure_token = AsyncMock()
    coord._headers = MagicMock(return_value={"authorization": "SECRETAUTH"})
    response = MagicMock(status=status, json=AsyncMock(return_value=reply, side_effect=json_error))
    ctx = MagicMock(__aenter__=AsyncMock(return_value=response), __aexit__=AsyncMock(return_value=False))
    session = MagicMock()
    session.post = MagicMock(return_value=ctx, side_effect=error)
    entry = MagicMock(entry_id="e1", title="Robot Vacuum", data={"username": "robinuser@example.com", "password": "SECRET",
                                                                 "device_mac": "A1B2C3001122",
                                           "product_key": "SECRET", "device_type": device_type})
    hass = MagicMock()
    hass.data = {DOMAIN: {"e1": coord}}
    coord.hass = hass
    return hass, entry, coord, session


async def _diag(hass, entry, coord, session):
    registry = MagicMock()
    registry.async_get_device = MagicMock(return_value=MagicMock(name_by_user="Floor Robot"))
    registry.async_get_device.return_value.name = "S10 Test"
    with patch.object(coord_mod, "async_get_clientsession", return_value=session), \
            patch.object(diag_mod.dr, "async_get", return_value=registry):
        return await async_get_config_entry_diagnostics(hass, entry)


def _list(records):
    return {"resultCode": 200, "data": {"recordList": records, "token": "SECRET"}}


def _clean(out):
    text = json.dumps(out)
    for planted in ("SECRET", "Hobby", "A1B2C3001122", "robinuser", "S10 Test", "ROOM_001", "Robot Vacuum", "Floor Robot", "example"):
        assert planted not in text, planted


@pytest.mark.asyncio
async def test_diagnostics_reply_and_request():
    hass, entry, coord, session = _setup(_list([
        {"code": 3, "taskID": "SECRET", "hobbyDen": 1, "msg": "Hobby Den", "robinuser": 1, "S_Test_a": 2}, "SECRET"]))
    out = await _diag(hass, entry, coord, session)
    _clean(out)
    assert out["entry"] == {"device_type": "WoSweeperOrigin", "fields": ["device_mac", "device_type", "password", "product_key", "username"]}
    assert out["status"]["firmware"] == "1.0.42" and out["status"]["room_count"] == 1
    assert out["status"]["clean_mode"] == {"fanLevel": 2, "roomName": "<hidden>"}
    assert out["map"] == {"loaded": True, "route_available": True, "route_status": "available", "robot_position_available": False}
    assert out["last_job"] == {
        "result": "fail", "failed": True, "action": "other", "source": "other", "started": "2026-11-30",
        "duration_s": 60, "clean_time_s": None, "area_m2": None, "error_codes": [3019], "errors": ["station_area_unreachable"],
        "messages": ["Unable to access the area where the Auto-empty Station is located"], "error_history": []}
    assert "a8b9c0" not in json.dumps(out) and "robin" not in json.dumps(out) and "00:53" not in json.dumps(out)
    assert out["reports"] == {"status": "ok", "page": 0, "count": 1, "records": [
        {"code": 3, "taskID": "<hidden>", "msg": "<str>", "<dropped keys>": 3}]}
    (url,), kwargs = session.post.call_args
    assert url.endswith("/sweeper/v1/taskRecord/list") and session.post.call_count == 1
    assert kwargs["json"] == {"deviceID": "A1B2C3001122", "page": 0} and kwargs["allow_redirects"] is False


@pytest.mark.asyncio
async def test_size_limits():
    out = (await _diag(*_setup(_list([{"code": 1}] * 30))))["reports"]
    assert out["count"] == 30 and len(out["records"]) == 20 and "truncated" not in out
    inner = {f"timestamp_duration_estimate_history_{i}": 1 for i in range(60)}
    out = (await _diag(*_setup(_list([{f"count{i}": inner for i in range(20)}] * 5))))["reports"]
    assert out["truncated"] is True and len(json.dumps(out)) <= 60_000


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", [None, [], "SECRET", {"resultCode": "SECRET"}, {"resultCode": 200, "data": {"recordList": "SECRET"}},
                                   {"resultCode": 200, "data": [1]}])
async def test_unexpected_replies(reply):
    out = await _diag(*_setup(reply))
    _clean(out)
    assert out["reports"] == {"status": "request_failed", "error": "UpdateFailed"}


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [
    ValueError("https://SECRET"), TimeoutError("SECRET"), aiohttp.ClientError("SECRET"),
    aiohttp.ContentTypeError(MagicMock(real_url="https://SECRET"), (), message="SECRET"),
])
async def test_errors_hide_text(error):
    for args in (_setup(error=error), _setup(json_error=error)):
        out = await _diag(*args)
        _clean(out)
        assert out["reports"]["status"] == "request_failed"


@pytest.mark.asyncio
async def test_http_status_cancel_k10_and_not_loaded():
    out = await _diag(*_setup(status=403))
    assert out["reports"] == {"status": "request_failed", "error": "UpdateFailed"}
    with pytest.raises(asyncio.CancelledError):
        await _diag(*_setup(error=asyncio.CancelledError()))
    for kind in (DEVICE_TYPE_K10, DEVICE_TYPE_K10PRO):
        hass, entry, coord, session = _setup(device_type=kind)
        out = await _diag(hass, entry, coord, session)
        assert "reports" not in out and "last_job" not in out
        session.post.assert_not_called()
    hass, entry, coord, session = _setup()
    hass.data = {DOMAIN: {}}
    out = await _diag(hass, entry, coord, session)
    assert out["status"] == "not_loaded"
    _clean(out)


@pytest.mark.asyncio
async def test_no_rooms_and_redaction_errors():
    hass, entry, coord, session = _setup(_list([]))
    coord._rooms = {}
    out = await _diag(hass, entry, coord, session)
    assert out["reports"] == {"status": "rooms_not_loaded"}
    session.post.assert_not_called()
    args = _setup(_list([]))
    with patch.object(Redactor, "reply", side_effect=ValueError("SECRET")):
        out = await _diag(*args)
    assert out["reports"] == {"status": "redaction_failed", "error": "ValueError"}


@pytest.mark.asyncio
async def test_every_known_name_is_masked():
    # Each value is made of fault words, so only the account's names can hide it.
    hass, entry, _coord, session = _setup(_list([{"msg": "robot vacuum", "result": "brush", "status": "dock robot",
                                                 "type": "stuck", "other": 1}]))
    entry.title, entry.data["username"] = "Robot Vacuum", "brush@example.com"
    registry = MagicMock()
    registry.async_get_device = MagicMock(return_value=MagicMock(name_by_user="Dock Robot"))
    registry.async_get_device.return_value.name = "S10"
    with patch.object(coord_mod, "async_get_clientsession", return_value=session), \
            patch.object(diag_mod.dr, "async_get", return_value=registry):
        out = await async_get_config_entry_diagnostics(hass, entry)
    assert out["reports"]["records"] == [{"msg": "<str>", "result": "<str>", "status": "<str>", "type": "stuck", "other": 1}]
    registry.async_get_device.assert_called_once_with(identifiers={(DOMAIN, "A1B2C3001122")})


@pytest.mark.asyncio
async def test_job_values_made_of_fault_words_are_kept():
    hass, entry, coord, session = _setup(_list([]))
    coord.last_job = coord.failed_job = summarize_job({"timestamp": 1_796_000_000_000, "result": "manual_stopped",
                                                       "action": "go_recharge", "source": "robot_vacuum"})
    out = await _diag(hass, entry, coord, session)
    assert out["last_job"]["result"] == "manual_stopped" and out["last_job"]["action"] == "go_recharge"
    assert out["last_job"]["source"] == "other"  # the entry title "Robot Vacuum"
    assert out["failed_job"] == out["last_job"]


@pytest.mark.parametrize("key", ["password", "token", "secret", "email", "phone", "address", "serial", "uuid", "session", "cookie",
                                 "signature", "apikey", "ssid", "pass", "pwd", "mac", "deviceMac", "userId", "taskID", "accessToken",
                                 "sessionToken", "x", "position", "points", "roomName", "deviceName"])
def test_secret_keys_made_of_field_words_show_as_hidden(key):
    assert R.redact({key: 5}) == {key: "<hidden>"}


def test_fable_probes():
    probes = {"errorCode": 54321.0, "regionCode": 54321, "zoneCode": 54321, "userCode": 48291, "deviceCode": 12345,
              "message": "48291", "type": "54321"}
    out = R.redact(probes)
    assert all(v in ("<float>", "<int>", "<str>", "<hidden>") for v in out.values()), out
    assert R.redact({"plans": {"MainEntrance": {"count": 2}}}) == {"plans": {"<dropped keys>": 1}}
    for key in ("homeBase", "houseNumber", "WashRoom", "R_o_b_i_n", "a_b"):
        assert R.redact({key: 1}) == {"<dropped keys>": 1}, key
    assert R.redact({"a_count": 1, "x2": 1}) == {"a_count": 1, "x2": "<hidden>"}
    assert R.redact({"duration": 5_400_000, "cleanTime": 3_000_000, "timeMs": 25_549, "durationCode": 5_400_000}) == {
        "duration": 5_400_000, "cleanTime": 3_000_000, "timeMs": 25_549, "durationCode": "<int>"}
    assert R.redact({"duration": 10**9, "timeMs": -1}) == {"duration": "<int>", "timeMs": "<int>"}


@pytest.mark.asyncio
async def test_odd_status_values_are_described():
    hass, entry, coord, session = _setup(_list([]))
    coord.data = coord.data | {"firmware": "SECRET build", "battery": 10**9, "work_status": "kitchen"}
    coord.map_data = None
    out = await _diag(hass, entry, coord, session)
    _clean(out)
    assert out["status"]["firmware"] == "<str>" and out["status"]["battery"] == "<int>"
    assert out["status"]["work_status"] == "<str>"
    assert out["map"]["loaded"] is False


@pytest.mark.parametrize("reply", [None, [], "SECRET", {"resultCode": "SECRET"}, {"data": {"recordList": "SECRET"}}, {"data": [1]}])
def test_reply_without_a_list_shows_only_its_shape(reply):
    out = R.reply(reply, 0)
    assert out["status"] == "no_list" and "shape" in out and "SECRET" not in json.dumps(out)


def test_reply_too_big():
    inner = {f"timestamp_duration_estimate_history_{i}": 1 for i in range(60)}
    big = {f"count{i}": inner for i in range(60)}
    assert R.reply({"data": big}, 0) == {"status": "too_big"}


@pytest.mark.parametrize("key", ["pairingCode", "bindingCode", "activateCode", "shareLink", "otpValue", "smsNumber", "inviteLink", "zipArea"])
def test_one_time_and_postal_words_alone_hide_the_value(key):
    assert R.redact({key: 1234}) in ({key: "<hidden>"}, {"<dropped keys>": 1})


def test_real_report_keeps_its_field_names():
    # The fields of a real S10 report (2026-12), with made-up values.
    report = {"action": "clean_rooms", "actionParam": {"custom_clean": False, "force_order": True, "no_water_station_mode": False,
              "rooms": ["ROOM_001"]}, "cleanTime": 19_825, "data": {"resource": "SECRET/x.zip", "md5": ""}, "deviceID": "SECRET",
              "duration": 54_691, "errorCode": [3002], "errorHistory": [{"errorCode": 2003, "position": [1, 2], "timeMs": 25_549}],
              "estimateArea": 30, "result": "fail", "source": "app", "status": 1, "taskArea": 0, "taskID": "SECRET",
              "timestamp": 1_796_000_000_000, "userID": "SECRET"}
    out = R.record(report)
    assert "<dropped keys>" not in json.dumps(out) and "SECRET" not in json.dumps(out) and "ROOM" not in json.dumps(out)
    assert out["errorCode"] == [3002] and out["result"] == "fail" and out["errorHistory"]["<items>"][0]["errorCode"] == 2003
    assert out["actionParam"]["rooms"] == "<hidden>" and out["errorHistory"]["<items>"][0]["position"] == "<hidden>"


@pytest.mark.parametrize("key", ["pwd", "pass", "loginCode", "captchaCode", "postcode", "securityCode", "couponCode", "redeemCode",
                                 "alice", "Bob", "kitchenTable", "familyRoom"])
def test_secret_and_unknown_keys_show_nothing(key):
    for value in (5, 54321, "482913"):
        assert R.redact({key: value}) in ({key: "<hidden>"}, {"<dropped keys>": 1})


@pytest.mark.asyncio
async def test_room_named_with_fault_words_is_masked():
    # A room name made only of fault words would pass the text rule; the known-name rule must catch it.
    hass, entry, coord, session = _setup(_list([{"msg": "Dust Bin", "result": "dust bin", "dustBin": 1, "count": 1}]))
    coord._rooms = {"ROOM_001": "Dust Bin"}
    out = await _diag(hass, entry, coord, session)
    assert out["reports"]["records"] == [{"msg": "<str>", "result": "<str>", "count": 1, "<dropped keys>": 1}]


@pytest.mark.asyncio
async def test_map_values_are_limited():
    hass, entry, coord, session = _setup(_list([]))
    coord.map_data = {"attributes": {"route_status": "Hobby Den", "route_available": "SECRET", "robot_position_available": 10**9}}
    out = await _diag(hass, entry, coord, session)
    _clean(out)
    assert out["map"] == {"loaded": True, "route_status": "<str>", "route_available": "<str>", "robot_position_available": "<int>"}


@pytest.mark.asyncio
async def test_raw_status_dicts_wait_for_room_names():
    hass, entry, coord, session = _setup(_list([]))
    coord._rooms = {}
    out = await _diag(hass, entry, coord, session)
    assert out["status"]["clean_mode"] == out["status"]["clean_summary"] == "<rooms_not_loaded>"


def test_a_key_equal_to_a_room_name_is_dropped():
    assert Redactor(["Count Data"]).redact({"countData": 1, "count": 2}) == {"count": 2, "<dropped keys>": 1}


def test_text_like_fields_cap_numbers_at_four_digits():
    for key in ("message", "type", "mode", "leftWheelError", "errorCode"):
        assert R.redact({key: 54321.0}) == {key: "<float>"}, key
        assert R.redact({key: 54321}) == {key: "<int>"}, key
        assert R.redact({key: 9810}) == {key: 9810}, key
    assert R.redact({"count": 54321}) == {"count": 54321}  # a plain count may be larger


def test_times_of_day_are_hidden_and_durations_shown():
    assert R.redact({"startTime": 43_200_000, "endTime": 600, "time": 12, "beginDate": 5, "workHour": 3}) == {
        "startTime": "<hidden>", "endTime": "<hidden>", "time": "<hidden>", "<dropped keys>": 2}
    assert R.redact({"duration": 5_400_000, "cleanTime": 3_000_000, "timeMs": 25_549, "taskDuration": 60_000}) == {
        "duration": 5_400_000, "cleanTime": 3_000_000, "timeMs": 25_549, "taskDuration": 60_000}


@pytest.mark.parametrize(
    ("value", "kept"),
    [
        ("1.1.062.260319", True),
        ("1.1.066.260512", True),
        ("v1.2.3", True),
        ("1.0.42", True),
        ("7", True),
        ("1.12345", False),
        ("123456", False),
        ("1.1.1.123456", True),
        ("1.1.1.1.123456", False),
        ("1.1.94110", False),
        ("1.1.560001", False),
        ("12.15.261215", False),
        ("1.123456", False),
        ("1.1.062.26031", False),
        ("1.1.062.2603190", False),
        ("1.1.062.123456789", False),
        ("12345.1.1", False),
        ("1.1.062.260319 ", False),
    ],
)
def test_firmware_version_rule(value, kept):
    from custom_components.switchbot_vacuum.diagnostics import _version

    assert (_version(value) == value) is kept
    if not kept:
        assert _version(value) == "<str>"
