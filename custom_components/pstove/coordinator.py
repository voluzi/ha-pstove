"""Polling for stove state and installer registers."""

import logging
from datetime import timedelta
from time import monotonic

from aiopelletstove import (
    TECHNICAL_REGISTERS,
    PelletStove,
    PelletStoveAuthError,
    PelletStoveError,
    PelletStoveValueError,
    Register,
    StoveState,
)
from aiopelletstove.registers import Value
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_PIN,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DIAGNOSTICS_INTERVAL,
    DOMAIN,
    TECHNICAL_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)
_AUTH_ERROR = "Installer authentication failed; check the PIN in Reconfigure"


class PstoveTechnicalCoordinator(DataUpdateCoordinator[dict[str, Value]]):
    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: PelletStove
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} technical registers",
            config_entry=entry,
            update_interval=timedelta(seconds=TECHNICAL_INTERVAL),
            always_update=False,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Value]:
        try:
            return await self.client.async_read_many(TECHNICAL_REGISTERS)
        except PelletStoveAuthError as err:
            raise UpdateFailed(_AUTH_ERROR) from err
        except PelletStoveError as err:
            raise UpdateFailed(
                "Unable to update pellet stove technical registers"
            ) from err

    async def async_write_register(self, register: Register, value: float) -> None:
        try:
            readback = await self.client.async_write(register, value)
        except PelletStoveValueError:
            raise
        except PelletStoveError as err:
            if isinstance(err, PelletStoveAuthError):
                self.async_set_update_error(UpdateFailed(_AUTH_ERROR))
            if self.config_entry is not None:
                self.config_entry.async_create_background_task(
                    self.hass, self.async_request_refresh(), "pstove technical refresh"
                )
            raise
        self.async_set_updated_data({**(self.data or {}), register.name: readback})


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
        self.technical = (
            PstoveTechnicalCoordinator(hass, entry, client)
            if entry.data.get(CONF_PIN)
            else None
        )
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
