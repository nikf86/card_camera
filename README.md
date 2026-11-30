# Card Camera

**Home Assistant cards as cameras in Apple Home.**

<p>
  <img src="docs/flight_radar.png" alt="Flight radar card in the Home app" width="45%">
  <img src="docs/heating_rooms.png" alt="Heating rooms card in the Home app" width="45%">
</p>

The Home app can't show Home Assistant dashboards, but it can show cameras. Card
Camera draws a **card** – a small Python file that lays out your entities – as a
camera picture, and HomeKit Bridge passes that camera to Apple Home. Your sensors
then appear as a camera tile on iPhone, iPad, Mac and Apple TV.

No browser and no add-on: frames are drawn only when a value changes, so a tile
costs almost nothing.

- 640×360, 1280×720 or 1920×1080 (16:9, up to Apple's recommended maximum)
- 0.1–5 frames per second, limited so small servers never struggle
- A **Load** sensor and a **Benchmark** button per camera show how heavy a card is

## Install

HACS → ⋮ → **Custom repositories** → add this repository's URL as type
*Integration* → install **Card Camera** → restart Home Assistant.

## Add a camera

1. Save a card as a `.py` file in `/config/card_camera/` (the example below).
2. **Settings → Devices & services → Add integration → Card Camera.**
3. Pick the card, the resolution and the frame rate.

After editing a card file, reload its camera (**Card Camera → ⋮ → Reload**).
A card with an error shows up under **Settings → Repairs** with the file and line.

## Example card

Four entities as tiles. Save it as `/config/card_camera/four_entities.py` and
replace the four entity IDs under `ENTITIES` with your own.

To make your own card, feed this example to an AI tool along with your entity
names and describe the card you want.

```python
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.card_camera.card import Card, fit_text, font, number

ENTITIES = [
    "sensor.living_room_temperature",
    "sensor.living_room_humidity",
    "sensor.outdoor_temperature",
    "binary_sensor.front_door",
]

ORANGE = (255, 159, 10)
BLUE = (10, 132, 255)
CYAN = (100, 210, 255)
GREEN = (48, 209, 88)
YELLOW = (255, 214, 10)
PURPLE = (191, 90, 242)
INDIGO = (94, 92, 230)
GREY = (142, 142, 147)
ACCENTS = {
    "temperature": ORANGE, "humidity": CYAN, "moisture": CYAN, "battery": GREEN,
    "power": YELLOW, "energy": YELLOW, "illuminance": YELLOW, "carbon_dioxide": PURPLE,
    "volatile_organic_compounds": PURPLE, "pm25": PURPLE, "pressure": INDIGO,
}
BINARY_WORDS = {
    "door": ("Open", "Closed"), "window": ("Open", "Closed"), "opening": ("Open", "Closed"),
    "garage_door": ("Open", "Closed"), "motion": ("Detected", "Clear"),
    "occupancy": ("Detected", "Clear"), "presence": ("Home", "Away"),
    "moisture": ("Wet", "Dry"), "smoke": ("Detected", "Clear"),
}
GRID = {1: (1, 1), 2: (2, 1), 3: (3, 1), 4: (2, 2)}


@dataclass(frozen=True, slots=True)
class Tile:
    name: str
    value: str
    unit: str = ""
    detail: str = ""
    accent: tuple[int, int, int] = BLUE
    available: bool = True


class FourEntitiesCard(Card):
    title = "Four entities"
    description = "Four entities as tiles with name, value and unit."
    default_fps = 0.2

    @property
    def watched(self) -> list[str]:
        return ENTITIES

    def collect(self) -> tuple[list[Tile], str]:
        tiles = [self._tile(e) for e in ENTITIES[:4]]
        return tiles, "Updated " + dt_util.now().strftime("%H:%M")

    def _tile(self, entity_id: str) -> Tile:
        state = self.hass.states.get(entity_id)
        if state is None:
            return Tile(entity_id, "--", detail="Not found", available=False)
        if state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return Tile(state.name, "--", detail="No Response", available=False)
        domain = entity_id.split(".", 1)[0]
        attrs = state.attributes
        if domain == "climate":
            cur = attrs.get("current_temperature")
            action = attrs.get("hvac_action") or state.state
            parts = [str(action).replace("_", " ").capitalize()]
            if attrs.get("temperature") is not None and state.state != "off":
                parts.append(f"{number(attrs['temperature'])}°")
            if attrs.get("current_humidity") is not None:
                parts.append(f"{number(attrs['current_humidity'])} %")
            return Tile(state.name, number(cur) if cur is not None else "--",
                        str(self.hass.config.units.temperature_unit), " · ".join(parts),
                        ORANGE if action in ("heating", "preheating") else GREY)
        if domain == "binary_sensor":
            on, off = BINARY_WORDS.get(attrs.get("device_class"), ("On", "Off"))
            is_on = state.state == "on"
            return Tile(state.name, on if is_on else off, accent=ORANGE if is_on else GREY)
        if domain in ("switch", "light", "input_boolean", "fan"):
            is_on = state.state == "on"
            return Tile(state.name, "On" if is_on else "Off", accent=YELLOW if is_on else GREY)
        unit = str(attrs.get(ATTR_UNIT_OF_MEASUREMENT) or "")
        return Tile(state.name, number(state.state, self._precision(entity_id)), unit,
                    accent=ACCENTS.get(attrs.get("device_class"), BLUE))

    def _precision(self, entity_id: str) -> int | None:
        entry = er.async_get(self.hass).async_get(entity_id)
        if entry is None:
            return None
        opts = entry.options.get("sensor", {})
        prec = opts.get("display_precision", opts.get("suggested_display_precision"))
        return int(prec) if prec is not None else None

    def draw(self, data: tuple[list[Tile], str]) -> Image.Image:
        tiles, footer = data
        w, h, s = self.width, self.height, self.scale
        img = _background(w, h)
        n = max(1, min(len(tiles), 4))
        cols, rows = GRID[n]
        pad, gap, foot = 44 * s, 28 * s, 40 * s
        tw = (w - 2 * pad - (cols - 1) * gap) / cols
        th = (h - 2 * pad - foot - (rows - 1) * gap) / rows
        rad = round(34 * s)
        boxes = []
        for i in range(n):
            c, r = i % cols, i // cols
            x0, y0 = pad + c * (tw + gap), pad + r * (th + gap)
            boxes.append((x0, y0, x0 + tw, y0 + th))

        q = 4
        glow = Image.new("RGB", (w // q, h // q), (0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for (x0, y0, x1, y1), t in zip(boxes, tiles, strict=False):
            if t.available:
                r = 0.42 * min(x1 - x0, y1 - y0)
                gd.ellipse(((x1 - 1.6 * r) / q, (y0 - 0.3 * r) / q, (x1 + 0.2 * r) / q, (y0 + 1.5 * r) / q),
                           fill=tuple(c // 3 for c in t.accent))
        glow = glow.filter(ImageFilter.GaussianBlur(70 * s / q)).resize((w, h), Image.Resampling.BILINEAR)
        img = ImageChops.add(img, glow)

        d = ImageDraw.Draw(img, "RGBA")
        f_name, f_detail, f_foot = font(30 * s, 500), font(25 * s), font(22 * s)
        for (x0, y0, x1, y1), t in zip(boxes, tiles, strict=False):
            d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=(255, 255, 255, 20 if t.available else 10),
                                outline=(255, 255, 255, 34), width=max(1, round(1.5 * s)))
            ins = 34 * s
            inner = (x1 - x0) - 2 * ins
            dot = 9 * s
            d.ellipse((x1 - ins - 2 * dot, y0 + ins + 4 * s, x1 - ins, y0 + ins + 4 * s + 2 * dot),
                      fill=(*t.accent, 255) if t.available else (*GREY, 120))
            d.text((x0 + ins, y0 + ins), fit_text(d, t.name, f_name, inner - 3 * dot), font=f_name,
                   fill=(235, 235, 245, 170))
            th_ = y1 - y0
            vsize = min(th_ * 0.36, (x1 - x0) * 0.24)
            f_val, f_unit = font(vsize, 600), font(vsize * 0.42, 500)
            base = y1 - ins - (38 * s if t.detail else 0)
            unit_w = d.textlength(t.unit, font=f_unit) + 8 * s if t.unit else 0
            val = fit_text(d, t.value, f_val, inner - unit_w)
            d.text((x0 + ins, base), val, font=f_val, fill=(255, 255, 255, 255 if t.available else 110), anchor="ls")
            if t.unit:
                d.text((x0 + ins + d.textlength(val, font=f_val) + 8 * s, base), t.unit, font=f_unit,
                       fill=(235, 235, 245, 150), anchor="ls")
            if t.detail:
                d.text((x0 + ins, y1 - ins), fit_text(d, t.detail, f_detail, inner), font=f_detail,
                       fill=(*t.accent, 230) if t.available else (235, 235, 245, 110), anchor="ls")
        d.text((w - pad, h - pad * 0.55), footer, font=f_foot, fill=(235, 235, 245, 100), anchor="rs")
        return img


_BG: dict[tuple[int, int], Image.Image] = {}


def _background(w: int, h: int) -> Image.Image:
    if (w, h) not in _BG:
        grad = Image.linear_gradient("L").resize((w, h))
        top = Image.new("RGB", (w, h), (22, 24, 34))
        bottom = Image.new("RGB", (w, h), (8, 9, 14))
        _BG[(w, h)] = Image.composite(bottom, top, grad)
    return _BG[(w, h)].copy()


CARD = FourEntitiesCard
```

Text uses the bundled Inter font (SIL OFL 1.1): `font(size, weight)`. For your own
font put `MyFont.ttf` in `/config/card_camera/fonts/` and use `font(36, 600, "MyFont")`.

## Show it in Apple Home

Cameras work best as their own HomeKit accessory. No `stream_source` is needed:
the camera provides it.

```yaml
homekit:
  - name: Heating Feed
    port: 21070
    mode: accessory
    filter:
      include_entities:
        - camera.heating_feed
    entity_config:
      camera.heating_feed:
        video_codec: libx264
        max_fps: 2
        max_width: 1280
        max_height: 720
        support_audio: false
```

## Tips

- **Tile vs. live view:** the Home tab refreshes a camera tile about every 10 seconds,
  which suits sensors. The live view plays at the camera's frame rate.
- **Resolution:** 1280×720 is sharp on iPhone and iPad; use 1920×1080 for an Apple TV
  on a large screen, and set `max_width` / `max_height` in HomeKit to match.
- **Frame rate:** 0.2 fps for sensors, 1 fps for moving content such as a radar.
  `max_fps: 2` in HomeKit is enough.
- **Card design:** use large text and keep content clear of the tile's rounded corners
  and of the labels Apple TV shows at the bottom.
- **More feeds:** add one Card Camera per card and give each its own HomeKit
  accessory and port.

## How heavy is a card?

- **Load** sensor: % of one CPU core spent drawing over the last 10 minutes, rated
  *very light* (< 0.5 %), *light* (< 2 %), *moderate* (< 10 %) or *heavy*.
- **Benchmark** button (on the camera's device page): draws the card 20 times at every
  resolution and reports drawing time, frame size, worst-case load and Home
  Assistant's CPU use as a notification.

### Reference: Synology DS220+

Home Assistant OS in a virtual machine on a Synology DS220+ (Intel Celeron J4025,
6 GB RAM). Median drawing time per frame, frame size, and the load if every frame
changed (worst case):

| Card (frame rate) | 640×360 | 1280×720 | 1920×1080 |
|---|---|---|---|
| Example, four entities (0.2 fps) | 41 ms · 28 KB · 0.8 % | 99 ms · 67 KB · 2.0 % | 196 ms · 117 KB · 3.9 % |
| Heating rooms, 5 rooms (0.2 fps) | 34 ms · 33 KB · 0.7 % | 51 ms · 83 KB · 1.0 % | 81 ms · 151 KB · 1.6 % |
| Flight radar (1 fps) | 24 ms · 23 KB · 2.4 % | 77 ms · 66 KB · 7.7 % | 165 ms · 122 KB · 16.5 % |

Sensor cards only draw when a value changes, so their real load is far lower: the
heating card above averages about 0.05 % of one core.
