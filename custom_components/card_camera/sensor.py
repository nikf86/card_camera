"""Load sensor: how heavy a feed is for the server.

State: % of one CPU core spent drawing frames over the last 10 minutes.
Attributes: rating (very light / light / moderate / heavy), frames drawn,
average frame time, frame size and the estimated live-view load.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval

from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([LoadSensor(entry)])


class LoadSensor(SensorEntity):
    """Measured drawing load of one feed, refreshed once a minute."""

    _attr_has_entity_name = True
    _attr_translation_key = "load"
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_suggested_display_precision = 2
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry_id = entry.entry_id
        self._attr_unique_id = f"{entry.entry_id}_load"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._extra: dict[str, Any] = {}

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_track_time_interval(self.hass, self._async_refresh, timedelta(minutes=1))
        )
        self._async_refresh(None)

    @callback
    def _async_refresh(self, _now) -> None:
        cam = self.hass.data.get(DOMAIN, {}).get(self._entry_id)
        if cam is None:
            return
        data = cam.load()
        self._attr_native_value = data.pop("load")
        self._extra = data
        self.async_write_ha_state()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._extra
