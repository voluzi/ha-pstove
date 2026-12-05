import asyncio
import logging
from datetime import timedelta
from importlib.util import find_spec

import pytest
from aiopelletstove import (
    TECHNICAL_REGISTERS,
    PelletStove,
    PelletStoveAuthError,
    PelletStoveResponseError,
    PelletStoveValueError,
)
from aiopelletstove.registers import DELTA_ON_OFF_AUTO, SPEED_BLOW_2_1
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

if find_spec("pytest_homeassistant"):
    from pytest_homeassistant.common import async_fire_time_changed
else:
    from pytest_homeassistant_custom_component.common import async_fire_time_changed


async def test_no_technical_poll_or_entities_without_pin(
    freezer, hass, setup_entry, mock_stove, stove_factory
):
    stove_factory.assert_called_once()
    assert stove_factory.call_args.kwargs["pin"] is None
    now = dt_util.utcnow()
    mock_stove.async_get_state.assert_awaited_once_with()
    for tick in (1, 2):
        mock_stove.async_get_state.reset_mock()
        freezer.move_to(now + timedelta(seconds=10 * tick))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
        mock_stove.async_get_state.assert_awaited_once_with(
            include_preferences=False, include_diagnostics="cached"
        )
    mock_stove.async_read.assert_not_awaited()
    mock_stove.async_read_many.assert_not_awaited()

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, setup_entry.entry_id)
    technical_ids = {
        f"{setup_entry.unique_id}_{register.name}" for register in TECHNICAL_REGISTERS
    }
    assert technical_ids.isdisjoint(entity.unique_id for entity in entities)
    assert not hass.states.async_entity_ids("number")
    assert set(hass.states.async_entity_ids("sensor")) == {
        entity.entity_id for entity in entities if entity.domain == "sensor"
    }


async def test_only_writable_registers_are_numbers(hass, setup_pin_entry):
    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, setup_pin_entry.entry_id)
    assert {entity.unique_id for entity in entities if entity.domain == "number"} == {
        f"{setup_pin_entry.unique_id}_{register.name}"
        for register in TECHNICAL_REGISTERS
        if not register.read_only
    }
    for name in ("extractor_power_1", "ignition_time"):
        assert hass.states.get(f"number.pellet_stove_{name}") is None
        assert hass.states.get(f"sensor.pellet_stove_{name}") is not None


async def test_technical_read_does_not_block_setup(hass, pin_entry, mock_stove):
    read_finished = asyncio.Event()
    values = mock_stove.async_read_many.return_value

    async def read_many(registers):
        await read_finished.wait()
        return values

    mock_stove.async_read_many.side_effect = read_many
    entity_id = "number.pellet_stove_fan_2_power_1"
    try:
        assert await asyncio.wait_for(
            hass.config_entries.async_setup(pin_entry.entry_id), 5
        )
        await hass.async_block_till_done()
        mock_stove.async_read_many.assert_awaited_once()
        assert hass.states.get("climate.pellet_stove_thermostat").state == "heat"
        assert hass.states.get(entity_id).state == "unavailable"
    finally:
        read_finished.set()

    await hass.async_block_till_done(wait_background_tasks=True)
    assert float(hass.states.get(entity_id).state) == 65


@pytest.mark.parametrize(
    "register,object_id,value,readback,minimum,maximum,step",
    [
        (
            DELTA_ON_OFF_AUTO,
            "automatic_on_off_temperature_difference",
            1.5,
            2,
            0,
            15,
            0.5,
        ),
        (SPEED_BLOW_2_1, "fan_2_power_1", 125, 130, 65, 225, 5),
    ],
)
async def test_technical_number_writes_decoded_value(
    hass,
    setup_pin_entry,
    mock_stove,
    register,
    object_id,
    value,
    readback,
    minimum,
    maximum,
    step,
):
    entity_id = f"number.pellet_stove_{object_id}"
    state = hass.states.get(entity_id)
    assert float(state.state) == minimum
    assert state.attributes["min"] == minimum
    assert state.attributes["max"] == maximum
    assert state.attributes["step"] == step
    assert (
        er.async_get(hass).async_get(entity_id).entity_category is EntityCategory.CONFIG
    )
    mock_stove.async_read_many.reset_mock()
    mock_stove.async_get_state.reset_mock()
    mock_stove.async_write.return_value = readback
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": value}, blocking=True
    )
    mock_stove.async_write.assert_awaited_once_with(register, value)
    mock_stove.async_read_many.assert_not_awaited()
    mock_stove.async_get_state.assert_not_awaited()
    assert float(hass.states.get(entity_id).state) == readback
    assert hass.states.get("sensor.pellet_stove_extractor_power_1").state == "65"


async def test_off_step_write_reports_valid_increment(
    hass, setup_pin_entry, mock_stove
):
    client = PelletStove(
        "stove.example", pin="1234", session=async_get_clientsession(hass)
    )
    mock_stove.async_write.side_effect = client.async_write
    mock_stove.async_read_many.reset_mock()
    entity_id = "number.pellet_stove_automatic_on_off_temperature_difference"
    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(
            "number", "set_value", {"entity_id": entity_id, "value": 1.3}, blocking=True
        )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert error.value.translation_key == "invalid_technical_value"
    assert error.value.translation_placeholders == {
        "minimum": "0",
        "maximum": "15",
        "step": "0.5",
    }
    assert isinstance(error.value.__cause__, PelletStoveValueError)
    mock_stove.async_read_many.assert_not_awaited()
    assert float(hass.states.get(entity_id).state) == 0


@pytest.mark.parametrize("error_type", [PelletStoveResponseError, PelletStoveAuthError])
async def test_failed_write_refreshes_technical_state(
    hass, setup_pin_entry, mock_stove, error_type
):
    entity_id = "number.pellet_stove_fan_2_power_1"
    mock_stove.async_read_many.reset_mock()
    mock_stove.async_read_many.return_value = {
        **mock_stove.async_read_many.return_value,
        SPEED_BLOW_2_1.name: 125,
    }
    mock_stove.async_write.side_effect = error_type
    with pytest.raises(HomeAssistantError, match="Pellet stove command failed"):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": entity_id, "value": 125}, blocking=True
        )
    await hass.async_block_till_done(wait_background_tasks=True)
    mock_stove.async_read_many.assert_awaited_once_with(TECHNICAL_REGISTERS)
    assert float(hass.states.get(entity_id).state) == 125


async def test_technical_poll_is_separate_and_recovers_from_auth_failure(
    freezer, hass, setup_pin_entry, mock_stove, caplog
):
    entity_id = "number.pellet_stove_fan_2_power_1"
    now = dt_util.utcnow()
    mock_stove.async_read_many.assert_awaited_once_with(TECHNICAL_REGISTERS)
    mock_stove.async_read_many.side_effect = PelletStoveAuthError

    freezer.move_to(now + timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_stove.async_get_state.await_count == 2
    mock_stove.async_read_many.assert_awaited_once()

    for seconds in (300, 600):
        freezer.move_to(now + timedelta(seconds=seconds))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == "unavailable"
        assert (
            hass.states.get("sensor.pellet_stove_extractor_power_1").state
            == "unavailable"
        )
        assert hass.states.get("climate.pellet_stove_thermostat").state == "heat"
    assert mock_stove.async_read_many.await_count == 3
    assert (
        sum(
            "Installer authentication failed" in record.getMessage()
            for record in caplog.records
            if record.levelno == logging.ERROR
        )
        == 1
    )

    mock_stove.async_read_many.side_effect = None
    freezer.move_to(now + timedelta(seconds=900))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert float(hass.states.get(entity_id).state) == 65
