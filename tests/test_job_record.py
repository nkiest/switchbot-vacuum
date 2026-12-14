"""Tests for the last-job sensor, the failed-job flag and reading the cleaning reports."""
import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.switchbot_vacuum import coordinator as coord_mod
from custom_components.switchbot_vacuum.binary_sensor import SwitchBotLastJobFailed
from custom_components.switchbot_vacuum.job_record import (
    is_failed,
    job_error_name,
    latest_job,
    summarize_job,
)
from custom_components.switchbot_vacuum.sensor import SwitchBotLastJobSensor

T = 1_796_000_000_000  # ms, 2026-11-30 00:53:20 UTC


def rec(result, codes=(), history=(), action="clean_rooms", ts=T, **extra):
    return {"taskID": "SECRET", "deviceID": "SECRET", "userID": "SECRET", "timestamp": ts, "action": action,
            "actionParam": {"rooms": ["ROOM_001"]}, "source": "app", "result": result, "status": 1,
            "errorCode": list(codes), "errorHistory": list(history), "duration": 54_691, "cleanTime": 19_825,
            "taskArea": 25, "estimateArea": 30, "data": {"resource": "SECRET/path.zip", "md5": ""}} | extra


# The results seen on one S10 (2026-11-23 to 12-12), with the app's verdict for each job.
@pytest.mark.parametrize(("result", "codes", "failed"), [
    ("success", [], False),
    ("button_recharge", [], False),           # a job ended by the robot's recharge button
    ("manual_stopped", [3002], False),        # app: "Manually stop", with a code; the real 14-letter value was hidden, this name is made up
    ("fail", [3019], True),                   # stuck on the way home
    ("fail", [], True),                       # app: "Error"
    ("fault_timeout", [2006], True),          # tangled brush
    ("check_fail", [2003, 2008], True),       # recharge refused: "Device error detected"
])
def test_failed_follows_the_result_not_the_codes(result, codes, failed):
    job = summarize_job(rec(result, codes))
    assert job["failed"] is failed and job["result"] == result and job["error_codes"] == codes


def test_summary_fields_and_names():
    job = summarize_job(rec("fail", [3019, 2003], [{"errorCode": 2003, "position": [1.5, -2], "timeMs": 25_549}]))
    assert job == {
        "result": "fail", "failed": True, "action": "clean_rooms", "source": "app",
        "started": "2026-11-30T00:53:20+00:00", "duration_s": 55, "clean_time_s": 20, "area_m2": 25,
        "error_codes": [3019, 2003], "errors": ["station_area_unreachable", "code_2003"],
        "messages": ["Unable to access the area where the Auto-empty Station is located"],
        "error_history": [{"code": 2003, "error": "code_2003", "after_s": 26}],
    }
    assert "SECRET" not in repr(job) and "ROOM_001" not in repr(job) and "1.5" not in repr(job)
    assert job_error_name(2034) == "dock_failed" and job_error_name(7) == "code_7"


@pytest.mark.parametrize("bad", [None, "x", 5, {}, {"timestamp": None}, {"timestamp": True}, {"timestamp": 10**30},
                                 {"timestamp": float("nan")}, {"timestamp": "1796000000000"}])
def test_undated_records_are_ignored(bad):
    assert summarize_job(bad) is None
    assert latest_job([bad]) is None


def test_odd_values_are_dropped():
    job = summarize_job(rec("Hobby Den", ["3002", 2**40, True, 3002], [{"errorCode": "x"}, "SECRET", {"errorCode": 5, "timeMs": -1}],
                            action="Clean Hobby Den", source=7, duration=-5, cleanTime=float("inf"), taskArea=10**9))
    assert job["result"] is None and job["failed"] is False and job["action"] is None and job["source"] is None
    assert job["error_codes"] == [3002] and job["error_history"] == [{"code": 5, "error": "code_5", "after_s": None}]
    assert job["duration_s"] is None and job["clean_time_s"] is None and job["area_m2"] is None
    assert is_failed(None) is False
    many = summarize_job(rec("fail", list(range(1, 30))))
    assert len(many["error_codes"]) == 8


def test_latest_job_takes_any_action():
    records = [rec("success", ts=T), rec("check_fail", action="recharge_xxxxxxxxx", ts=T + 5), "SECRET", rec("fail", ts=T - 5)]
    assert latest_job(records)["result"] == "check_fail"
    assert latest_job("SECRET") is None and latest_job([]) is None


def _coordinator(records=None, error=None):
    coord = object.__new__(coord_mod.SwitchBotS10Coordinator)
    coord.map_data = None
    coord._map_stopping = False
    coord._route_refresh_lock = asyncio.Lock()
    coord._last_route_attempt = 0
    coord.last_job = None
    coord._reports_failing = False
    coord.failed_job = None
    coord._newest_report = None
    coord.data = {"battery": 50}
    coord.device_mac = "AABBCCDDEEFF"
    coord.async_update_listeners = MagicMock()
    coord.async_get_clean_records = AsyncMock(return_value=records, side_effect=error)
    return coord


@pytest.mark.asyncio
async def test_refresh_keeps_the_last_job_without_a_map():
    coord = _coordinator([rec("fail", [3019]), rec("success", ts=T - 1)])
    await coord.async_refresh_last_route()
    assert coord.last_job["result"] == "fail" and coord.last_job["failed"]
    coord.async_update_listeners.assert_called_once()
    await coord.async_refresh_last_route()  # same report: no second update
    coord.async_update_listeners.assert_called_once()
    coord.async_get_clean_records = AsyncMock(side_effect=OSError("https://SECRET"))
    await coord.async_refresh_last_route()  # a failed read keeps the last value
    assert coord.last_job["result"] == "fail"
    coord.async_get_clean_records = AsyncMock(return_value=[rec("success", ts=T + 9)])
    await coord.async_refresh_last_route()
    assert coord.last_job["failed"] is False and coord.async_update_listeners.call_count == 2


@pytest.mark.asyncio
async def test_failed_read_logs_only_the_type_once_per_outage(caplog):
    caplog.set_level(logging.WARNING)
    coord = _coordinator(error=ValueError("https://SECRET"))
    await coord.async_refresh_last_route()
    await coord.async_refresh_last_route()
    assert coord.last_job is None and "SECRET" not in caplog.text
    assert caplog.text.count("Failed to read cleaning reports (ValueError)") == 1
    coord.async_get_clean_records = AsyncMock(return_value=[])
    await coord.async_refresh_last_route()
    coord.async_get_clean_records = AsyncMock(side_effect=ValueError("x"))
    await coord.async_refresh_last_route()
    assert caplog.text.count("Failed to read cleaning reports (ValueError)") == 2


@pytest.mark.asyncio
async def test_cancel_propagates_and_releases_the_lock():
    coord = _coordinator(error=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await coord.async_refresh_last_route()
    assert not coord._route_refresh_lock.locked()


@pytest.mark.asyncio
async def test_route_still_loads_after_the_last_job_with_a_map():
    coord = _coordinator([rec("fail", [3019], ts=T + 1), rec("success")])
    coord.map_data = {"attributes": {"last_route": {}}}
    coord._map_bucket = "bucket"
    coord.async_get_map_policy = AsyncMock(return_value=({}, "us-west-2"))
    coord.hass = MagicMock()
    coord.hass.async_add_executor_job = AsyncMock(return_value={"status": "different_map"})
    await coord.async_refresh_last_route()
    assert coord.last_job["result"] == "fail"
    (_, _, _, resource, _, _, record), _ = coord.hass.async_add_executor_job.call_args
    assert resource == "SECRET/path.zip" and record["result"] == "fail"  # newest job with a route
    assert coord.map_data["attributes"]["route_status"] == "different_map"


def _real(reply):
    real = _coordinator()
    del real.async_get_clean_records  # the real method, with a fake session
    real.wonderlab_endpoint, real.hass = "https://host", MagicMock()
    real._ensure_token, real._headers = AsyncMock(), MagicMock(return_value={})
    response = MagicMock(status=200, json=AsyncMock(return_value=reply))
    ctx = MagicMock(__aenter__=AsyncMock(return_value=response), __aexit__=AsyncMock(return_value=False))
    return real, patch.object(coord_mod, "async_get_clientsession", return_value=MagicMock(post=MagicMock(return_value=ctx)))


@pytest.mark.asyncio
@pytest.mark.parametrize("reply", [{"resultCode": 200}, {"resultCode": 200, "data": [1]},
                                   {"resultCode": 200, "data": {"recordList": "x"}}, {"resultCode": 500}])
async def test_broken_reply_keeps_the_last_job(reply):
    real, session = _real(reply)
    real.last_job = real.failed_job = summarize_job(rec("fail"))
    with session:
        with pytest.raises(UpdateFailed):
            await real.async_get_clean_records()
        await real.async_refresh_last_route()
    assert real.last_job["result"] == "fail" and real.failed_job is not None


@pytest.mark.asyncio
@pytest.mark.parametrize("data", [{}, {"recordList": None}, {"recordList": []}])
async def test_missing_or_null_list_is_an_empty_history(data):
    real, session = _real({"resultCode": 200, "data": data})
    with session:
        assert await real.async_get_clean_records() == []


@pytest.mark.parametrize(("result", "failed"), [
    ("default", False), ("no_fault", False), ("not_failed", False), ("fault_cleared", False), ("faulty", False),
    ("Check-Fail", True), ("FAIL", True), ("fault_timeout", True), ("failure", True),
    ("fail_no_path", True), ("fault_not_docked", True), ("no_fail", False), ("fail_cleared", False),
])
def test_failure_words(result, failed):
    assert summarize_job(rec(result))["failed"] is failed


@pytest.mark.asyncio
async def test_a_failure_followed_by_a_newer_job_between_reads_still_counts():
    coord = _coordinator([rec("success", ts=T)])
    await coord.async_refresh_last_route()
    assert coord.failed_job is None and coord.last_job["result"] == "success"
    # Stuck, rescued, recharged: both reports land before the next read.
    coord.async_get_clean_records = AsyncMock(return_value=[
        rec("button_recharge", ts=T + 20), rec("fail", [3019], ts=T + 10), rec("success", ts=T)])
    await coord.async_refresh_last_route()
    assert coord.last_job["result"] == "button_recharge" and coord.failed_job["result"] == "fail"
    await coord.async_refresh_last_route()  # nothing new: still flagged
    assert coord.failed_job["result"] == "fail"
    coord.async_get_clean_records = AsyncMock(return_value=[rec("success", ts=T + 30), rec("button_recharge", ts=T + 20)])
    await coord.async_refresh_last_route()
    assert coord.failed_job is None and coord.last_job["result"] == "success"


@pytest.mark.asyncio
async def test_after_a_restart_only_the_newest_report_counts():
    coord = _coordinator([rec("success", ts=T + 20), rec("fail", ts=T + 10)])
    await coord.async_refresh_last_route()
    assert coord.failed_job is None


def test_listeners_wait_for_the_first_update():
    coord = _coordinator()
    coord.data = None
    coord._set_last_job([rec("fail")])
    coord.async_update_listeners.assert_not_called()
    assert coord.failed_job is not None


@pytest.mark.asyncio
async def test_no_read_while_stopping_or_locked():
    coord = _coordinator([rec("fail")])
    coord._map_stopping = True
    await coord.async_refresh_last_route()
    coord._map_stopping = False
    async with coord._route_refresh_lock:
        await asyncio.wait_for(coord.async_refresh_last_route(), 1)  # must return, not wait for the lock
    coord.async_get_clean_records.assert_not_awaited()


@pytest.mark.asyncio
async def test_no_route_work_without_a_map(caplog):
    coord = _coordinator([rec("fail")])
    coord.async_get_map_policy = AsyncMock()
    await coord.async_refresh_last_route()
    coord.async_get_map_policy.assert_not_awaited()
    assert "historical route" not in caplog.text


@pytest.mark.asyncio
async def test_a_map_loaded_during_the_read_gets_its_route():
    coord = _coordinator()
    loaded = {"attributes": {"last_route": {}}}

    async def read():
        coord.map_data = loaded  # the map finished loading while the reports were being read
        return [rec("success")]
    coord.async_get_clean_records = read
    coord._map_bucket = "bucket"
    coord.async_get_map_policy = AsyncMock(return_value=({}, "us-west-2"))
    coord.hass = MagicMock()
    coord.hass.async_add_executor_job = AsyncMock(return_value={"status": "different_map"})
    await coord.async_refresh_last_route()
    coord.async_get_map_policy.assert_awaited_once()


@pytest.mark.asyncio
async def test_reports_are_read_before_the_map_loads():
    coord = _coordinator()
    coord._is_k10 = coord._is_k10_pro = lambda: False
    coord._ensure_token = AsyncMock()
    coord.device_mac = "AABBCCDDEEFF"
    coord.async_get_properties = AsyncMock(return_value={})
    coord.async_refresh_position = AsyncMock()
    coord._last_room_refresh = 10**12
    coord._rooms = {}
    coord.hass = MagicMock()
    coord.hass.async_create_task = MagicMock(side_effect=lambda c: c.close())
    await coord._async_update_data()
    coord.hass.async_create_task.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize("device_type", [None, "WoSweeperOrigin", "WoSweeperMini", "WoSweeperMiniPro"])
async def test_platforms_add_the_last_job_entities_for_the_s10_only(device_type):
    from custom_components.switchbot_vacuum import binary_sensor, sensor
    from custom_components.switchbot_vacuum.const import DOMAIN
    coord = _coordinator()
    entry = MagicMock(entry_id="e1", data={} if device_type is None else {"device_type": device_type})
    hass = MagicMock()
    hass.data = {DOMAIN: {"e1": coord}}
    coord.async_add_listener = MagicMock()
    added = []
    await binary_sensor.async_setup_entry(hass, entry, added.extend)
    await sensor.async_setup_entry(hass, entry, added.extend)
    kinds = {type(e).__name__ for e in added}
    s10 = device_type in (None, "WoSweeperOrigin")
    assert ("SwitchBotLastJobFailed" in kinds) is s10 and ("SwitchBotLastJobSensor" in kinds) is s10


def test_entities():
    coord = _coordinator()
    sensor, flag = SwitchBotLastJobSensor(coord), SwitchBotLastJobFailed(coord)
    assert sensor.unique_id == "AABBCCDDEEFF_last_job" and flag.unique_id == "AABBCCDDEEFF_last_job_failed"
    assert sensor.native_value is None and sensor.extra_state_attributes == {}
    assert flag.is_on is None and flag.extra_state_attributes == {}
    coord.last_job = coord.failed_job = summarize_job(rec("fault_timeout", [2006]))
    assert sensor.native_value == "fault_timeout" and "result" not in sensor.extra_state_attributes
    assert sensor.extra_state_attributes["messages"] == ["Anti-Tangle Brush may be tangled with debris"]
    assert flag.is_on is True
    assert flag.extra_state_attributes == {"result": "fault_timeout", "started": "2026-11-30T00:53:20+00:00",
                                           "errors": ["brush_tangled"], "messages": ["Anti-Tangle Brush may be tangled with debris"]}
    coord.failed_job = None
    assert flag.is_on is False and flag.extra_state_attributes == {}
    assert sensor.has_entity_name and flag.has_entity_name


@pytest.mark.asyncio
async def test_an_empty_reply_keeps_an_active_failure():
    coord = _coordinator([rec("fail", ts=T)])
    await coord.async_refresh_last_route()
    assert coord.failed_job is not None
    coord.async_get_clean_records = AsyncMock(return_value=[])
    await coord.async_refresh_last_route()
    assert coord.failed_job is not None and coord.last_job["result"] == "fail"
    coord.async_get_clean_records = AsyncMock(return_value=[rec("fail", ts=T)])
    await coord.async_refresh_last_route()
    assert coord.failed_job is not None
