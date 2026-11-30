"""The card API. A card is a .py file in <config>/card_camera/ with a Card
subclass and CARD = YourCard; see the README for an example.
"""

from __future__ import annotations

from typing import Any, Callable

from PIL import Image, ImageDraw

from homeassistant.core import HomeAssistant

from .fonts import font

__all__ = ["Card", "font", "fit_text", "number"]


class Card:
    """Base class for cards. Override collect() and draw()."""

    title: str = "Card"
    description: str = ""
    default_fps: float = 0.2
    # (min, max) entities chosen in the setup dialog; (0, 0) = the card picks its own
    entities_needed: tuple[int, int] = (0, 0)

    def __init__(self, hass: HomeAssistant, entities: list[str], width: int, height: int, fps: float) -> None:
        self.hass = hass
        self.entities = entities
        self.width, self.height = width, height
        self.size = (width, height)
        self.scale = width / 1280
        self.fps = fps
        self._redraw: Callable[[], None] = lambda: None

    # ── to override ─────────────────────────────────────────────────────────
    @property
    def watched(self) -> list[str]:
        """Entities whose changes trigger a new frame."""
        return list(self.entities)

    async def async_setup(self) -> None:
        """Load files once (use hass.async_add_executor_job for disk access)."""

    def collect(self) -> Any:
        """Read what the frame needs (runs in the event loop: no disk or network)."""
        return None

    def draw(self, data: Any) -> Image.Image:
        """Draw the frame from collect()'s data (runs in a worker thread)."""
        raise NotImplementedError

    def redraw_in(self) -> float | None:
        """Seconds until the next frame even without changes (None = wait for changes)."""
        return None

    # ── helpers ─────────────────────────────────────────────────────────────
    def request_redraw(self) -> None:
        """Ask for a new frame, e.g. after an image finished loading."""
        self._redraw()


def fit_text(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: float) -> str:
    """Shorten text with '...' until it fits max_width pixels."""
    if draw.textlength(text, font=fnt) <= max_width:
        return text
    while text and draw.textlength(text + "...", font=fnt) > max_width:
        text = text[:-1]
    return text.rstrip() + "..."


def number(value: Any, decimals: int | None = None) -> str:
    """Format a state value: '21.5', '22', or as given if not a number."""
    try:
        val = float(value)
    except (TypeError, ValueError):
        return str(value)
    if decimals is not None:
        return f"{val:.{decimals}f}"
    return str(int(val)) if val.is_integer() else f"{val:.1f}"
