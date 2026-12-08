"""Tariff group selector, so the group can be changed from a dashboard."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_GROUP, DEFAULTS, DOMAIN, MANUFACTURER
from .tariff import GROUPS


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    add([TariffGroupSelect(entry)])


class TariffGroupSelect(SelectEntity):
    """Writes the group into the entry options; the entry then reloads."""

    _attr_has_entity_name = True
    _attr_translation_key = "tariff_group"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(GROUPS)

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_tariff_group"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer=MANUFACTURER,
            model="Taryfa / net-billing",
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def current_option(self) -> str:
        return self._entry.options.get(CONF_GROUP, DEFAULTS[CONF_GROUP])

    async def async_select_option(self, option: str) -> None:
        self.hass.config_entries.async_update_entry(self._entry, options={**self._entry.options, CONF_GROUP: option})
