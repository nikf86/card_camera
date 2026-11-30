"""Fonts for cards: Inter (bundled, SIL OFL 1.1) or your own.

font(size, weight)          -> Inter, any weight 100-900
font(size, weight, "Name")  -> <config>/card_camera/fonts/Name.ttf (or .otf)

Each (size, weight, family) is loaded once and cached. If a font can't be
opened, Inter is used; if Inter can't be opened, Pillow's built-in font.
"""

from __future__ import annotations

from functools import lru_cache
import logging
from pathlib import Path

from PIL import ImageFont

_LOGGER = logging.getLogger(__name__)
FONT_FILE = Path(__file__).parent / "fonts" / "Inter.ttf"
USER_FONTS: Path | None = None  # set at setup: <config>/card_camera/fonts


def _find(family: str) -> Path | None:
    if USER_FONTS is None or not USER_FONTS.is_dir():
        return None
    want = family.lower()
    for path in USER_FONTS.iterdir():
        if path.suffix.lower() in (".ttf", ".otf") and path.stem.lower() == want:
            return path
    return None


def _set_weight(f: ImageFont.FreeTypeFont, weight: int, opsz: float | None) -> None:
    """Pick the weight (and optical size) on variable fonts; static fonts stay as they are."""
    try:
        axes = f.get_variation_axes()
    except (OSError, AttributeError):
        return
    values = []
    for axis in axes:
        name = axis.get("name", b"")
        name = name.decode(errors="ignore") if isinstance(name, bytes) else str(name)
        if name.lower().startswith("weight"):
            v = weight
        elif name.lower().startswith("optical") and opsz is not None:
            v = opsz
        else:
            v = axis["default"]
        values.append(min(max(v, axis["minimum"]), axis["maximum"]))
    try:
        f.set_variation_by_axes(values)
    except (OSError, ValueError):
        pass


@lru_cache(maxsize=128)
def font(size: float, weight: int = 400, family: str | None = None):
    """A font at `size` px and `weight` (100-900), Inter unless `family` is given."""
    size = max(8, round(size))
    path = _find(family) if family else None
    if family and path is None:
        _LOGGER.warning("Font '%s' not found in %s; using Inter", family, USER_FONTS)
    try:
        f = ImageFont.truetype(str(path or FONT_FILE), size)
        _set_weight(f, weight, None if path else 14)  # Inter: optical size 14 = text design
        return f
    except OSError as err:
        _LOGGER.warning("Font not loaded (%s); using Pillow's default font", err)
        try:
            return ImageFont.load_default(size=size)
        except (OSError, TypeError):
            return ImageFont.load_default()
