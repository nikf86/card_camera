"""Config flow: pick a card, then its entities, size and frame rate."""

from __future__ import annotations

import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import issue_registry as ir, selector
from homeassistant.util import slugify

from .card import Card
from .const import (
    CARDS_FOLDER,
    CONF_CARD,
    CONF_ENTITIES,
    CONF_FPS,
    CONF_RESOLUTION,
    CONF_TOKEN,
    DEFAULT_RESOLUTION,
    DOMAIN,
    FPS_OPTIONS,
    MAX_PIXELS_PER_SECOND,
    RESOLUTIONS,
)
from .loader import async_cards


def _fps_default(card: type[Card]) -> str:
    return min(FPS_OPTIONS, key=lambda v: abs(float(v) - card.default_fps))


def _settings_schema(card: type[Card], d: dict[str, Any]) -> vol.Schema:
    fields: dict[Any, Any] = {}
    lo, hi = card.entities_needed
    if hi:
        fields[vol.Required(CONF_ENTITIES, default=d.get(CONF_ENTITIES, []))] = selector.EntitySelector(
            selector.EntitySelectorConfig(multiple=True)
        )
    fields[vol.Required(CONF_RESOLUTION, default=d.get(CONF_RESOLUTION, DEFAULT_RESOLUTION))] = selector.SelectSelector(
        selector.SelectSelectorConfig(options=RESOLUTIONS, translation_key=CONF_RESOLUTION,
                                      mode=selector.SelectSelectorMode.DROPDOWN)
    )
    fields[vol.Required(CONF_FPS, default=d.get(CONF_FPS, _fps_default(card)))] = selector.SelectSelector(
        selector.SelectSelectorConfig(options=FPS_OPTIONS, translation_key=CONF_FPS,
                                      mode=selector.SelectSelectorMode.DROPDOWN)
    )
    return vol.Schema(fields)


def _errors(card: type[Card], user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    lo, hi = card.entities_needed
    if hi and not lo <= len(user_input.get(CONF_ENTITIES, [])) <= hi:
        errors[CONF_ENTITIES] = "entity_count"
    w, h = (int(v) for v in user_input[CONF_RESOLUTION].split("x"))
    if w * h * float(user_input[CONF_FPS]) > MAX_PIXELS_PER_SECOND:
        errors[CONF_FPS] = "too_heavy"
    return errors


def _placeholders(card: type[Card]) -> dict[str, str]:
    lo, hi = card.entities_needed
    count = "" if not hi else (f"{hi}" if lo == hi else f"{lo}–{hi}")
    return {"card": card.title, "about": card.description or card.title, "count": count or "0"}


class CardCameraConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a card camera."""

    VERSION = 1

    def __init__(self) -> None:
        self._name = ""
        self._card_key = ""
        self._cards: dict[str, type[Card]] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._cards = await async_cards(self.hass)
        if user_input is not None:
            self._name = user_input[CONF_NAME].strip() or "Card Camera"
            self._card_key = user_input[CONF_CARD]
            return await self.async_step_settings()
        if not self._cards:
            return self.async_abort(reason="no_cards", description_placeholders={"folder": f"/config/{CARDS_FOLDER}/"})
        options = [selector.SelectOptionDict(value=k, label=c.title) for k, c in self._cards.items()]
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_NAME, default="Card Camera"): selector.TextSelector(),
                vol.Required(CONF_CARD, default=next(iter(self._cards))): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.LIST)
                ),
            }),
            description_placeholders={"folder": f"/config/{CARDS_FOLDER}/"},
        )

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        card = self._cards[self._card_key]
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _errors(card, user_input)
            if not errors:
                return self.async_create_entry(
                    title=self._name,
                    data={CONF_CARD: self._card_key, CONF_TOKEN: secrets.token_urlsafe(24), **user_input},
                )
        return self.async_show_form(step_id="settings", data_schema=_settings_schema(card, user_input or {}),
                                    errors=errors, description_placeholders=_placeholders(card))

    async def async_step_import(self, data: dict[str, Any]) -> ConfigFlowResult:
        """A camera from YAML: create it, or update it when the YAML changed."""
        name = data[CONF_NAME]
        issue_id = f"yaml_{slugify(name)}"
        cards = await async_cards(self.hass)
        card = cards.get(data[CONF_CARD])
        settings = {
            CONF_ENTITIES: list(data.get(CONF_ENTITIES) or []),
            CONF_RESOLUTION: data[CONF_RESOLUTION],
            CONF_FPS: data.get(CONF_FPS) or (_fps_default(card) if card else "0.2"),
        }
        problem = None
        if card is None:
            problem = f"card '{data[CONF_CARD]}' not found in /config/{CARDS_FOLDER}/"
        elif errors := _errors(card, settings):
            problem = {
                "entity_count": f"this card needs {_placeholders(card)['count']} entities",
                "too_heavy": "too heavy: at 1920x1080 use at most 2 frames per second",
            }[next(iter(errors.values()))]
        if problem:
            ir.async_create_issue(
                self.hass, DOMAIN, issue_id, is_fixable=False, is_persistent=False,
                severity=ir.IssueSeverity.ERROR, translation_key="yaml_error",
                translation_placeholders={"name": name, "error": problem},
            )
            return self.async_abort(reason="yaml_error")
        ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        await self.async_set_unique_id(issue_id)
        entry = self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, issue_id)
        if entry is not None:
            new = {**entry.data, CONF_CARD: data[CONF_CARD], **settings}
            if new != dict(entry.data) or entry.options or entry.title != name:
                self.hass.config_entries.async_update_entry(entry, data=new, options={}, title=name)
            return self.async_abort(reason="already_configured")
        return self.async_create_entry(
            title=name,
            data={CONF_CARD: data[CONF_CARD], CONF_TOKEN: secrets.token_urlsafe(24), **settings},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CardCameraOptionsFlow()


class CardCameraOptionsFlow(OptionsFlow):
    """Change entities, size or frame rate of an existing card camera."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self.config_entry.source == SOURCE_IMPORT:
            return self.async_abort(reason="yaml_managed")
        cards = await async_cards(self.hass)
        key = self.config_entry.data[CONF_CARD]
        if key not in cards:
            return self.async_abort(reason="card_missing", description_placeholders={"card": key})
        card = cards[key]
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _errors(card, user_input)
            if not errors:
                return self.async_create_entry(data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_settings_schema(card, user_input or current),
                                    errors=errors, description_placeholders=_placeholders(card))
