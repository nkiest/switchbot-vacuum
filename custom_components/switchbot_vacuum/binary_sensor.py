"""Binary sensor entities for SwitchBot Vacuum."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DEVICE_TYPE_K10,
    DEVICE_TYPE_K10PRO,
    DOMAIN,
    ERROR_CODES,
    NON_ERROR_STATUS_CODES,
    WORK_STATUS_FAULT,
)
from .coordinator import SwitchBotS10Coordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up binary sensor entities."""
    coordinator: SwitchBotS10Coordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[BinarySensorEntity] = [SwitchBotVacuumProblem(coordinator)]
    if entry.data.get("device_type", "") not in (DEVICE_TYPE_K10, DEVICE_TYPE_K10PRO):
        entities.append(SwitchBotLastJobFailed(coordinator))
    async_add_entities(entities)


class SwitchBotVacuumProblem(
    CoordinatorEntity[SwitchBotS10Coordinator], BinarySensorEntity
):
    """Binary sensor that is ON when the vacuum has any error."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: SwitchBotS10Coordinator) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_mac}_problem"
        self._attr_name = "Problem"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_mac)},
        )

    @property
    def is_on(self) -> bool:
        """Return True if there is an active error."""
        error_code = self.coordinator.data.get("error_code", 0)
        work_status = self.coordinator.data.get("work_status", 0)
        return error_code not in NON_ERROR_STATUS_CODES or work_status == WORK_STATUS_FAULT

    @property
    def extra_state_attributes(self) -> dict[str, str | int]:
        """Return error details."""
        error_code = self.coordinator.data.get("error_code", 0)
        error_type = ERROR_CODES.get(error_code, f"error_{error_code}")
        return {
            "error_code": error_code,
            "error_type": error_type,
        }


class SwitchBotLastJobFailed(
    CoordinatorEntity[SwitchBotS10Coordinator], BinarySensorEntity
):
    """On when a job in the app's cleaning history ended in a fault (S10).

    The live error property does not change when the S10 gets stuck; the job's report does.
    On when the newest report is a failure, or a failure appeared since the previous read
    with a newer report after it; off once a read brings new reports and none failed.
    """

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_has_entity_name = True

    def __init__(self, coordinator: SwitchBotS10Coordinator) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_mac}_last_job_failed"
        self._attr_name = "Last job failed"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_mac)},
        )

    @property
    def is_on(self) -> bool | None:
        """Return True after a failed job, None before the first report is read."""
        if self.coordinator.last_job is None:
            return None
        return self.coordinator.failed_job is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what the app would say about the failed job."""
        job = self.coordinator.failed_job
        if not job:
            return {}
        return {k: job[k] for k in ("result", "started", "errors", "messages")}

