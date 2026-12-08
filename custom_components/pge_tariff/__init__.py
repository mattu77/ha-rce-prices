"""PGE tariff: current tariff zone, purchase prices and net-billing feed-in value."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_utc_time_change

from .coordinator import PgeTariffCoordinator

PLATFORMS = [Platform.SELECT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = PgeTariffCoordinator(hass, entry)
    # The tariff values do not need PSE, so a failed first fetch does not block setup;
    # the RCE-based sensors stay unavailable until a later fetch works.
    await coordinator.async_refresh()
    entry.runtime_data = coordinator

    @callback
    def _tick(_now) -> None:
        """Zones and RCE change on quarter-hours; recompute without fetching."""
        coordinator.async_update_listeners()

    entry.async_on_unload(async_track_utc_time_change(hass, _tick, minute=(0, 15, 30, 45), second=1))
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
