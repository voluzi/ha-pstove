"""Integration constants."""

from homeassistant.const import Platform

DOMAIN = "pstove"
DEFAULT_NAME = "Pellet Stove"
ENTRY_MINOR_VERSION = 2
CONF_PIN = "pin"
CONF_REGISTRY_ID = "registry_id"
CONF_REMOVE_PIN = "remove_pin"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_POWER_SENSOR = "power_sensor"
CONF_POWER_THRESHOLD = "power_threshold"
DEFAULT_POWER_THRESHOLD = 30
LOW_POWER_THRESHOLD = 10
DEFAULT_SCAN_INTERVAL = 10
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 300
DIAGNOSTICS_INTERVAL = 300
TECHNICAL_INTERVAL = 300
REQUEST_TIMEOUT = 5.0
POWER_CONFIRM_TIMEOUT = 180
POWER_CONFIRM_POLL_INTERVAL = 10
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


def power_notification_id(entry_id: str) -> str:
    return f"{DOMAIN}_{entry_id}_power"
