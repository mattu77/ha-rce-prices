"""Fetches RCE from the PSE API and RCEm from the PSE web page."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import logging
import time
from zoneinfo import ZoneInfo

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import rce, rcem
from .const import DOMAIN, TIMEZONE

_LOGGER = logging.getLogger(__name__)
UPDATE_INTERVAL = timedelta(minutes=30)
TOMORROW_FROM_HOUR = 13  # PSE publishes the next day around 14:00
RCEM_INTERVAL_S = 6 * 3600
KEEP_DAYS = 40
TIMEOUT = aiohttp.ClientTimeout(total=30)


@dataclass
class RceData:
    days: dict[date, dict[datetime, float]] = field(default_factory=dict)
    rcem: list[rcem.Rcem] = field(default_factory=list)


class RceCoordinator(DataUpdateCoordinator[RceData]):
    """RCE every 30 minutes (today, tomorrow once published, the rest of the month); RCEm every 6 hours."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry, update_interval=UPDATE_INTERVAL)
        self.tz = ZoneInfo(TIMEZONE)
        self._data = RceData()
        self._rcem_at = 0.0

    async def _fetch_day(self, session: aiohttp.ClientSession, day: date) -> dict[datetime, float]:
        async with session.get(rce.API_URL, params=rce.day_query(day), timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            return rce.parse(await resp.json(content_type=None))

    async def _fetch_rcem(self, session: aiohttp.ClientSession) -> list[rcem.Rcem]:
        async with session.get(rcem.RCEM_URL, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            return rcem.parse(await resp.text())

    async def _async_update_data(self) -> RceData:
        session = async_get_clientsession(self.hass)
        now = dt_util.now(self.tz)
        today = now.date()
        days = self._data.days
        wanted = [today]
        if now.hour >= TOMORROW_FROM_HOUR:
            wanted.append(today + timedelta(days=1))
        wanted += [today.replace(day=d) for d in range(today.day - 1, 0, -1)]  # for the month average
        errors = []
        for day in wanted:
            if rce.complete(days.get(day, {})):
                continue
            try:
                quarters = await self._fetch_day(session, day)
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                errors.append(f"{day}: {err}")
                continue
            if quarters:
                days[day] = quarters
        for day in [d for d in days if d < today - timedelta(days=KEEP_DAYS)]:
            del days[day]

        if time.monotonic() - self._rcem_at > RCEM_INTERVAL_S or not self._data.rcem:
            try:
                months = await self._fetch_rcem(session)
            except (aiohttp.ClientError, TimeoutError, UnicodeDecodeError) as err:
                errors.append(f"RCEm: {err}")
            else:
                if months:
                    self._data.rcem = months
                    self._rcem_at = time.monotonic()
                else:
                    errors.append("RCEm: no prices found on the page")

        if errors:
            if not days.get(today) and not self._data.rcem:
                raise UpdateFailed(f"PSE prices not available ({'; '.join(errors)})")
            _LOGGER.debug("Some prices not fetched: %s", errors)
        return RceData(days=dict(days), rcem=list(self._data.rcem))

    def quarters(self) -> dict[datetime, float]:
        merged: dict[datetime, float] = {}
        for q in (self.data.days if self.data else {}).values():
            merged.update(q)
        return merged

    def local_day_bounds(self, offset: int) -> tuple[datetime, datetime]:
        midnight = dt_util.now(self.tz).replace(hour=0, minute=0, second=0, microsecond=0)
        start = midnight + timedelta(days=offset)  # wall-clock arithmetic: local midnights
        return start, start + timedelta(days=1)
