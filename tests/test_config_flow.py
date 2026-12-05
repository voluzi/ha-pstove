from datetime import timedelta
from unittest.mock import patch

import pytest
from aiohttp import ClientConnectionError
from aiopelletstove import (
    TECHNICAL_REGISTERS,
    PelletStove,
    PelletStoveConnectionError,
    PelletStoveResponseError,
)
from homeassistant import config_entries, data_entry_flow
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession


async def test_user_flow_normalizes_host(hass, mock_stove, aioclient_mock):
    aioclient_mock.get("http://stove.example/api/id", status=404)
    with patch(
        "homeassistant.config_entries.ConfigEntries.async_setup", return_value=True
    ):
        result = await hass.config_entries.flow.async_init(
            "pstove",
            context={"source": config_entries.SOURCE_USER},
            data={"host": " STOVE.EXAMPLE ", "name": "Study stove"},
        )
        await hass.async_block_till_done()
    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Study stove"
    assert result["data"] == {"host": "stove.example", "name": "Study stove"}
    assert result["result"].unique_id == "stove.example"
    mock_stove.async_get_state.assert_awaited_once_with(include_diagnostics=False)
    mock_stove.async_read.assert_not_awaited()


async def test_user_flow_accepts_installer_pin(
    hass, stove_factory, mock_stove, aioclient_mock
):
    aioclient_mock.get("http://stove.example/api/id", status=404)
    aioclient_mock.post("http://stove.example/ajax/login", json={"logged": True})
    with patch(
        "homeassistant.config_entries.ConfigEntries.async_setup", return_value=True
    ):
        result = await hass.config_entries.flow.async_init(
            "pstove",
            context={"source": config_entries.SOURCE_USER},
            data={"host": "stove.example", "pin": "1234"},
        )
        await hass.async_block_till_done()

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"]["pin"] == "1234"
    assert stove_factory.call_args.kwargs["pin"] == "1234"
    mock_stove.async_read.assert_awaited_once()


@pytest.mark.parametrize(
    "login,registers,expected",
    [
        ({"logged": False}, None, {"pin": "invalid_pin"}),
        ({}, None, {"base": "cannot_read_technical"}),
        (
            {"logged": True},
            {},
            {"base": "cannot_read_technical"},
        ),
        (
            {"logged": True},
            {"authLevel": 1, "eep": []},
            {"base": "cannot_read_technical"},
        ),
        (
            {"logged": True},
            {"authLevel": 1, "result": False},
            {"base": "cannot_read_technical"},
        ),
        ({"logged": True}, ClientConnectionError(), {"base": "cannot_connect"}),
    ],
)
async def test_protected_read_validation_errors(
    hass, aioclient_mock, mock_stove, login, registers, expected
):
    aioclient_mock.get("http://stove.example/api/id", status=404)
    aioclient_mock.post("http://stove.example/ajax/login", json=login)
    if isinstance(registers, ClientConnectionError):
        aioclient_mock.post("http://stove.example/ajax/get-registers", exc=registers)
    elif registers is not None:
        aioclient_mock.post("http://stove.example/ajax/get-registers", json=registers)
    client = PelletStove(
        "stove.example", pin="1234", session=async_get_clientsession(hass)
    )
    mock_stove.async_read.side_effect = client.async_read
    result = await hass.config_entries.flow.async_init(
        "pstove",
        context={"source": config_entries.SOURCE_USER},
        data={"host": "stove.example", "pin": "1234"},
    )
    assert result["type"] is data_entry_flow.FlowResultType.FORM
    assert result["errors"] == expected
    if registers is None:
        mock_stove.async_read.assert_not_awaited()


async def test_reconfigure_can_clear_pin(
    hass, aioclient_mock, setup_pin_entry, mock_stove
):
    aioclient_mock.get("http://stove.example/api/id", status=404)
    registry = er.async_get(hass)
    technical_keys = {register.name for register in TECHNICAL_REGISTERS}
    technical_entity_ids = {
        entity.entity_id
        for entity in er.async_entries_for_config_entry(
            registry, setup_pin_entry.entry_id
        )
        if entity.translation_key in technical_keys
    }
    assert technical_entity_ids
    result = await hass.config_entries.flow.async_init(
        "pstove",
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": setup_pin_entry.entry_id,
        },
    )
    mock_stove.async_read_many.reset_mock()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "stove.example", "remove_pin": True}
    )
    await hass.async_block_till_done()

    assert result["reason"] == "reconfigure_successful"
    assert "pin" not in setup_pin_entry.data
    assert all(
        registry.async_get(entity_id) is None for entity_id in technical_entity_ids
    )
    assert all(hass.states.get(entity_id) is None for entity_id in technical_entity_ids)
    assert registry.async_get("button.pellet_stove_clear_pending_power_command")
    mock_stove.async_read.assert_not_awaited()
    mock_stove.async_read_many.assert_not_awaited()


async def test_reconfigure_blank_pin_keeps_access_at_new_host(
    hass, pin_entry, mock_stove, stove_factory, aioclient_mock
):
    hass.config_entries.async_update_entry(pin_entry, unique_id="02:00:00:00:00:01")
    assert await hass.config_entries.async_setup(pin_entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    aioclient_mock.get("http://new-stove.example/api/id", json={"mac": "020000000001"})
    result = await hass.config_entries.flow.async_init(
        "pstove",
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": pin_entry.entry_id,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "new-stove.example", "pin": ""}
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert result["reason"] == "reconfigure_successful"
    assert pin_entry.data["host"] == "new-stove.example"
    assert pin_entry.data["pin"] == "1234"
    assert stove_factory.call_args.args == ("new-stove.example",)
    assert stove_factory.call_args.kwargs["pin"] == "1234"
    assert float(hass.states.get("number.pellet_stove_fan_2_power_1").state) == 65
    mock_stove.async_read.assert_not_awaited()


@pytest.mark.parametrize(
    "saved_pin,new_pin", [(None, None), (None, "1234"), ("1234", None)]
)
async def test_same_mac_at_another_host_updates_existing_entry(
    hass, mock_stove, aioclient_mock, reload_entry, saved_pin, new_pin
):
    aioclient_mock.get("http://stove.example/api/id", json={"mac": "020000000001"})
    aioclient_mock.get(
        "http://new-stove.example/api/id", json={"mac": "02:00:00:00:00:01"}
    )
    aioclient_mock.post("http://stove.example/ajax/login", json={"logged": True})
    aioclient_mock.post("http://new-stove.example/ajax/login", json={"logged": True})
    first = await hass.config_entries.flow.async_init(
        "pstove",
        context={"source": config_entries.SOURCE_USER},
        data={"host": "stove.example", **({"pin": saved_pin} if saved_pin else {})},
    )
    await hass.async_block_till_done()

    entry = first["result"]
    assert entry.unique_id == "02:00:00:00:00:01"
    second = await hass.config_entries.flow.async_init(
        "pstove",
        context={"source": config_entries.SOURCE_USER},
        data={"host": "new-stove.example", **({"pin": new_pin} if new_pin else {})},
    )
    await hass.async_block_till_done()
    assert second["reason"] == "already_configured"
    assert entry.data["host"] == "new-stove.example"
    assert entry.data.get("pin") == (new_pin or saved_pin)
    reload_entry.assert_awaited_once_with(entry.entry_id)


@pytest.mark.parametrize("matches", [True, False])
async def test_reconfigure_requires_the_same_stove(
    hass, entry, mock_stove, aioclient_mock, reload_entry, matches
):
    hass.config_entries.async_update_entry(entry, unique_id="02:00:00:00:00:01")
    aioclient_mock.get(
        "http://new-stove.example/api/id",
        json={"mac": "020000000001" if matches else "020000000002"},
    )
    result = await hass.config_entries.flow.async_init(
        "pstove",
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "new-stove.example"}
    )
    await hass.async_block_till_done()

    assert entry.unique_id == "02:00:00:00:00:01"
    if matches:
        assert result["reason"] == "reconfigure_successful"
        assert entry.data["host"] == "new-stove.example"
    else:
        assert result["errors"] == {"base": "unique_id_mismatch"}
        assert entry.data["host"] == "stove.example"


@pytest.mark.parametrize(
    "error,expected",
    [
        (PelletStoveConnectionError, "cannot_connect"),
        (PelletStoveResponseError, "unknown"),
    ],
)
async def test_validation_errors(hass, mock_stove, error, expected):
    mock_stove.async_get_state.side_effect = error
    result = await hass.config_entries.flow.async_init(
        "pstove",
        context={"source": config_entries.SOURCE_USER},
        data={"host": "stove.example"},
    )
    assert result["type"] is data_entry_flow.FlowResultType.FORM
    assert result["errors"] == {"base": expected}


async def test_duplicate_host_aborts_before_contact(hass, entry, mock_stove):
    result = await hass.config_entries.flow.async_init(
        "pstove",
        context={"source": config_entries.SOURCE_USER},
        data={"host": "STOVE.EXAMPLE"},
    )
    assert result["reason"] == "already_configured"
    mock_stove.async_get_state.assert_not_awaited()


@pytest.mark.parametrize("interval", [10, 60, 300])
async def test_options_reload(hass, setup_entry, reload_entry, interval):
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"scan_interval": interval},
    )
    await hass.async_block_till_done()
    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert setup_entry.options == {"scan_interval": interval}
    reload_entry.assert_awaited_once_with(setup_entry.entry_id)


@pytest.mark.parametrize("interval", [9, 301])
async def test_options_reject_out_of_range(hass, setup_entry, interval):
    from custom_components.pstove.config_flow import vol

    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    with pytest.raises(vol.Invalid):
        result["data_schema"]({"scan_interval": interval})


@pytest.mark.parametrize("host", ["http://stove.example", "stove.example/path"])
async def test_invalid_host_has_field_error_without_unique_id(hass, mock_stove, host):
    with patch(
        "custom_components.pstove.config_flow.PelletStove", side_effect=PelletStove
    ):
        result = await hass.config_entries.flow.async_init(
            "pstove",
            context={"source": config_entries.SOURCE_USER},
            data={"host": host},
        )
    assert result["type"] is data_entry_flow.FlowResultType.FORM
    assert result["errors"] == {"host": "invalid_host"}
    assert (
        hass.config_entries.flow.async_get(result["flow_id"])["context"].get(
            "unique_id"
        )
        is None
    )
    mock_stove.async_get_state.assert_not_awaited()


async def test_stored_poll_interval_is_used(hass, entry, mock_stove):
    hass.config_entries.async_update_entry(entry, options={"scan_interval": 60})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval == timedelta(seconds=60)
