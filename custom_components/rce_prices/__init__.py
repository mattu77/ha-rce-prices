"""RCE Prices: Polish market energy prices (RCE 15-minute and hourly, RCEm monthly) from PSE."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_utc_time_change

from .coordinator import RceCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = RceCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def _tick(_now) -> None:
        """Prices change every quarter-hour; recompute the states without fetching."""
        coordinator.async_update_listeners()

    entry.async_on_unload(async_track_utc_time_change(hass, _tick, minute=(0, 15, 30, 45), second=1))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
