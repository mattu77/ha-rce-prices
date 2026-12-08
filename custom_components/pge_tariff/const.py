"""Constants for the PGE tariff integration."""
from __future__ import annotations

DOMAIN = "pge_tariff"
MANUFACTURER = "PGE"

CONF_GROUP = "group"
CONF_PHASES = "phases"
CONF_BILLING_MONTHS = "billing_months"
CONF_CAPACITY_BAND = "capacity_band"
CONF_PROSUMER = "prosumer"
CONF_WINTER_TIME = "winter_time_zones"
CONF_NB_MODE = "net_billing_mode"
CONF_COEFFICIENT = "deposit_coefficient"
CONF_CLAMP_NEGATIVE = "clamp_negative"
CONF_ENERGY_S1 = "energy_price_s1"
CONF_ENERGY_S2 = "energy_price_s2"

DEFAULTS = {
    CONF_GROUP: "G12",
    CONF_PHASES: "3",
    CONF_BILLING_MONTHS: "2",
    CONF_CAPACITY_BAND: "above_2800",
    CONF_PROSUMER: True,
    CONF_WINTER_TIME: True,
    CONF_NB_MODE: "hourly",
    CONF_COEFFICIENT: 1.23,
    CONF_CLAMP_NEGATIVE: True,
    CONF_ENERGY_S1: 0.0,
    CONF_ENERGY_S2: 0.0,
}

TIMEZONE = "Europe/Warsaw"
