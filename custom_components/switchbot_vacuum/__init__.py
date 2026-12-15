"""The SwitchBot Vacuum integration."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .coordinator import SwitchBotS10Coordinator

PLATFORMS: list[Platform] = [
    Platform.VACUUM, Platform.SENSOR, Platform.BINARY_SENSOR,
    Platform.BUTTON, Platform.SELECT, Platform.IMAGE,
]

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up SwitchBot Vacuum from a config entry."""
    coordinator = SwitchBotS10Coordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    async def _async_stop_maps(event):
        await coordinator.async_stop_maps()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_stop_maps))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Added after the platforms so the device exists. This listener also keeps the
    # coordinator polling when every entity of the entry is disabled.
    entry.async_on_unload(coordinator.async_add_listener(lambda: sync_sw_version(hass, coordinator)))

    return True


@callback
def sync_sw_version(hass: HomeAssistant, coordinator: SwitchBotS10Coordinator) -> None:
    """Update the device's firmware version when the robot reports a new one.

    HA reads an entity's ``device_info`` only when the entity is added, so
    without this the device page keeps the old version until a reload. This
    runs on every coordinator update, independent of which entities are enabled.
    """
    firmware = (coordinator.data or {}).get("firmware")
    if not isinstance(firmware, str) or not firmware:
        return
    registry = dr.async_get(hass)
    device = registry.async_get_device(identifiers={(DOMAIN, coordinator.device_mac)})
    if device is not None and device.sw_version != firmware:
        registry.async_update_device(device.id, sw_version=firmware)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    await hass.data[DOMAIN][entry.entry_id].async_stop_maps()
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok
