"""Config and options flow: tariff group, connection and net-billing settings."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_BILLING_MONTHS,
    CONF_CAPACITY_BAND,
    CONF_CLAMP_NEGATIVE,
    CONF_COEFFICIENT,
    CONF_ENERGY_S1,
    CONF_ENERGY_S2,
    CONF_GROUP,
    CONF_NB_MODE,
    CONF_PHASES,
    CONF_PROSUMER,
    CONF_WINTER_TIME,
    DEFAULTS,
    DOMAIN,
)
from .rce import MODES
from .tariff import CAPACITY_BANDS, GROUPS


def _select(options, key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=list(options), mode=selector.SelectSelectorMode.DROPDOWN, translation_key=key
        )
    )


def _price() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(min=0, max=5, step="any", mode=selector.NumberSelectorMode.BOX,
                                      unit_of_measurement="PLN/kWh")
    )


def _schema(values: dict[str, Any]) -> vol.Schema:
    v = {**DEFAULTS, **values}
    return vol.Schema(
        {
            vol.Required(CONF_GROUP, default=v[CONF_GROUP]): _select(GROUPS, CONF_GROUP),
            vol.Required(CONF_PHASES, default=v[CONF_PHASES]): _select(("1", "3"), CONF_PHASES),
            vol.Required(CONF_BILLING_MONTHS, default=v[CONF_BILLING_MONTHS]): _select(("1", "2", "6"), CONF_BILLING_MONTHS),
            vol.Required(CONF_CAPACITY_BAND, default=v[CONF_CAPACITY_BAND]): _select(CAPACITY_BANDS, CONF_CAPACITY_BAND),
            vol.Required(CONF_PROSUMER, default=v[CONF_PROSUMER]): selector.BooleanSelector(),
            vol.Required(CONF_WINTER_TIME, default=v[CONF_WINTER_TIME]): selector.BooleanSelector(),
            vol.Required(CONF_NB_MODE, default=v[CONF_NB_MODE]): _select(MODES, CONF_NB_MODE),
            vol.Required(CONF_COEFFICIENT, default=v[CONF_COEFFICIENT]): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=3, step=0.01, mode=selector.NumberSelectorMode.BOX)
            ),
            vol.Required(CONF_CLAMP_NEGATIVE, default=v[CONF_CLAMP_NEGATIVE]): selector.BooleanSelector(),
            vol.Optional(CONF_ENERGY_S1, default=v[CONF_ENERGY_S1]): _price(),
            vol.Optional(CONF_ENERGY_S2, default=v[CONF_ENERGY_S2]): _price(),
        }
    )


class PgeTariffConfigFlow(ConfigFlow, domain=DOMAIN):
    """One entry per metering point (several entries can compare tariff groups)."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return PgeTariffOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=f"PGE {user_input[CONF_GROUP]}", data={}, options=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema({}))


class PgeTariffOptionsFlow(OptionsFlow):
    """Change any setting; the entry reloads."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(step_id="init", data_schema=_schema(dict(self.config_entry.options)))
