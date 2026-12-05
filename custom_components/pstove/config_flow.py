"""User setup and polling options."""

from math import isfinite
from typing import TYPE_CHECKING, Any

from aiohttp import ClientError, ClientSession, ClientTimeout
from aiopelletstove import (
    TECHNICAL_REGISTERS,
    PelletStove,
    PelletStoveConnectionError,
    PelletStoveError,
    PelletStoveValueError,
)
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_NAME, UnitOfPower
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

if TYPE_CHECKING:
    import probatio as vol
else:
    try:
        import probatio as vol
    except ModuleNotFoundError:
        import voluptuous as vol

from .const import (
    CONF_PIN,
    CONF_POWER_SENSOR,
    CONF_POWER_THRESHOLD,
    CONF_REMOVE_PIN,
    CONF_SCAN_INTERVAL,
    DEFAULT_NAME,
    DEFAULT_POWER_THRESHOLD,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    ENTRY_MINOR_VERSION,
    LOW_POWER_THRESHOLD,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    REQUEST_TIMEOUT,
)
from .identity import StoveIdentityUnavailableError, async_get_stove_mac


async def _async_validate_pin(
    session: ClientSession, client: PelletStove, host: str, pin: str
) -> dict[str, str]:
    try:
        async with session.post(
            f"http://{host}/ajax/login",
            data={"pin": pin},
            timeout=ClientTimeout(total=REQUEST_TIMEOUT),
            allow_redirects=False,
        ) as response:
            if response.status != 200:
                return {"base": "cannot_read_technical"}
            payload: object = await response.json(content_type=None)
    except (ClientError, TimeoutError):
        return {"base": "cannot_connect"}
    except ValueError:
        return {"base": "cannot_read_technical"}

    logged = payload.get("logged") if isinstance(payload, dict) else None
    if logged is False:
        return {CONF_PIN: "invalid_pin"}
    if logged is not True:
        return {"base": "cannot_read_technical"}

    try:
        await client.async_read(TECHNICAL_REGISTERS[0])
    except PelletStoveConnectionError:
        return {"base": "cannot_connect"}
    except PelletStoveError:
        return {"base": "cannot_read_technical"}
    return {}


class PstoveConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = ENTRY_MINOR_VERSION

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._async_connection_step("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._async_connection_step(
            "reconfigure", user_input, self._get_reconfigure_entry()
        )

    async def _async_connection_step(
        self,
        step_id: str,
        user_input: dict[str, Any] | None,
        entry: ConfigEntry | None = None,
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = str(user_input[CONF_HOST]).strip().lower().rstrip(".")
            remove_pin = entry is not None and user_input.get(CONF_REMOVE_PIN, False)
            pin = None if remove_pin else user_input.get(CONF_PIN, "").strip() or None
            session = async_get_clientsession(self.hass)
            try:
                client = PelletStove(
                    host,
                    pin=pin,
                    session=session,
                    timeout=REQUEST_TIMEOUT,
                )
            except PelletStoveValueError:
                errors[CONF_HOST] = "invalid_host"
            else:
                if any(
                    other is not entry and other.data[CONF_HOST] == host
                    for other in self._async_current_entries()
                ):
                    return self.async_abort(reason="already_configured")
                try:
                    await client.async_get_state(include_diagnostics=False)
                except PelletStoveConnectionError:
                    errors["base"] = "cannot_connect"
                except PelletStoveError:
                    errors["base"] = "unknown"
                else:
                    if pin is not None:
                        errors = await _async_validate_pin(session, client, host, pin)
                if not errors:
                    connection_data = {CONF_HOST: host}
                    if pin is not None:
                        connection_data[CONF_PIN] = pin
                    try:
                        mac = await async_get_stove_mac(self.hass, host)
                    except StoveIdentityUnavailableError:
                        mac = None
                    if entry is None:
                        existing = await self.async_set_unique_id(mac or host)
                        self._abort_if_unique_id_configured(
                            updates=connection_data,
                            reload_on_update=existing is None
                            or not existing.update_listeners,
                        )
                        name = (
                            str(user_input.get(CONF_NAME, DEFAULT_NAME)).strip()
                            or DEFAULT_NAME
                        )
                        return self.async_create_entry(
                            title=name,
                            data={**connection_data, CONF_NAME: name},
                        )
                    current_host = entry.data[CONF_HOST]
                    expected = entry.unique_id
                    if not expected or expected == current_host:
                        matches = host == current_host
                    else:
                        matches = mac == expected
                    if matches:
                        data = {**entry.data, **connection_data}
                        if remove_pin:
                            data.pop(CONF_PIN, None)
                        return self.async_update_reload_and_abort(entry, data=data)
                    errors["base"] = "unique_id_mismatch"

        schema: dict[Any, Any] = {
            vol.Required(
                CONF_HOST, default=entry.data[CONF_HOST] if entry else vol.UNDEFINED
            ): str,
        }
        if entry is None:
            schema[vol.Optional(CONF_NAME, default=DEFAULT_NAME)] = str
        schema[vol.Optional(CONF_PIN)] = TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        )
        if entry is not None and entry.data.get(CONF_PIN):
            schema[vol.Optional(CONF_REMOVE_PIN, default=False)] = BooleanSelector()
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(schema),
                {key: value for key, value in user_input.items() if key != CONF_PIN}
                if user_input is not None
                else None,
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return PstoveOptionsFlow()


class PstoveOptionsFlow(OptionsFlow):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            threshold = user_input.get(CONF_POWER_THRESHOLD, DEFAULT_POWER_THRESHOLD)
            if isfinite(threshold):
                return self.async_create_entry(title="", data=user_input)
            errors[CONF_POWER_THRESHOLD] = "invalid_power_threshold"
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(
                            CONF_SCAN_INTERVAL,
                            default=self.config_entry.options.get(
                                CONF_SCAN_INTERVAL,
                                DEFAULT_SCAN_INTERVAL,
                            ),
                        ): vol.All(
                            vol.Coerce(int),
                            vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                        ),
                        vol.Optional(CONF_POWER_SENSOR): EntitySelector(
                            EntitySelectorConfig(
                                filter={
                                    "domain": "sensor",
                                    "device_class": SensorDeviceClass.POWER,
                                }
                            )
                        ),
                        vol.Optional(CONF_POWER_THRESHOLD): NumberSelector(
                            NumberSelectorConfig(
                                min=LOW_POWER_THRESHOLD,
                                step="any",
                                unit_of_measurement=UnitOfPower.WATT,
                                mode=NumberSelectorMode.BOX,
                            )
                        ),
                    }
                ),
                {
                    CONF_POWER_THRESHOLD: DEFAULT_POWER_THRESHOLD,
                    **self.config_entry.options,
                    **(user_input or {}),
                },
            ),
            errors=errors,
        )
