"""Find cards: one .py file per card in <config>/card_camera/."""

from __future__ import annotations

import importlib.util
import inspect
import logging
from pathlib import Path
import sys
import traceback

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .card import Card
from .const import CARDS_FOLDER, DOMAIN

_LOGGER = logging.getLogger(__name__)

def cards_folder(config_dir: str) -> Path:
    return Path(config_dir) / CARDS_FOLDER


def _ensure_folder(folder: Path) -> None:
    folder.mkdir(exist_ok=True)
    (folder / "fonts").mkdir(exist_ok=True)


def _load_file(path: Path) -> type[Card] | None:
    """Import one card file fresh (so edits apply on the next reload)."""
    name = f"card_camera_user.{path.stem}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    card = getattr(module, "CARD", None)
    if card is None:
        card = next((c for _, c in inspect.getmembers(module, inspect.isclass)
                     if issubclass(c, Card) and c is not Card and c.__module__ == name), None)
    return card if inspect.isclass(card) and issubclass(card, Card) else None


def _describe(err: Exception, path: Path) -> str:
    """'line 12: NameError: name 'x' is not defined' (the line inside the card file)."""
    line = None
    if isinstance(err, SyntaxError) and err.filename == str(path):
        line = err.lineno
    else:
        for frame in traceback.extract_tb(err.__traceback__):
            if frame.filename == str(path):
                line = frame.lineno
    text = f"{type(err).__name__}: {err}"
    return f"line {line}: {text}" if line else text


def scan_cards(config_dir: str) -> tuple[dict[str, type[Card]], dict[str, str]]:
    """Cards by file name, and errors by file name (blocking: run in the executor)."""
    folder = cards_folder(config_dir)
    _ensure_folder(folder)
    cards: dict[str, type[Card]] = {}
    errors: dict[str, str] = {}
    for path in sorted(folder.glob("*.py")):
        if path.stem.startswith("_"):
            continue
        try:
            if (card := _load_file(path)) is not None:
                cards[path.stem] = card
            else:
                errors[path.stem] = "no card found: define a Card subclass and set CARD = YourCard"
        except Exception as err:  # noqa: BLE001 - a broken card file must not break the others
            errors[path.stem] = _describe(err, path)
            _LOGGER.error("Card file %s: %s", path, errors[path.stem])
    return cards, errors


@callback
def _async_update_issues(hass: HomeAssistant, cards: dict[str, type[Card]], errors: dict[str, str]) -> None:
    """One Repairs entry per broken card file; cleared once the file loads again."""
    folder = f"/config/{CARDS_FOLDER}"
    for stem, text in errors.items():
        ir.async_create_issue(
            hass, DOMAIN, f"card_error_{stem}", is_fixable=False, is_persistent=False,
            severity=ir.IssueSeverity.ERROR, translation_key="card_error",
            translation_placeholders={"file": f"{folder}/{stem}.py", "error": text},
        )
    registry = ir.async_get(hass)
    for (domain, issue_id) in list(registry.issues):
        if domain == DOMAIN and issue_id.startswith("card_error_") and issue_id[11:] not in errors:
            ir.async_delete_issue(hass, DOMAIN, issue_id)


async def async_cards(hass: HomeAssistant) -> dict[str, type[Card]]:
    cards, errors = await hass.async_add_executor_job(scan_cards, hass.config.config_dir)
    _async_update_issues(hass, cards, errors)
    return cards
