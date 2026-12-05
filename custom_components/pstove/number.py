"""Controls for writable installer registers."""

from aiopelletstove import (
    TECHNICAL_REGISTERS,
    PelletStoveError,
    PelletStoveValueError,
    Register,
)
from homeassistant.components.number import NumberEntity
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import PstoveConfigEntry, PstoveTechnicalCoordinator
from .entity import PstoveTechnicalEntity

_UNITS = {
    "delta_on_off_auto": UnitOfTemperature.CELSIUS,
    "exh_speed_preload": "rpm",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PstoveConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    if (coordinator := entry.runtime_data.technical) is not None:
        async_add_entities(
            PstoveNumber(entry, coordinator, register, minimum, maximum)
            for register in TECHNICAL_REGISTERS
            if not register.read_only
            and (minimum := register.minimum) is not None
            and (maximum := register.maximum) is not None
        )


class PstoveNumber(PstoveTechnicalEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        entry: PstoveConfigEntry,
        coordinator: PstoveTechnicalCoordinator,
        register: Register,
        minimum: float,
        maximum: float,
    ) -> None:
        super().__init__(entry, coordinator, register)
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = register.scale
        self._attr_native_unit_of_measurement = _UNITS.get(register.name)

    async def async_set_native_value(self, value: float) -> None:
        try:
            await self.coordinator.async_write_register(self._register, value)
        except PelletStoveValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_technical_value",
                translation_placeholders={
                    "minimum": f"{self.native_min_value:g}",
                    "maximum": f"{self.native_max_value:g}",
                    "step": f"{self.native_step:g}",
                },
            ) from err
        except PelletStoveError as err:
            raise HomeAssistantError("Pellet stove command failed") from err
