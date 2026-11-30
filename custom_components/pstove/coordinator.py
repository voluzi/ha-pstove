"""Polling with a separate diagnostics cadence."""

import logging
from datetime import timedelta
from time import monotonic

from aiopelletstove import PelletStove, PelletStoveError, StoveState
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DIAGNOSTICS_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


class PstoveDataUpdateCoordinator(DataUpdateCoordinator[StoveState]):
    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: PelletStove,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(
                seconds=entry.options.get(
                    CONF_SCAN_INTERVAL,
                    DEFAULT_SCAN_INTERVAL,
                )
            ),
            # An equal sample can supersede a direct power read.
            always_update=True,
        )
        self.client = client
        self._next_diagnostics = 0.0
        self.sampled_at = 0.0

    async def _async_update_data(self) -> StoveState:
        # Timestamp before queuing on the client lock, as with direct power reads.
        now = monotonic()
        try:
            if now >= self._next_diagnostics:
                # Keep routine polling available if a slow category fails.
                self._next_diagnostics = now + DIAGNOSTICS_INTERVAL
                state = await self.client.async_get_state()
            else:
                state = await self.client.async_get_state(
                    include_preferences=False, include_diagnostics="cached"
                )
        except PelletStoveError as err:
            raise UpdateFailed("Unable to update pellet stove") from err
        self.sampled_at = now
        return state


type PstoveConfigEntry = ConfigEntry[PstoveDataUpdateCoordinator]
