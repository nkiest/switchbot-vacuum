"""The device page follows firmware updates without a reload."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import create_autospec, patch

import pytest
from homeassistant.helpers.device_registry import DeviceRegistry

from custom_components.switchbot_vacuum import sync_sw_version
from custom_components.switchbot_vacuum.const import DOMAIN

MAC = "AABBCCDDEEFF"


def _run(firmware, device):
    """Run the sync against an autospec registry (wrong method or argument names fail)."""
    registry = create_autospec(DeviceRegistry, instance=True)
    registry.async_get_device.return_value = device
    coordinator = SimpleNamespace(data={"firmware": firmware}, device_mac=MAC)
    with patch("custom_components.switchbot_vacuum.dr.async_get", return_value=registry) as get:
        sync_sw_version("hass", coordinator)
    return registry, get


def test_new_firmware_updates_device():
    device = SimpleNamespace(id="dev1", sw_version="1.1.062.260319")
    registry, get = _run("1.1.066.260319", device)
    get.assert_called_once_with("hass")
    registry.async_get_device.assert_called_once_with(identifiers={(DOMAIN, MAC)})
    registry.async_update_device.assert_called_once_with("dev1", sw_version="1.1.066.260319")


def test_same_firmware_writes_nothing():
    registry, _ = _run("1.1.066", SimpleNamespace(id="dev1", sw_version="1.1.066"))
    registry.async_update_device.assert_not_called()


def test_device_not_registered_yet():
    registry, _ = _run("1.1.066", None)
    registry.async_update_device.assert_not_called()


@pytest.mark.parametrize("firmware", ["", None, 1166])
def test_missing_firmware_keeps_device(firmware):
    registry, get = _run(firmware, SimpleNamespace(id="dev1", sw_version="1.1.061"))
    get.assert_not_called()
    registry.async_update_device.assert_not_called()


def test_no_data_yet():
    registry = create_autospec(DeviceRegistry, instance=True)
    with patch("custom_components.switchbot_vacuum.dr.async_get", return_value=registry):
        sync_sw_version("hass", SimpleNamespace(data=None, device_mac=MAC))
    registry.async_update_device.assert_not_called()


async def test_setup_registers_the_listener():
    """The sync is wired to the coordinator, not to an entity that can be disabled."""
    from unittest.mock import AsyncMock, MagicMock

    import custom_components.switchbot_vacuum as integration

    hass = MagicMock()
    hass.data = {}
    hass.config_entries.async_forward_entry_setups = AsyncMock()
    entry = MagicMock(entry_id="e1")
    coordinator = MagicMock()
    coordinator.async_config_entry_first_refresh = AsyncMock()
    remove = MagicMock(name="remove_listener")
    coordinator.async_add_listener.return_value = remove
    order = []
    hass.config_entries.async_forward_entry_setups.side_effect = lambda *a: order.append("platforms")
    coordinator.async_add_listener.side_effect = lambda cb: order.append("listener") or remove
    with patch.object(integration, "SwitchBotS10Coordinator", return_value=coordinator), \
            patch.object(integration, "sync_sw_version") as sync:
        assert await integration.async_setup_entry(hass, entry)
        assert order == ["platforms", "listener"]  # the device exists before the first sync
        coordinator.async_add_listener.assert_called_once()
        listener = coordinator.async_add_listener.call_args.args[0]
        sync.assert_not_called()
        listener()
        sync.assert_called_once_with(hass, coordinator)
    entry.async_on_unload.assert_any_call(remove)
