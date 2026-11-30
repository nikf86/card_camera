# Card Camera

**Home Assistant cards as live camera feeds in Apple Home.**

<p>
  <img src="docs/phone_flight_radar.png" alt="Flight radar card in the Home app" width="45%">
  <img src="docs/phone_heating_rooms.png" alt="Heating rooms card in the Home app" width="45%">
</p>

The Home app can't show Home Assistant dashboards, but it can show cameras. Card
Camera draws a **card** – a small Python file that lays out your entities – as a
camera picture, and HomeKit Bridge passes that camera to Apple Home. Your sensors
then appear as a camera tile on iPhone, iPad, Mac, Apple TV and Apple HomeView.

No browser and no add-on: frames are drawn only when a value changes, so a tile
costs almost nothing.

- 640×360, 1280×720 or 1920×1080 (16:9, up to Apple's recommended maximum)
- 0.1–5 frames per second, limited so small servers never struggle
- A **Load** sensor and a **Benchmark** button per camera show how heavy a card is

## Install

HACS → ⋮ → **Custom repositories** → add this repository's URL as type
*Integration* → install **Card Camera** → restart Home Assistant.

## Example: four sensors in Apple Home

<img src="docs/phone_four_tiles_v2.png" alt="Four sensor tiles as a camera in the Home app" width="45%">

**1. The card** – save as `/config/card_camera/four_tiles.py` and put your own entity
IDs in `TILES` (name, entity, icon: `thermometer`, `drop`, `flash` or `sun`):

```python
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from custom_components.card_camera.card import Card, fit_text, font

TILES = [
    ("Sensor 1", "sensor.sensor_1", "thermometer"),
    ("Sensor 2", "sensor.sensor_2", "drop"),
    ("Sensor 3", "sensor.sensor_3", "flash"),
    ("Sensor 4", "sensor.sensor_4", "sun"),
]

ORANGE = (255, 159, 10)
WHITE = (255, 255, 255)


class FourTilesCard(Card):
    title = "Four tiles"
    description = "Four sensors as Home-app style tiles."
    default_fps = 0.2

    @property
    def watched(self) -> list[str]:
        return [entity for _, entity, _ in TILES]

    def collect(self) -> list[tuple[str, str, str]]:
        rows = []
        for name, entity, icon in TILES:
            st = self.hass.states.get(entity)
            if st is None or st.state in ("unavailable", "unknown"):
                value = "–"
            else:
                unit = st.attributes.get("unit_of_measurement") or ""
                value = f"{st.state} {unit}".strip()
            rows.append((name, value, icon))
        return rows

    def draw(self, rows: list[tuple[str, str, str]]) -> Image.Image:
        s = self.scale
        img = _background(self.width, self.height)
        d = ImageDraw.Draw(img, "RGBA")
        pad_x, pad_y, gap = 72 * s, 56 * s, 28 * s
        tw = (self.width - 2 * pad_x - gap) / 2
        th = (self.height - 2 * pad_y - gap) / 2
        f_name, f_value = font(34 * s), font(72 * s, 600)
        for i, (name, value, icon) in enumerate(rows[:4]):
            x0 = pad_x + (i % 2) * (tw + gap)
            y0 = pad_y + (i // 2) * (th + gap)
            d.rounded_rectangle((x0, y0, x0 + tw, y0 + th), radius=36 * s, fill=(255, 255, 255, 36))
            cx, cy, r = x0 + 40 * s + 48 * s, y0 + th / 2, 48 * s
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=ORANGE)
            _icon(d, icon, cx, cy, 25 * s)
            tx = cx + r + 32 * s
            width = x0 + tw - 40 * s - tx
            d.text((tx, cy - 32 * s), fit_text(d, name, f_name, width), font=f_name, fill=(255, 255, 255, 179), anchor="ls")
            d.text((tx, cy + 50 * s), fit_text(d, value, f_value, width), font=f_value, fill=WHITE, anchor="ls")
        return img


def _icon(d: ImageDraw.ImageDraw, kind: str, cx: float, cy: float, u: float) -> None:
    if kind == "thermometer":
        d.rounded_rectangle((cx - 0.22 * u, cy - 0.95 * u, cx + 0.22 * u, cy + 0.3 * u), radius=0.22 * u, fill=WHITE)
        d.ellipse((cx - 0.42 * u, cy + 0.05 * u, cx + 0.42 * u, cy + 0.89 * u), fill=WHITE)
    elif kind == "drop":
        d.ellipse((cx - 0.6 * u, cy - 0.1 * u, cx + 0.6 * u, cy + 1.1 * u), fill=WHITE)
        d.polygon([(cx, cy - 1.0 * u), (cx - 0.55 * u, cy + 0.25 * u), (cx + 0.55 * u, cy + 0.25 * u)], fill=WHITE)
    elif kind == "flash":
        d.polygon([(cx + 0.15 * u, cy - 1.0 * u), (cx - 0.55 * u, cy + 0.15 * u), (cx - 0.05 * u, cy + 0.15 * u),
                   (cx - 0.2 * u, cy + 1.0 * u), (cx + 0.55 * u, cy - 0.2 * u), (cx + 0.05 * u, cy - 0.2 * u)], fill=WHITE)
    elif kind == "sun":
        d.ellipse((cx - 0.38 * u, cy - 0.38 * u, cx + 0.38 * u, cy + 0.38 * u), fill=WHITE)
        for k in range(8):
            a = math.radians(k * 45)
            d.line((cx + math.cos(a) * 0.62 * u, cy + math.sin(a) * 0.62 * u,
                    cx + math.cos(a) * 0.95 * u, cy + math.sin(a) * 0.95 * u), fill=WHITE, width=max(2, round(0.16 * u)))


_BG: dict[tuple[int, int], Image.Image] = {}


def _background(w: int, h: int) -> Image.Image:
    if (w, h) not in _BG:
        a = math.radians(160)
        dx, dy = math.sin(a), -math.cos(a)
        half = abs(w / 2 * dx) + abs(h / 2 * dy)
        sw, sh = 128, 72
        small = Image.new("RGB", (sw, sh))
        px = []
        for y in range(sh):
            for x in range(sw):
                t = (((x + 0.5) / sw - 0.5) * w * dx + ((y + 0.5) / sh - 0.5) * h * dy) / (2 * half) + 0.5
                t = min(max(t, 0), 1)
                px.append(tuple(round(c0 + (c1 - c0) * t) for c0, c1 in zip((44, 62, 80), (27, 38, 49))))
        small.putdata(px)
        _BG[(w, h)] = small.resize((w, h), Image.Resampling.BILINEAR)
    return _BG[(w, h)].copy()


CARD = FourTilesCard
```

**2. The package** – save as `/config/packages/apple_home_feed.yaml`. It creates the
camera (`camera.apple_home_feed`) and gives it its own HomeKit accessory; no
`stream_source` is needed, the camera provides it:

```yaml
card_camera:
  - name: Apple Home Feed
    card: four_tiles
    resolution: 1280x720
    fps: 0.2

homekit:
  - name: Apple Home Feed
    port: 21070
    mode: accessory
    filter:
      include_entities:
        - camera.apple_home_feed
    entity_config:
      camera.apple_home_feed:
        name: Sensors
        video_codec: libx264
        max_fps: 2
        max_width: 1280
        max_height: 720
        support_audio: false
```

Packages must be enabled once in `configuration.yaml`:

```yaml
homeassistant:
  packages: !include_dir_named packages
```

Already have a `homekit:` setup in `configuration.yaml` or another file? Keep it:
Home Assistant merges this package's accessory with it. Each accessory needs its own
port. A camera from YAML is updated from the package on every restart; cameras can
also be added in the UI (**Settings → Devices & services → Add integration →
Card Camera**) instead of the `card_camera:` block.

**3. Pair** – restart Home Assistant, then in the Home app tap **+ → Add Accessory** and
enter the code from the **HomeKit Pairing** notification in Home Assistant.

To make your own card, feed this example to an AI tool along with your entity names
and describe the card you want. After editing a card file, reload its camera
(**Card Camera → ⋮ → Reload**); a card with an error shows up under
**Settings → Repairs** with the file and line.

Text uses the bundled Inter font (SIL OFL 1.1): `font(size, weight)`. For your own
font put `MyFont.ttf` in `/config/card_camera/fonts/` and use `font(36, 600, "MyFont")`.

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
| Four tiles example (0.2 fps) | 18 ms · 18 KB · 0.4 % | 42 ms · 42 KB · 0.8 % | 78 ms · 76 KB · 1.6 % |
| Heating rooms, 5 rooms (0.2 fps) | 34 ms · 33 KB · 0.7 % | 51 ms · 83 KB · 1.0 % | 81 ms · 151 KB · 1.6 % |
| Flight radar (1 fps) | 24 ms · 23 KB · 2.4 % | 77 ms · 66 KB · 7.7 % | 165 ms · 122 KB · 16.5 % |

Sensor cards only draw when a value changes, so their real load is far lower: the
heating card above averages about 0.05 % of one core.
