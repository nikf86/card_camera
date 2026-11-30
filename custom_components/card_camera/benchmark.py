"""card_camera.benchmark: draw a card many times and report how heavy it is."""

from __future__ import annotations

import asyncio
import statistics
import time
from typing import Any

import voluptuous as vol

from homeassistant.components import persistent_notification
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .camera import _frame
from .const import DOMAIN, MAX_PIXELS_PER_SECOND, RATINGS, RESOLUTIONS

SERVICE = "benchmark"
ATTR_FRAMES = "frames"
SCHEMA = vol.Schema({
    vol.Required(ATTR_ENTITY_ID): cv.entity_id,
    vol.Optional(ATTR_FRAMES, default=20): vol.All(vol.Coerce(int), vol.Range(min=5, max=100)),
})
IDLE_SECONDS = 3


def _rating(load: float) -> str:
    return next(name for limit, name in RATINGS if load < limit)


async def async_benchmark(hass: HomeAssistant, entity_id: str, frames: int = 20) -> dict[str, Any]:
    """Run the benchmark for one Card Camera; also posts a notification."""
    cam = next((c for c in hass.data.get(DOMAIN, {}).values() if c.entity_id == entity_id), None)
    if cam is None or cam.card is None:
        raise ServiceValidationError(f"{entity_id} is not a running Card Camera")
    card_cls, entities, fps = cam._card_cls, cam._entities, cam.fps  # noqa: SLF001

    # Home Assistant's own CPU use before the test (process time / wall time)
    p0, w0 = time.process_time(), time.monotonic()
    await asyncio.sleep(IDLE_SECONDS)
    idle = (time.process_time() - p0) / (time.monotonic() - w0) * 100

    results: dict[str, Any] = {}
    p0, w0 = time.process_time(), time.monotonic()
    for res in RESOLUTIONS:
        w, h = (int(v) for v in res.split("x"))
        card = card_cls(hass, entities, w, h, fps)
        await card.async_setup()
        times, size = [], 0
        for i in range(frames + 1):  # the first frame warms caches and is not counted
            data = card.collect()
            image, ms = await hass.async_add_executor_job(_frame, card, data)
            if i:
                times.append(ms)
                size = len(image)
        med = statistics.median(times)
        load = fps * med / 10  # % of one core if every frame changes (worst case)
        results[res] = {
            "median_ms": round(med, 1),
            "max_ms": round(max(times), 1),
            "frame_kb": round(size / 1024, 1),
            "worst_case_load_pct": round(load, 2),
            "rating": _rating(load),
            "live_view_load": f"{round(w * h * fps / MAX_PIXELS_PER_SECOND * 100)} %",
        }
    busy = (time.process_time() - p0) / (time.monotonic() - w0) * 100

    report = {
        "camera": entity_id,
        "card": card_cls.title,
        "frames_per_size": frames,
        "fps": fps,
        "current_resolution": f"{cam.width}x{cam.height}",
        "ha_cpu_idle_pct": round(idle, 1),
        "ha_cpu_during_test_pct": round(busy, 1),
        "sizes": results,
    }
    rows = "\n".join(
        f"| {r}{' ←' if r == report['current_resolution'] else ''} | {v['median_ms']} ms | {v['max_ms']} ms "
        f"| {v['frame_kb']} KB | {v['worst_case_load_pct']} % ({v['rating']}) |"
        for r, v in results.items()
    )
    persistent_notification.async_create(
        hass,
        f"**{card_cls.title}** at {fps:g} fps, {frames} frames per size\n\n"
        "| Size | Median | Worst | Frame | Load if every frame changes |\n|---|---|---|---|---|\n"
        f"{rows}\n\nHome Assistant CPU: {report['ha_cpu_idle_pct']} % idle, "
        f"{report['ha_cpu_during_test_pct']} % while drawing non-stop (100 % = one core).",
        title=f"Card Camera benchmark: {entity_id}",
        notification_id=f"{DOMAIN}_benchmark_{entity_id}",
    )
    return report


def async_register(hass: HomeAssistant) -> None:
    async def handle(call: ServiceCall) -> ServiceResponse:
        return await async_benchmark(hass, call.data[ATTR_ENTITY_ID], call.data[ATTR_FRAMES])

    hass.services.async_register(DOMAIN, SERVICE, handle, schema=SCHEMA, supports_response=SupportsResponse.OPTIONAL)
