# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project uses
[Semantic Versioning](https://semver.org/).

## [1.3.0]

### Added

- Accept an optional installer PIN to expose writable technical settings and
  read-only technical diagnostics. Requires aiopelletstove 1.4.0.
  Control panel lock and air channeling remain numeric until their mode meanings
  are confirmed. Extra register units are deferred until they can be verified.

## [1.2.0]

### Added

- Turn off the thermostat to reset an alarm or alarm memory. The thermostat
  shows Heat mode with an Off action before the reset and switches to Off mode
  once the stove acknowledges it. Turning on is blocked while the alarm is
  present. Requires aiopelletstove 1.3.0.

### Fixed

- Confirm shutdown when the board reports final cleaning or off, avoiding a
  false timeout during normal cleaning.

## [1.1.1]

### Fixed

- Refresh live stove state with aiopelletstove 1.2.0. Refresh preferences and
  diagnostic counters at startup and every five minutes. After a failed full
  refresh, routine polls resume using the last cached values.
- Treat both awaiting-flame states as active ignition so normal igniter
  power does not raise a mismatch and a confirmed start does not time out.

## [1.1.0]

### Added

- Optionally compare the board's reported state with a smart plug's measured
  power. A sustained mismatch creates a repair and turns on the Board state
  mismatch diagnostic.
- Add a diagnostic button to clear a pending power command locally after
  checking the stove.

### Fixed

- Keep checking the stove after a lost toggle acknowledgement. A rejected
  toggle or a failed read before dispatch does not delay another attempt.
- Keep guarding power toggles after a confirmation timeout and across reloads.
  Intermediate board states no longer release the guard.
- Convert external power readings from supported units to watts before
  checking for a board state mismatch.
- Show standby as heat mode with an idle action, and keep a direct power
  confirmation visible until a newer poll arrives.

## [1.0.1]

### Changed

- Show the requested on or off mode right after a power command, until the
  stove reports the change. Read the power state every 10 seconds while a
  command is pending, and notify on an alarm or if the stove does not confirm
  within 3 minutes.
- Send at most one power toggle at a time: ignore a repeated power command and
  reject a conflicting one while a change is pending, including across reloads.
- Send no power toggle during final cleaning, standby, an alarm, or an unknown
  state, and explain why. Requires aiopelletstove 1.1.0.

## [1.0.0]

### Added

- Local thermostat and power presets, standby and buzzer preferences, and fan controls.
- Temperature, power, fan, alarm, and operating counter entities.
- Marketplace and HACS installation, local brand assets, and a release archive.

### Fixed

- Use the Wi-Fi module MAC as device identity when the local identity endpoint
  provides it. Update the connection address without replacing existing entities.

[1.3.0]: https://github.com/voluzi/ha-pstove/releases/tag/v1.3.0
[1.2.0]: https://github.com/voluzi/ha-pstove/releases/tag/v1.2.0
[1.1.1]: https://github.com/voluzi/ha-pstove/releases/tag/v1.1.1
[1.1.0]: https://github.com/voluzi/ha-pstove/releases/tag/v1.1.0
[1.0.1]: https://github.com/voluzi/ha-pstove/releases/tag/v1.0.1
[1.0.0]: https://github.com/voluzi/ha-pstove/releases/tag/v1.0.0
