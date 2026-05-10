# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- `VaillantClient` now caches the system snapshot from `get_systems()` for a
  configurable TTL (default 30 s). A multi-tool conversation turn (e.g.
  `get_status` + `get_devices` + `get_diagnostics`) now triggers exactly one
  `/homes` + `system` + `currentSystem` round-trip instead of one per tool —
  cuts API load by roughly a factor of three. Cache is invalidated on re-auth.

### Fixed
- `vaillant_get_energy_report` now finds heat-generator devices via
  `system.devices` (a list of properly parsed `Device` objects). Previously it
  walked `system.current_system` with `getattr`, but `current_system` is a
  plain dict — so attribute access always returned `None` and `per_device` was
  empty against the live API. A test now reproduces the live shape.
- `vaillant_get_energy_report` now reads `DeviceData.energy_type` (the field
  myPyllant maps the API's `energyType` to). The previous code read
  `value_type`, which is only populated on the request-side seed entries — on
  live response buckets it is `None`, so every bucket was bucketed as
  `UNKNOWN` and all three energy fields stayed at 0.0.
- `vaillant_get_energy_report` now treats missing `unit` as **Wh** (which is
  what the EMF buckets endpoint actually returns) and converts to kWh.
  Previously the converter only fired when `unit` was explicitly `wh`, which
  the live API never sets, so values would have been off by 1000× had the
  earlier bugs not also zeroed them out. Explicit `kwh`/`mwh` units are
  honored.

### Known limitations
- `get_status` returns `None` for missing/failed sub-fields rather than emitting
  a top-level `partial: true` marker (spec §10). Acceptable for v0.1.0 because
  myPyllant's `get_systems()` is a single call — partial failure mostly applies
  to the future write-tools and to `get_data_by_device` aggregation, where
  Task 17 already isolates per-device failures.
- `VaillantClient.run_with_reauth` exists but is not yet called from the tool
  dispatch paths in `server.py`; an auth error mid-call will surface as
  `VaillantAuthError` instead of triggering a transparent re-login retry.
  Workaround: restart the server. To be wired in v0.2.

## [0.1.0] - 2026-05-09

### Added
- Read-only MCP server wrapping `myPyllant`.
- Four tools: `vaillant_get_status`, `vaillant_get_devices`,
  `vaillant_get_energy_report`, `vaillant_get_diagnostics`.
- Long-lived `MyPyllantAPI` session with race-safe re-authentication and
  jittered exponential backoff for transient errors.
- Per-tool TTL response cache that never caches failures.
- `SecretRedactor` log filter scrubbing credentials, tokens, serials, UUIDs.
- Home-timezone aware time ranges (today/yesterday/week/month/year/custom).
- Graceful shutdown via SIGINT/SIGTERM and `atexit`.
- README, LICENSE (MIT), CONTRIBUTING, SECURITY, manifest, Claude Desktop
  snippet, GitHub Actions CI matrix (Python 3.10–3.13), Dependabot config.
