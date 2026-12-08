"""Sensors: RCE for the current quarter-hour and hour, RCEm for the month."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import rce
from .const import DOMAIN
from .coordinator import RceCoordinator

UNIT = "PLN/kWh"


def _kwh(mwh: float | None) -> float | None:
    return None if mwh is None else round(mwh / 1000, 5)


def _quarter(c: RceCoordinator) -> tuple[float | None, dict]:
    now = dt_util.utcnow()
    prices = c.quarters()
    start = rce.quarter_start(now)
    mwh = prices.get(start)
    return _kwh(mwh), {
        "price_mwh": mwh,
        "start": start.astimezone(c.tz).isoformat(),
        "end": (start + rce.QUARTER).astimezone(c.tz).isoformat(),
        "today": rce.schedule(prices, *c.local_day_bounds(0), hourly=False),
        "tomorrow": rce.schedule(prices, *c.local_day_bounds(1), hourly=False),
    }


def _hour(c: RceCoordinator) -> tuple[float | None, dict]:
    now = dt_util.utcnow()
    prices = c.quarters()
    mwh = rce.hour_average(prices, now)
    start = rce.hour_start(now)
    return _kwh(mwh), {
        "price_mwh": None if mwh is None else round(mwh, 2),
        "start": start.astimezone(c.tz).isoformat(),
        "end": (start + rce.HOUR).astimezone(c.tz).isoformat(),
        "today": rce.schedule(prices, *c.local_day_bounds(0), hourly=True),
        "tomorrow": rce.schedule(prices, *c.local_day_bounds(1), hourly=True),
    }


def _rcem(c: RceCoordinator) -> tuple[float | None, dict]:
    months = c.data.rcem if c.data else []
    if not months:
        return None, {}
    last = months[-1]
    return _kwh(last.price), {
        "month": last.key,
        "price_mwh": last.price,
        "published": last.published.isoformat() if last.published else None,
        "corrected": last.corrected,
        "original_price_mwh": last.original_price,
        "last_12_months": {m.key: m.price for m in months[-12:]},
    }


def _month_average(c: RceCoordinator) -> tuple[float | None, dict]:
    now = dt_util.now(c.tz)
    past = {d: q for d, q in (c.data.days if c.data else {}).items() if d <= now.date()}
    mwh, days = rce.month_average(past, now.year, now.month)
    return _kwh(mwh), {
        "month": f"{now.year}-{now.month:02d}",
        "price_mwh": None if mwh is None else round(mwh, 2),
        "days": days,
    }


@dataclass(frozen=True, kw_only=True)
class RceSensorDescription(SensorEntityDescription):
    compute: Callable[[RceCoordinator], tuple[float | None, dict[str, Any]]]


SENSORS = (
    RceSensorDescription(key="rce_15min", translation_key="rce_15min", compute=_quarter),
    RceSensorDescription(key="rce_hour", translation_key="rce_hour", compute=_hour),
    RceSensorDescription(key="rcem", translation_key="rcem", compute=_rcem),
    RceSensorDescription(key="rce_month_average", translation_key="rce_month_average", compute=_month_average),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    coordinator: RceCoordinator = entry.runtime_data
    add(RceSensor(coordinator, d) for d in SENSORS)


class RceSensor(CoordinatorEntity[RceCoordinator], SensorEntity):
    """Recomputed on every fetch and every quarter-hour."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = UNIT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 4
    entity_description: RceSensorDescription

    def __init__(self, coordinator: RceCoordinator, description: RceSensorDescription) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="PSE",
            model="Rynkowa cena energii",
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )
        self._value: float | None = None
        self._attrs: dict[str, Any] = {}

    def _refresh(self) -> None:
        self._value, self._attrs = self.entity_description.compute(self.coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._refresh()

    def _handle_coordinator_update(self) -> None:
        self._refresh()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        return super().available and self._value is not None

    @property
    def native_value(self) -> float | None:
        return self._value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs
