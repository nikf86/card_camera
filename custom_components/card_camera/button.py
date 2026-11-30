"""Benchmark button on each Card Camera device."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .benchmark import async_benchmark
from .const import DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([BenchmarkButton(entry)])


class BenchmarkButton(ButtonEntity):
    """Press to draw the card 20 times per resolution; the result is a notification."""

    _attr_has_entity_name = True
    _attr_translation_key = "benchmark"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:speedometer"

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry_id = entry.entry_id
        self._attr_unique_id = f"{entry.entry_id}_benchmark"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    async def async_press(self) -> None:
        cam = self.hass.data.get(DOMAIN, {}).get(self._entry_id)
        if cam is None or cam.entity_id is None:
            raise HomeAssistantError("The camera is not running")
        await async_benchmark(self.hass, cam.entity_id)
