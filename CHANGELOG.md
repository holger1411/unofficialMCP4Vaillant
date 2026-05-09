# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Known limitations
- `get_status` returns `None` for missing/failed sub-fields rather than emitting
  a top-level `partial: true` marker (spec §10). Acceptable for v0.1.0 because
  myPyllant's `get_systems()` is a single call — partial failure mostly applies
  to the future write-tools and to `get_data_by_device` aggregation, where
  Task 17 already isolates per-device failures.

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
