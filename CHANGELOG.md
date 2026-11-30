# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [1.3.0] - 2026-11-30

### Added
- **Automatic restore** of shed loads, LIFO order, with three modes: `off`, `timed` (after a delay) and `smart` (when there is enough headroom for the load, for a stable time).
- Minimum off time, safety margin and anti-flapping: a load shed again within 5 minutes of being restored counts as a failed attempt, with exponential backoff; after the maximum attempts its automatic restore is suspended.
- Per-device **manual restore only** flag: those loads are shed normally but never turned back on automatically (card, notification and logbook say so).
- Load power estimated from the drop in total consumption when no device power sensor is available.
- **Direct notifications** to notify entities, legacy notify services (e.g. Companion app) and a persistent Home Assistant notification, listing the shed loads.
- **Logbook descriptions**: readable entries linked to the load (e.g. "Oven — shed by AvoidBlackout (1800 W): consumption 3400 W, threshold 3300 W").
- **Device triggers**: load shed, load restored, overload started/ended, restore suspended.
- New entities: `sensor.avoidblackout_shed_loads`, `binary_sensor.avoidblackout_overload`, `event.avoidblackout_activity`, `select.avoidblackout_restore_mode`.
- New bus events `avoidblackout_*`; the legacy `powermanager_load_shedding` event is kept and now includes `name` and `shed_loads`.
- New service `avoidblackout.restore_loads` (all loads or selected ones).
- The list of shed loads is persisted and survives restarts.
- Card: per-load power, time and restore button, restore countdown / required headroom, "Restore all" actually turns loads back on.
- Options flow reorganised as a menu (General, Automatic restore, Notifications, Reorder).
- Blueprint: lists shed loads and can notify on restore.
- Test suite (pytest) and a Docker-based development environment with a simulated electrical system.

### Changed
- The list of shed loads is no longer cleared when consumption goes back under the threshold.
- `reset_history` only forgets shed loads (use `restore_loads` to turn them back on).
- Services apply to all instances when `entry_id` is not given (previously: the first one).
- Debounce implemented with Home Assistant timers instead of asyncio tasks.

### Fixed
- A power sensor going `unavailable` no longer counts as 0 W (its last known value is used).
- Test mode no longer "sheds" the same device over and over.
- The confirmation step of the config flow was never shown.
- The status sensor now belongs to the AvoidBlackout device.
- The card URL used for cache-busting includes the manifest version and the file modification time.
- After the last shed, the state goes back to `monitoring` immediately instead of waiting another debounce.

### Upgrade notes
- Existing installations keep **automatic restore off**: enable it from *Configure → Automatic restore* or from `select.avoidblackout_restore_mode`.

---

## [1.1.3] - 2026-03-09

### Fixed
- Added `frontend` and `http` to `manifest.json` dependencies to fix "Custom element doesn't exist: avoidblackout-card" error caused by a race condition during Home Assistant startup.
- Aligned JS version parameter in `__init__.py` with the actual manifest version.

---

## [1.1.0] - 2026-02-19

### Added
- New `number` entities (`max_threshold`, `debounce_time`) to configure the integration live from the HA dashboard, without restarting.
- `update_threshold()` and `update_debounce()` methods on `PowerManager` to apply changes at runtime without a full reload.
- Smart listener in `__init__.py`: applies threshold/debounce changes in real time; performs a full reload only when power sensors or managed devices change.
- New `reorder` step in `OptionsFlow`: allows drag-and-drop style reordering of managed devices via dropdown slots (`pos_0`, `pos_1`, …).
- "Reorder devices" toggle in the options form to access the new reorder step.
- IT/EN translations for the new `number` entities.
- Generic `invalid_input` error message in `strings.json`.
- README: added documentation on the `is_over_threshold` automation trigger and a new section on live threshold configuration via the dashboard.

### Fixed
- Options flow validation now shows the correct specific error for each field (sensors, threshold, debounce, devices) instead of the generic `invalid_input` message.

---

## [1.0.6] - 2026-02-18

### Added
- Images and initial translations added to the integration.
- Card (`avoidblackout-card.js`) updated and registered for HA frontend caching.
- `hacs.json` and `manifest.json` configured for HACS compatibility.
- Comprehensive `README.md` with setup and usage instructions for the card and blueprint.
- Blueprints moved to the correct location for HACS discovery.

---

## [1.0.0] - 2026-02-17

### Added
- Initial release of the AvoidBlackout integration.
- Power monitoring via configurable power sensor entities.
- Automatic load shedding when power exceeds the configured threshold.
- Configurable debounce time to avoid flapping.
- Test mode to simulate actions without actually turning off devices.
- Config flow and options flow for full UI-based setup.
- Status sensor (`sensor.avoidblackout_status`) with `is_over_threshold` attribute for automations.
- `reset_history` service to clear the history of turned-off devices.

---

[Unreleased]: https://github.com/davpirelli/avoidblackout/compare/v1.3.0...HEAD
[1.3.0]: https://github.com/davpirelli/avoidblackout/compare/v1.2.1...v1.3.0
[1.1.3]: https://github.com/davpirelli/avoidblackout/compare/v1.1.0...v1.1.3
[1.1.0]: https://github.com/davpirelli/avoidblackout/compare/v1.0.6...v1.1.0
[1.0.6]: https://github.com/davpirelli/avoidblackout/compare/v1.0.0...v1.0.6
[1.0.0]: https://github.com/davpirelli/avoidblackout/releases/tag/v1.0.0
