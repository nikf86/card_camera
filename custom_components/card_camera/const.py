"""Constants for Card Camera."""

from typing import Final

DOMAIN: Final = "card_camera"
NAME: Final = "Card Camera"

# Your own cards: one .py file per card in <config>/card_camera/
CARDS_FOLDER: Final = "card_camera"

CONF_CARD: Final = "card"
CONF_ENTITIES: Final = "entities"
CONF_RESOLUTION: Final = "resolution"
CONF_FPS: Final = "fps"
CONF_TOKEN: Final = "token"

# 16:9 sizes up to 1920x1080, Apple's highest recommended camera resolution.
RESOLUTIONS: Final = ["640x360", "1280x720", "1920x1080"]
DEFAULT_RESOLUTION: Final = "1280x720"

# Frames per second: 0.1-0.5 for sensors, 1-5 for moving content.
FPS_OPTIONS: Final = ["0.1", "0.2", "0.5", "1", "2", "5"]

# Pixels per second the live view may ask ffmpeg to encode: keeps small
# servers (2-core NAS, Raspberry Pi) comfortable. 1920x1080 at 2 fps and
# 1280x720 at 5 fps fit; 1920x1080 at 5 fps does not.
MAX_PIXELS_PER_SECOND: Final = 4_700_000

JPEG_QUALITY: Final = 85

# Load rating (% of one CPU core spent drawing over the last 10 minutes)
LOAD_WINDOW: Final = 600
RATINGS: Final = ((0.5, "very light"), (2.0, "light"), (10.0, "moderate"), (float("inf"), "heavy"))
