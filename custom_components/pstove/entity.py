"""Shared entity identity and command error handling."""

from collections.abc import Awaitable
from typing import Any

from aiopelletstove import PelletStoveError, Register
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .const import CONF_REGISTRY_ID, DOMAIN
from .coordinator import (
    PstoveConfigEntry,
    PstoveDataUpdateCoordinator,
    PstoveTechnicalCoordinator,
)


class PstoveCoordinatorEntity[CoordinatorT: DataUpdateCoordinator[Any]](
    CoordinatorEntity[CoordinatorT]
):
    _attr_has_entity_name = True

    def __init__(
        self, entry: PstoveConfigEntry, coordinator: CoordinatorT, key: str
    ) -> None:
        super().__init__(coordinator)
        registry_id = entry.data.get(
            CONF_REGISTRY_ID, entry.unique_id or entry.entry_id
        )
        self._attr_unique_id = f"{registry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, registry_id)},
            name=entry.title,
            manufacturer="Generic",
            model="Wi-Fi pellet stove",
        )


class PstoveEntity(PstoveCoordinatorEntity[PstoveDataUpdateCoordinator]):
    def __init__(
        self, entry: PstoveConfigEntry, key: str, name: str | None = None
    ) -> None:
        super().__init__(entry, entry.runtime_data, key)
        if name is not None:
            self._attr_name = name

    async def async_command(self, operation: Awaitable[object]) -> None:
        try:
            await operation
        except PelletStoveError as err:
            raise HomeAssistantError("Pellet stove command failed") from err
        await self.coordinator.async_request_refresh()


class PstoveTechnicalEntity(PstoveCoordinatorEntity[PstoveTechnicalCoordinator]):
    def __init__(
        self,
        entry: PstoveConfigEntry,
        coordinator: PstoveTechnicalCoordinator,
        register: Register,
    ) -> None:
        super().__init__(entry, coordinator, register.name)
        self._register = register
        self._attr_translation_key = register.name

    @property
    def native_value(self) -> int | float | None:
        value = (self.coordinator.data or {}).get(self._register.name)
        return int(value) if isinstance(value, bool) else value

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None
