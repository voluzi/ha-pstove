# Pellet Stove for Home Assistant

[![Marketplace and HACS: custom repository](https://img.shields.io/badge/Marketplace%20%2F%20HACS-custom%20repository-41BDF5)](#installation)
[![Latest GitHub release](https://img.shields.io/github/v/release/voluzi/ha-pstove)](https://github.com/voluzi/ha-pstove/releases/latest)
[![Tests](https://github.com/voluzi/ha-pstove/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/voluzi/ha-pstove/actions/workflows/test.yml)
[![Validation](https://github.com/voluzi/ha-pstove/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/voluzi/ha-pstove/actions/workflows/validate.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

Control your Wi-Fi pellet stove from Home Assistant over your local network.
Use the thermostat to set temperature and power level, adjust stove
preferences, and monitor heating and maintenance.

## Features

- On and off control, a temperature setpoint, and five power presets.
- Standby, buzzer, and fan settings, including two independent regulation controls.
- Room and flue temperatures, current power, fan speed, alarms, and usage counters.
- Optional installer settings and diagnostics on stoves with compatible technical registers.

## Compatibility

Use a Wi-Fi pellet stove or module that implements the Micronova-style local
HTTP RAM and EEPROM register API with the
[`aiopelletstove` register layout](https://github.com/voluzi/aiopelletstove/blob/main/src/aiopelletstove/registers.py).
Compatibility depends on the Wi-Fi module and firmware as well as the stove
model. There is no verified model list; a Micronova controller alone does not
guarantee compatibility. The integration requires Home Assistant **2025.4.4
or later**.

The integration uses [`aiopelletstove`](https://github.com/voluzi/aiopelletstove)
with a five-second timeout per HTTP request. The local API uses plain HTTP.
Only technical registers require an installer login. Keep it on your local network.

## Installation

**Marketplace (Home Assistant 2026.11 or later)**

1. In **Settings → Marketplace**, select **Add from link** in the upper right.
   If prompted, connect your GitHub account. This adds the project as a
   [custom repository](https://www.home-assistant.io/integrations/marketplace/#custom-repositories).
2. Enter `https://github.com/voluzi/ha-pstove`, select **Add**, and choose
   **Integration** if asked for a type.
3. Open **Pellet Stove** and select **Install**. If setup does not open, go to
   **Settings → Devices & services → Add integration** and search for **Pellet Stove**.
   Restart Home Assistant if prompted.

On an earlier supported Home Assistant version, add the same URL in
**HACS → Custom repositories** as an **Integration**, install it, then restart.

**Manual install**

1. Download `pstove.zip` from the [latest release](https://github.com/voluzi/ha-pstove/releases/latest)
   and extract it into `custom_components/pstove/` under your Home Assistant
   configuration directory. If using the release source archive, copy its
   `custom_components/pstove/` directory instead. The manifest should end up
   at `custom_components/pstove/manifest.json`.
2. Restart Home Assistant and add **Pellet Stove** in **Settings → Devices & services**.
   Home Assistant installs the Python dependency automatically.

## Configuration

Enter the stove's hostname or IP address without a URL scheme or path. The
optional name defaults to **Pellet Stove**. Add a separate entry for each stove.

A module that reports its MAC address through `/api/id` keeps its identity
when its IP changes. Use **Reconfigure** on the integration entry to enter
its new address. Adding the same stove at its new address also updates the
existing entry. If the module cannot report a MAC, Home Assistant uses the
configured host as its identity. For these modules, use a stable DNS name or
a DHCP reservation. If the configured host itself must change, remove the
entry and add it again.

To expose installer settings, enter the installer PIN during setup or
**Reconfigure**. The stove verifies the PIN before Home Assistant saves it.
Leave the PIN blank in **Reconfigure** to keep the saved PIN, or turn on
**Remove installer PIN** to clear it and remove the technical entities.
The first technical read runs in the background during setup. The integration
then polls these registers every five minutes and uses the stove's readback
to update a setting immediately after a successful write.

On this board, **Fan 3 power 1** and **Fan 3 power 2** set the Fan 3 air blower
voltage at those power levels. On some stoves with a mechanical cleaner, the
same registers (0x3D and 0x3E) hold cleaner settings.

Under **Configure**, the polling interval defaults to 10 seconds and accepts
10–300 seconds. Routine polls refresh the stove's operating state and reuse
cached preferences and diagnostic counters. A full refresh runs at startup
and every five minutes. If it fails, the next poll is a routine poll that
uses the last cached values.

To detect when the Wi-Fi board may be reporting a stale state, optionally
select an external power sensor under **Configure**. Use the smart plug feeding
the stove. The detector converts supported units, such as kW, to watts and
becomes unavailable if the sensor reports an unsupported unit. Home
Assistant raises a repair and turns on **Board state mismatch** when either
condition holds continuously:

- The plug draws at least the configured threshold (30 W by default) for
  5 minutes while the board reports off, standby, or an alarm.
- The plug draws less than 10 W for 10 minutes while the board reports
  awaiting flame, lighting, running, ashpan cleaning, or final cleaning.

The repair clears when the readings agree again. If either reading is
unavailable, the repair clears, the diagnostic becomes unavailable, and the
timer resets.
This check never controls the stove or the smart plug.

## Entities

Names below are shown without the device name prefix.

| Platform | Name | Description | Unit |
| --- | --- | --- | --- |
| Climate | Thermostat | On and off, target temperature (7–40 in whole degrees), and Level 1–5 power presets | °C |
| Switch | Standby | Enable the stove's standby mode | — |
| Switch | Buzzer | Enable the audible buzzer | — |
| Switch | Fan | Enable the fan | — |
| Select | Fan 2 regulation | Fan 2 setting: off, levels 1–5, or auto | — |
| Select | Fan 3 regulation | Fan 3 setting: off, levels 1–5, or auto | — |
| Sensor | Power state | Operating state, such as lighting, on, standby, or alarm | — |
| Sensor | Air temperature | Temperature measured at the stove's room sensor | °C |
| Sensor | Flue temperature | Exhaust temperature reported by the stove | °C |
| Sensor | Current power | Active power level reported by the controller | — |
| Sensor | Fan speed | Reported fan rotation speed | rpm |
| Sensor | Last alarm | Last alarm code reported by the controller | — |
| Sensor | Ignition count | Number of ignitions | count |
| Sensor | Total hours | Total operating time | h |
| Sensor | Partial hours | Operating time on the stove's partial counter | h |
| Binary sensor | Board state mismatch | Sustained disagreement with the configured external power sensor | — |
| Button | Clear pending power command | Reset the local power guard and dismiss its notification | — |

With an installer PIN, Home Assistant also shows writable technical registers
as configuration numbers and read-only technical registers as diagnostic sensors.

## Actions

Use the standard Home Assistant actions; there are no integration-specific
actions. Target the thermostat with `climate.turn_on`, `climate.turn_off`,
`climate.set_hvac_mode` (`heat` or `off`), `climate.set_temperature`, or
`climate.set_preset_mode` (for example, `Level 3`). Use `switch.turn_on` and
`switch.turn_off` for preferences, and `select.select_option` for fan regulation.

The client reads the power state under its command lock before toggling.
Final cleaning, standby, and unknown states block both power commands.
In alarm or alarm memory, the thermostat shows Heat mode with an Off action
so you can turn it off to reset the alarm, including from HomeKit. Wait for
final cleaning to finish before turning the stove on again.

The stove acknowledges a power command at once but reports the new power state
only when its start or shutdown sequence begins, often a minute or more later.
The thermostat reads the power state every 10 seconds while a command is
pending. Once the stove acknowledges the command, the thermostat shows the
requested mode until the reported state changes or the command times out.
During an acknowledged alarm reset, it stays in Off mode while the board
reports either alarm state, up to the confirmation timeout. Awaiting flame,
lighting, or running confirms a start; final cleaning or off confirms a
shutdown or alarm reset. While awaiting flame, the thermostat shows
`preheating`.

Because the power command is a toggle, a repeated command is ignored and a
conflicting one is rejected while the outcome is uncertain, even if the stove
did not acknowledge the command. The guard clears automatically when the
board confirms the request. An alarm also ends a pending start or an
acknowledged shutdown from a non-alarm state. A pending reset stays guarded
while the alarm is still reported.

If an alarm ends the command or the command is still unconfirmed after
3 minutes, the thermostat shows the reported state and raises a persistent
notification. After a timeout, it keeps polling and guarding the toggle.
The guard persists when the integration reloads or its options change. To
reset it manually, check the stove first, then press **Clear pending power
command** on the device's diagnostics. The button sends no stove command.

## Diagnostics and troubleshooting

Last alarm, ignition count, and the two hour counters are diagnostic sensors.
There is no downloadable diagnostics file. For a support issue, share the
entity readings and relevant **Settings → System → Logs** entries with
private addresses and identifiers removed.

- **Setup cannot connect:** Confirm that Home Assistant can reach the stove's
  local HTTP interface. Check the configured hostname or address and port.
- **Entities are unavailable:** A failed poll makes them unavailable until a
  successful poll. Check the network and whether the configured address has changed.
- **Power or speed reads zero while the stove is off:** The client reports zero
  for stale power, flue temperature, and fan speed readings when the stove is
  off or reports an unknown power state.
- **A fan setting is missing or rejected:** The firmware may have reported an
  unsupported fan value. A channel cannot be changed if the other channel's
  value cannot be preserved.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for local checks and [CHANGELOG.md](CHANGELOG.md)
for release notes. Report vulnerabilities privately as described in
[SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE).
