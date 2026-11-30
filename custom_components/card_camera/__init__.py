"""Card Camera: turns a card of entities into a light camera feed (Apple Home, any camera viewer)."""

from __future__ import annotations

from pathlib import Path
import secrets

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.http import KEY_HASS
from homeassistant.helpers.typing import ConfigType

from . import benchmark, fonts
from .const import CARDS_FOLDER, DOMAIN

PLATFORMS = [Platform.CAMERA, Platform.SENSOR, Platform.BUTTON]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the frame endpoint (HomeKit live view) and the benchmark action."""
    hass.data.setdefault(DOMAIN, {})
    fonts.USER_FONTS = Path(hass.config.config_dir) / CARDS_FOLDER / "fonts"
    hass.http.register_view(FeedFrameView)
    benchmark.async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one card camera."""
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a card camera."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


class FeedFrameView(HomeAssistantView):
    """Serve the latest frame to ffmpeg (HomeKit live view).

    No login: ffmpeg can't send one. The URL carries a random per-camera
    token instead, and the endpoint only returns the already rendered JPEG.
    """

    url = "/api/card_camera/{entry_id}/{token}/frame.jpg"
    name = "api:card_camera:frame"
    requires_auth = False

    async def get(self, request: web.Request, entry_id: str, token: str) -> web.Response:
        cam = request.app[KEY_HASS].data.get(DOMAIN, {}).get(entry_id)
        if cam is None or not secrets.compare_digest(token, cam.token):
            return web.Response(status=404)
        if (image := cam.image) is None:
            return web.Response(status=503)
        return web.Response(body=image, content_type="image/jpeg", headers={"Cache-Control": "no-store"})
