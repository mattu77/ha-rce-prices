"""Fetches RCE from PSE and computes the current tariff and net-billing values."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
from zoneinfo import ZoneInfo

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import rce, tariff as tf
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
    TIMEZONE,
)

_LOGGER = logging.getLogger(__name__)
UPDATE_INTERVAL = timedelta(minutes=30)
TOMORROW_FROM_HOUR = 13  # PSE publishes the next day around 14:00
KEEP_DAYS = 40


@dataclass
class Snapshot:
    """Everything the sensors show, for one moment."""

    group: str
    zone: str
    next_change: datetime | None
    next_zone: str | None
    prices: tf.Prices
    fixed: dict[str, float]
    tariff: tf.TariffData
    tariff_outdated: bool
    rce_now: float | None  # zł/MWh, current quarter-hour
    settlement_rce: float | None  # zł/MWh used for the deposit
    feed_in: float | None  # zł/kWh credited to the deposit
    monthly_rce: float | None
    feed_in_today: list[dict]
    feed_in_tomorrow: list[dict]


class PgeTariffCoordinator(DataUpdateCoordinator[dict[date, dict[datetime, float]]]):
    """Data = RCE quarter-hours per business day; `snapshot()` derives the rest."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry, update_interval=UPDATE_INTERVAL)
        self.tz = ZoneInfo(TIMEZONE)
        self.opts = {**DEFAULTS, **entry.options}
        self._days: dict[date, dict[datetime, float]] = {}
        self._warned_outdated = False

    # --- fetching ------------------------------------------------------------------

    async def _fetch_day(self, session: aiohttp.ClientSession, day: date) -> dict[datetime, float]:
        async with session.get(rce.API_URL, params=rce.day_query(day), timeout=aiohttp.ClientTimeout(total=30)) as resp:
            resp.raise_for_status()
            return rce.parse(await resp.json(content_type=None))

    async def _async_update_data(self) -> dict[date, dict[datetime, float]]:
        session = async_get_clientsession(self.hass)
        now = dt_util.now(self.tz)
        today = now.date()
        wanted = [today]
        if now.hour >= TOMORROW_FROM_HOUR:
            wanted.append(today + timedelta(days=1))
        if self.opts[CONF_NB_MODE] == rce.MODE_MONTHLY:
            wanted += [today.replace(day=d) for d in range(1, today.day)]
        errors = []
        for day in wanted:
            if rce.complete(self._days.get(day, {})):
                continue
            try:
                quarters = await self._fetch_day(session, day)
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                errors.append(f"{day}: {err}")
                continue
            if quarters:
                self._days[day] = quarters
        for day in [d for d in self._days if d < today - timedelta(days=KEEP_DAYS)]:
            del self._days[day]
        if errors:
            if not self._days.get(today):
                raise UpdateFailed(f"PSE RCE not available ({'; '.join(errors)})")
            _LOGGER.debug("Some RCE days not fetched: %s", errors)
        return dict(self._days)

    # --- derived values ----------------------------------------------------------------

    def _all_quarters(self) -> dict[datetime, float]:
        merged: dict[datetime, float] = {}
        for quarters in (self.data or {}).values():
            merged.update(quarters)
        return merged

    def snapshot(self, moment: datetime | None = None) -> Snapshot:
        o = self.opts
        moment = moment or dt_util.utcnow()
        local = moment.astimezone(self.tz)
        group = o[CONF_GROUP]
        winter = o[CONF_WINTER_TIME]

        tariff, outdated = tf.tariff_for(local.date())
        if outdated and not self._warned_outdated:
            self._warned_outdated = True
            _LOGGER.warning(
                "The built-in PGE tariff ended on %s; prices shown are the last known ones. "
                "Update the integration when the new tariff is published", tariff.valid_until
            )
        zone = tf.zone_at(group, tf.zone_clock(moment, winter, self.tz))
        change = tf.next_zone_change(group, moment, winter, self.tz)
        override = {k: v for k, v in (("S1", o[CONF_ENERGY_S1]), ("S2", o[CONF_ENERGY_S2])) if v}
        prices = tf.prices(tariff, group, zone, override)
        fixed = tf.fixed_monthly(tariff, group, int(o[CONF_PHASES]), int(o[CONF_BILLING_MONTHS]),
                                 o[CONF_PROSUMER], o[CONF_CAPACITY_BAND])

        quarters = self._all_quarters()
        mode = o[CONF_NB_MODE]
        coefficient = float(o[CONF_COEFFICIENT])
        clamp = o[CONF_CLAMP_NEGATIVE]
        monthly = rce.month_average(self.data or {}, local.year, local.month) if mode == rce.MODE_MONTHLY else None
        settlement = rce.settlement_price(quarters, moment, mode, monthly)

        midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow = midnight + timedelta(days=1)  # wall-clock arithmetic: local midnights
        after = tomorrow + timedelta(days=1)
        return Snapshot(
            group=group,
            zone=zone,
            next_change=change[0].astimezone(self.tz) if change else None,
            next_zone=change[1] if change else None,
            prices=prices,
            fixed=fixed,
            tariff=tariff,
            tariff_outdated=outdated,
            rce_now=quarters.get(rce.quarter_start(moment)),
            settlement_rce=settlement,
            feed_in=rce.deposit_value(settlement, coefficient, clamp),
            monthly_rce=monthly,
            feed_in_today=rce.schedule(quarters, midnight, tomorrow, mode, coefficient, clamp, monthly),
            feed_in_tomorrow=rce.schedule(quarters, tomorrow, after, mode, coefficient, clamp, monthly)
            if mode != rce.MODE_MONTHLY else [],
        )
