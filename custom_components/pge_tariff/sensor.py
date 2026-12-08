"""Sensors: tariff zone, energy / distribution / total prices, net-billing value."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_COEFFICIENT, CONF_NB_MODE, DOMAIN, MANUFACTURER
from .coordinator import PgeTariffCoordinator, Snapshot
from .tariff import VAT, ZONE_NAMES

PRICE_UNIT = "PLN/kWh"


def _r(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(value, digits)


def _tariff_attrs(s: Snapshot) -> dict[str, Any]:
    p = s.prices
    return {
        "group": s.group,
        "zone": s.zone,
        "energy": _r(p.energy),
        "excise": _r(p.excise),
        "network_variable": _r(p.network_variable),
        "quality": _r(p.quality),
        "oze": _r(p.oze),
        "cogeneration": _r(p.cogeneration),
        "vat_rate": VAT,
        "tariff_valid_until": s.tariff.valid_until.isoformat(),
        "tariff_outdated": s.tariff_outdated,
    }


def _feed_attrs(s: Snapshot, opts: dict) -> dict[str, Any]:
    return {
        "mode": opts[CONF_NB_MODE],
        "coefficient": float(opts[CONF_COEFFICIENT]),
        "settlement_rce_mwh": _r(s.settlement_rce, 2),
        "monthly_rce_mwh": _r(s.monthly_rce, 2),
        "today": s.feed_in_today,
        "tomorrow": s.feed_in_tomorrow,
    }


@dataclass(frozen=True, kw_only=True)
class PgeSensorDescription(SensorEntityDescription):
    value: Callable[[Snapshot], Any]
    attrs: Callable[[Snapshot, dict], dict[str, Any]] | None = None
    needs_rce: bool = False


SENSORS: tuple[PgeSensorDescription, ...] = (
    PgeSensorDescription(
        key="tariff_zone",
        translation_key="tariff_zone",
        device_class=SensorDeviceClass.ENUM,
        options=["S1", "S2"],
        value=lambda s: s.zone,
        attrs=lambda s, o: {
            "group": s.group,
            "zone_name": ZONE_NAMES[s.zone] if s.group != "G11" else "all_day",
            "next_change": s.next_change.isoformat() if s.next_change else None,
            "next_zone": s.next_zone,
        },
    ),
    PgeSensorDescription(
        key="energy_price",
        translation_key="energy_price",
        native_unit_of_measurement=PRICE_UNIT,
        suggested_display_precision=4,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: _r(s.prices.energy),
        attrs=lambda s, o: {"zone": s.zone, "excise_added": _r(s.prices.excise),
                            "gross": _r((s.prices.energy + s.prices.excise) * (1 + VAT))},
    ),
    PgeSensorDescription(
        key="distribution_price",
        translation_key="distribution_price",
        native_unit_of_measurement=PRICE_UNIT,
        suggested_display_precision=4,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: _r(s.prices.distribution),
        attrs=lambda s, o: {"zone": s.zone, "network_variable": _r(s.prices.network_variable),
                            "quality": _r(s.prices.quality), "oze": _r(s.prices.oze),
                            "cogeneration": _r(s.prices.cogeneration),
                            "gross": _r(s.prices.distribution * (1 + VAT))},
    ),
    PgeSensorDescription(
        key="total_price_net",
        translation_key="total_price_net",
        native_unit_of_measurement=PRICE_UNIT,
        suggested_display_precision=4,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: _r(s.prices.total_net),
        attrs=lambda s, o: _tariff_attrs(s),
    ),
    PgeSensorDescription(
        key="total_price_gross",
        translation_key="total_price_gross",
        native_unit_of_measurement=PRICE_UNIT,
        suggested_display_precision=4,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda s: _r(s.prices.total_gross),
        attrs=lambda s, o: _tariff_attrs(s),
    ),
    PgeSensorDescription(
        key="fixed_fees",
        translation_key="fixed_fees",
        native_unit_of_measurement="PLN",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        value=lambda s: s.fixed["total_gross"],
        attrs=lambda s, o: dict(s.fixed),
    ),
    PgeSensorDescription(
        key="feed_in_price",
        translation_key="feed_in_price",
        native_unit_of_measurement=PRICE_UNIT,
        suggested_display_precision=4,
        state_class=SensorStateClass.MEASUREMENT,
        needs_rce=True,
        value=lambda s: _r(s.feed_in),
        attrs=_feed_attrs,
    ),
    PgeSensorDescription(
        key="rce_price",
        translation_key="rce_price",
        native_unit_of_measurement=PRICE_UNIT,
        suggested_display_precision=4,
        state_class=SensorStateClass.MEASUREMENT,
        needs_rce=True,
        value=lambda s: None if s.rce_now is None else _r(s.rce_now / 1000, 5),
        attrs=lambda s, o: {"rce_mwh": _r(s.rce_now, 2)},
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    coordinator: PgeTariffCoordinator = entry.runtime_data
    add(PgeSensor(coordinator, d) for d in SENSORS)


class PgeSensor(CoordinatorEntity[PgeTariffCoordinator], SensorEntity):
    """Values are recomputed from the coordinator on every quarter-hour tick."""

    _attr_has_entity_name = True
    entity_description: PgeSensorDescription

    def __init__(self, coordinator: PgeTariffCoordinator, description: PgeSensorDescription) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer=MANUFACTURER,
            model="Taryfa / net-billing",
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )
        self._value: Any = None
        self._attrs: dict[str, Any] = {}

    def _refresh(self) -> None:
        snap = self.coordinator.snapshot()
        d = self.entity_description
        self._value = d.value(snap)
        self._attrs = d.attrs(snap, self.coordinator.opts) if d.attrs else {}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._refresh()

    def _handle_coordinator_update(self) -> None:
        self._refresh()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        if self.entity_description.needs_rce:
            return super().available and self._value is not None
        return True

    @property
    def native_value(self) -> Any:
        return self._value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._attrs
