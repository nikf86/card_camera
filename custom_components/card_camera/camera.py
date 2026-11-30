"""The camera: draws its card when watched entities change, serves the last frame.

Snapshots and the HomeKit live view hand out the cached JPEG, so a Home app
tile costs almost nothing between frames.
"""

from __future__ import annotations

from collections import deque
import io
import logging
import threading
import time
from typing import Any

from PIL import Image

from homeassistant.components.camera import Camera
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from .card import Card
from .const import (
    CARDS_FOLDER,
    CONF_CARD,
    CONF_ENTITIES,
    CONF_FPS,
    CONF_RESOLUTION,
    CONF_TOKEN,
    DOMAIN,
    JPEG_QUALITY,
    LOAD_WINDOW,
    MAX_PIXELS_PER_SECOND,
    NAME,
    RATINGS,
)
from .loader import async_cards

_LOGGER = logging.getLogger(__name__)
_DRAW_LOCK = threading.Lock()  # one frame at a time: fonts are shared, CPU stays calm


def _frame(card: Card, data: Any) -> tuple[bytes, float]:
    """Draw and encode one frame (worker thread); return (JPEG, CPU ms)."""
    with _DRAW_LOCK:
        start = time.thread_time()
        img = card.draw(data)
        if isinstance(img, Image.Image):
            buf = io.BytesIO()
            img.convert("RGB").save(buf, format="JPEG", quality=JPEG_QUALITY)
            img = buf.getvalue()
        return img, (time.thread_time() - start) * 1000


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    cfg = {**entry.data, **entry.options}
    cards = await async_cards(hass)
    card_cls = cards.get(cfg[CONF_CARD])
    issue_id = f"card_missing_{entry.entry_id}"
    if card_cls is None:
        _LOGGER.error("%s: card '%s' not found in the card folder", entry.title, cfg[CONF_CARD])
        ir.async_create_issue(
            hass, DOMAIN, issue_id, is_fixable=False, is_persistent=False, severity=ir.IssueSeverity.ERROR,
            translation_key="card_missing",
            translation_placeholders={"camera": entry.title, "file": f"/config/{CARDS_FOLDER}/{cfg[CONF_CARD]}.py"},
        )
        return
    ir.async_delete_issue(hass, DOMAIN, issue_id)
    async_add_entities([CardCamera(entry, card_cls)])


class CardCamera(Camera):
    """One camera per configured card."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_brand = NAME

    def __init__(self, entry: ConfigEntry, card_cls: type[Card]) -> None:
        super().__init__()
        cfg = {**entry.data, **entry.options}
        self.entry_id = entry.entry_id
        self.token: str = entry.data[CONF_TOKEN]
        self.width, self.height = (int(v) for v in cfg[CONF_RESOLUTION].split("x"))
        self.fps = float(cfg[CONF_FPS])
        self.interval = 1 / self.fps
        self._attr_frame_interval = self.interval
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, manufacturer=NAME,
            model=card_cls.title, entry_type=DeviceEntryType.SERVICE,
        )
        self._card_cls = card_cls
        self._entities = list(cfg.get(CONF_ENTITIES) or [])
        self.card: Card | None = None
        self.image: bytes | None = None
        self.stats: deque[tuple[float, float]] = deque()
        self._last = 0.0
        self._pending: CALLBACK_TYPE | None = None

    # ── lifecycle ───────────────────────────────────────────────────────────
    async def async_added_to_hass(self) -> None:
        self.hass.data[DOMAIN][self.entry_id] = self
        card = self._card_cls(self.hass, self._entities, self.width, self.height, self.fps)
        card._redraw = self.schedule  # noqa: SLF001
        await card.async_setup()
        self.card = card
        await self._async_safe_render()
        if card.watched:
            self.async_on_remove(async_track_state_change_event(self.hass, card.watched, self._async_changed))

    async def async_will_remove_from_hass(self) -> None:
        if self._pending:
            self._pending()
            self._pending = None
        self.hass.data[DOMAIN].pop(self.entry_id, None)

    # ── scheduling ──────────────────────────────────────────────────────────
    @callback
    def _async_changed(self, event: Event[EventStateChangedData]) -> None:
        self.schedule()

    @callback
    def schedule(self, delay: float | None = None) -> None:
        """Draw once more; changes within one frame interval are merged."""
        if self._pending or self.card is None:
            return
        wait = max(0.0, self._last + self.interval - time.monotonic())
        self._pending = async_call_later(self.hass, max(wait, delay or 0.0), self._async_fire)

    async def _async_fire(self, _now) -> None:
        self._pending = None
        await self._async_safe_render()

    async def _async_safe_render(self) -> None:
        try:
            await self._async_render()
        except Exception:  # noqa: BLE001 - keep serving the last frame
            _LOGGER.exception("%s: frame failed", self.entity_id)

    async def _async_render(self) -> None:
        card = self.card
        if card is None:
            return
        self._last = time.monotonic()
        data = card.collect()
        self.image, ms = await self.hass.async_add_executor_job(_frame, card, data)
        now = time.monotonic()
        self.stats.append((now, ms))
        while self.stats and self.stats[0][0] < now - LOAD_WINDOW:
            self.stats.popleft()
        if (again := card.redraw_in()) is not None:
            self.schedule(again)

    # ── load statistics for the Load sensor ─────────────────────────────────
    def load(self) -> dict[str, Any]:
        now = time.monotonic()
        recent = [ms for t, ms in self.stats if t >= now - LOAD_WINDOW]
        busy = sum(recent) / (LOAD_WINDOW * 1000) * 100
        return {
            "load": round(busy, 2),
            "rating": next(name for limit, name in RATINGS if busy < limit),
            "frames_last_10_min": len(recent),
            "avg_frame_ms": round(sum(recent) / len(recent), 1) if recent else None,
            "frame_size_kb": round(len(self.image) / 1024, 1) if self.image else None,
            "live_view_load": f"{round(self.width * self.height * self.fps / MAX_PIXELS_PER_SECOND * 100)} %",
            "resolution": f"{self.width}x{self.height}",
            "max_fps": self.fps,
            "card": self._card_cls.title,
        }

    # ── camera API ──────────────────────────────────────────────────────────
    async def async_camera_image(self, width: int | None = None, height: int | None = None) -> bytes | None:
        if self.image is None:
            await self._async_safe_render()
        return self.image

    async def stream_source(self) -> str | None:
        """ffmpeg input for HomeKit's live view: re-reads the last frame at `fps`."""
        api = self.hass.config.api
        if api is None:
            return None
        scheme = "https" if api.use_ssl else "http"
        url = f"{scheme}://127.0.0.1:{api.port}/api/{DOMAIN}/{self.entry_id}/{self.token}/frame.jpg"
        return f"-f image2 -pattern_type none -c:v mjpeg -loop 1 -framerate {self.fps:g} -re -i {url}"
