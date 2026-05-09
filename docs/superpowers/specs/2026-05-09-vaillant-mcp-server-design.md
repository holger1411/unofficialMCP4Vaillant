# vaillantMCP — Design Spec

**Date:** 2026-05-09
**Status:** Approved for implementation planning
**Scope:** v1 — read-only MCP server wrapping `myPyllant`

## 1. Goal

Build an open-source Python MCP (Model Context Protocol) server that lets MCP-capable AI assistants (Claude Desktop, etc.) query a Vaillant heat pump via the user's MyVaillant account credentials. v1 is **read-only**: status, hardware inventory, energy reports, diagnostics. Write/control operations are explicitly out of scope and reserved for v2.

The project will be released on GitHub under MIT license. README, code, and comments are English. Anyone owning a Vaillant / Saunier Duval / Bulex / Glow-worm heat pump must be able to install and use it.

## 2. Background

The MyVaillant cloud API is reverse-engineered by the [`myPyllant`](https://github.com/signalkraft/mypyllant) project (signalkraft, MIT, async, Python 3.10–3.13). A live probe against the user's `aroTHERM plus` + `uniTOWER plus` system (controller VR 921) confirmed the library returns: outdoor/room/DHW temperatures, water pressure, heating circuit state, per-device per-operation_mode energy series (`CONSUMED_ELECTRICAL_ENERGY`, `EARNED_ENVIRONMENT_ENERGY`, `HEAT_GENERATED`), schedules, holiday config, heating curve, diagnostic codes.

This project is **not affiliated with Vaillant Group**. The underlying API is undocumented and may change without notice.

## 3. Non-goals (v1)

- Write/control operations (setpoint changes, holiday mode, DHW boost, schedule edits) — v2.
- Local-network access (eBUS, ebusd) — out of scope, MyVaillant cloud only.
- Home Assistant integration — that is what `mypyllant-component` already provides.
- Multi-user / shared-host deployment with credential management beyond `.env` — desktop-first.

## 4. Repository layout

```
vaillantMCP/
├── .env.example
├── .gitignore                        # excludes .env, .venv, caches
├── LICENSE                           # MIT
├── README.md                         # English; install + Claude Desktop setup + credits
├── SECURITY.md                       # responsible-disclosure contact
├── CONTRIBUTING.md
├── CHANGELOG.md                      # Keep-a-Changelog format
├── manifest.json                     # tool + config schema for MCP catalogues
├── claude_desktop_config_snippet.json
├── pyproject.toml                    # build + tool config
├── requirements.txt                  # runtime
├── requirements-dev.txt              # pytest, ruff, mypy
├── .github/
│   ├── workflows/ci.yml              # lint + unit tests on push/PR
│   └── dependabot.yml                # weekly pip + actions updates
├── scripts/probe.py                  # connectivity probe (already exists)
├── tests/
│   ├── fixtures/                     # pinned sample responses from probe
│   ├── test_formatters.py
│   ├── test_cache.py
│   ├── test_client_reauth.py
│   └── test_integration.py           # marked @pytest.mark.integration, opt-in
└── src/vaillant_mcp_server/
    ├── __init__.py
    ├── __main__.py                   # python -m vaillant_mcp_server
    ├── server.py                     # MCP tool registration + dispatch
    ├── config.py                     # env-var parsing, validation
    ├── vaillant/
    │   ├── __init__.py
    │   ├── client.py                 # VaillantClient: session mgmt, reauth, retry
    │   ├── formatters.py             # raw myPyllant objects → flat LLM dicts
    │   └── timeranges.py             # today/yesterday/week/... in home timezone
    ├── cache/
    │   └── manager.py                # TTL cache, never-cache-failures, key derivation
    └── utils/
        ├── errors.py                 # VaillantAuth/Connection/RateLimit/NotFound
        └── logging.py                # stderr handler + secret redactor
```

## 5. Configuration

All via environment variables, documented in `manifest.json` and `.env.example`.

| Variable | Required | Default | Description |
|---|---|---|---|
| `VAILLANT_USERNAME` | yes | — | MyVaillant account email |
| `VAILLANT_PASSWORD` | yes | — | MyVaillant account password |
| `VAILLANT_BRAND` | no | `vaillant` | One of `vaillant`, `sdbg`, `bulex`, `glow-worm` |
| `VAILLANT_COUNTRY` | no | `germany` | Country slug as accepted by `myPyllant.const.COUNTRIES` |
| `VAILLANT_DEFAULT_SYSTEM_ID` | no | _empty_ | Forces a specific system; if empty and >1 system exists, tools require explicit `system_id` |
| `VAILLANT_CACHE_ENABLED` | no | `true` | Disable for debugging |
| `VAILLANT_LOG_LEVEL` | no | `INFO` | DEBUG / INFO / WARNING / ERROR |

## 6. Tools (read-only, v1)

All four tools accept an optional `system_id` parameter. Resolution order:
1. Explicit `system_id` parameter wins.
2. Otherwise `VAILLANT_DEFAULT_SYSTEM_ID` env-var if set.
3. Otherwise the first system returned by `get_systems()`.

In cases 2 and 3, when more than one system exists, the response includes a top-level `available_systems: [{id, name}]` field and an `active_system_id` so the user/LLM can see what was picked and override next call.

Every nested entity (zone, heating circuit, DHW, ventilation, device) carries stable identifiers in the output: `index` and human-readable `name` where the API exposes one. Units are encoded in key names (`outdoor_temperature_c`, `system_water_pressure_bar`, `consumed_electrical_energy_kwh`). Timestamps are ISO-8601 with timezone.

### 6.1 `vaillant_get_status`
Current snapshot. No parameters except optional `system_id`.
Returns: `outdoor_temperature_c`, `outdoor_temperature_24h_avg_c`, `system_water_pressure_bar`, `energy_manager_state`, `system_off`; arrays of `zones`, `heating_circuits`, `domestic_hot_water`, `ventilation`. Each entity has its own `_errors` field if its sub-call partially failed (see §10).

### 6.2 `vaillant_get_devices`
Static hardware. Returns: `home_name`, `country_code`, `controller_model`, `firmware_version`, `online_state`, `address` (`street`, `city`, `postal_code`, `country_code` — full address as returned by the API), `devices: [{device_uuid, device_type, product_name, serial, article_number, ebus_id, first_data_iso, last_data_iso}]`. Note: address and serial numbers will appear in the LLM's context as soon as the tool is called; users who share transcripts publicly should be aware.

### 6.3 `vaillant_get_energy_report`
Parameters:
- `time_range`: `today` | `yesterday` | `week` | `month` | `year` | `custom`
- `start_date`, `end_date`: ISO-8601 dates, required if `time_range=custom`
- `device_uuid`: optional, restricts to one device
- `resolution`: `hour` | `day` | `month` (default depends on range)

Time ranges are resolved against the **home timezone** (from `system.home.timezone`), not the host. Returns per device × operation_mode (`HEATING`, `DOMESTIC_HOT_WATER`):
- `consumed_electrical_energy_kwh`
- `earned_environment_energy_kwh`
- `heat_generated_kwh`
- `cop_estimate` (= heat_generated / consumed_electrical), with explicit `cop_estimate_quality: "ok" | "low_data" | "buckets_misaligned" | "denominator_near_zero"`. When quality is not `"ok"`, the field carries `null` and the quality flag explains why. The response includes a top-level note describing how `cop_estimate` is derived and that it is an approximation, not a measured COP.

Plus `totals` aggregating across devices.

### 6.4 `vaillant_get_diagnostics`
Returns two clearly-named sub-objects:
- `engineering_config` (slow-changing): heating curve, min/max flow temp, bivalence points, hybrid control strategy, controller config
- `volatile_state` (changes user-driven): diagnostic trouble codes per device, holiday periods, special functions, schedule active-now summary

This split exists because the cache TTLs differ (see §8).

## 7. Auth & session

### 7.1 Lifecycle
- **Lazy login on first tool call**, not at server startup. This avoids login storms when `claude_desktop_config.json` is reloaded.
- A single module-level `VaillantClient` owns one `MyPyllantAPI` instance and one `aiohttp.ClientSession` (managed by myPyllant via the async-context-manager protocol).
- A signal handler (SIGTERM/SIGINT) and `atexit` hook ensure the `MyPyllantAPI` instance's async context is exited (either via its `__aexit__` or its documented close method, whichever the installed version exposes) so the `aiohttp.ClientSession` is closed cleanly. Without this, long-running stdio servers leak sockets and emit warnings on shutdown.

### 7.2 Concurrency model
- Tool calls do **not** acquire a lock for normal API operations — the underlying `aiohttp.ClientSession` is concurrency-safe and we want parallel reads.
- An `asyncio.Lock` (`_reauth_lock`) is held **only** during login and re-login. While held, new callers wait; in-flight callers continue against the existing API instance.

### 7.3 Re-auth (race-safe swap)
On `401`/`403`/`AuthenticationFailed`:
1. Capture the failing API instance reference (`old_api`).
2. Acquire `_reauth_lock`.
3. If the current API instance is still `old_api`, instantiate a fresh `MyPyllantAPI(...)`, login, swap it in. Otherwise (another coroutine already re-authenticated), reuse the new instance.
4. Release the lock.
5. Retry the original call **once** against the current instance.
6. Schedule `old_api` for deferred close: a background task that waits for in-flight calls referencing it to drain (tracked via a counter) before calling `aclose()`. In-flight callers therefore never see a closed session under their feet.

If re-auth itself fails (bad credentials, refresh token expired, Keycloak realm changed) → raise `VaillantAuthError` with actionable message; do not retry indefinitely.

### 7.4 Transient errors
For 5xx and `aiohttp.ClientConnectionError`/`asyncio.TimeoutError`: retry up to 3 times with exponential backoff (1s/2s/4s) **plus jitter** (±20%). For `429`: honor `Retry-After` header if present, otherwise back off 30s, max 2 retries. Distinct exception type `VaillantRateLimitError` so the LLM gets a clear signal.

## 8. Cache

`cachetools.TTLCache` per tool, keyed on `(tool_name, system_id, sorted-tuple(other_params))`. Single asyncio thread → no thread-safety concerns. Disabled by `VAILLANT_CACHE_ENABLED=false`.

| Cache bucket | TTL | Notes |
|---|---|---|
| `status` | 60 s | Heat pump state changes slowly; protects API against duplicate calls within one LLM turn |
| `devices` | 24 h | Hardware static, firmware updates rare |
| `energy_report` (historical buckets) | 5 min | Past data is immutable; current-day bucket re-fetched at TTL expiry |
| `diagnostics.engineering_config` | 24 h | Heating curve etc. user changes rarely |
| `diagnostics.volatile_state` | 0 (no cache) | Holiday/schedule/special-function status — must reflect what the user just did in the app |

**Never cached:** auth failures, `429` responses, transport errors, partial-failure payloads. Cache writes are gated on a "fully successful response" check.

## 9. Error handling

`utils/errors.py` defines:
- `VaillantAuthError` — credentials wrong, refresh token gone, realm rejected
- `VaillantConnectionError` — network/timeout
- `VaillantRateLimitError` — `429` from API or local backoff exhausted
- `VaillantNotFoundError` — unknown `system_id`/`device_uuid`; payload lists available IDs
- `VaillantApiError` — anything else from the upstream

Tools **raise these as MCP errors** (using the `mcp` SDK's error mechanism) rather than returning success-shaped `{"error": ...}` payloads. Reasoning: keeps client-side error handling and telemetry honest; success vs failure is unambiguous.

## 10. Partial-failure tolerance

In `get_status`, sub-calls (zone-fetch, DHW-fetch, energy-manager-state) are gathered with `asyncio.gather(..., return_exceptions=True)`. Any sub-call that raises is logged and produces an `_errors: ["..."]` field on its sub-section; the rest of the snapshot is still returned. The top-level response includes `partial: true` when any sub-section failed.

Same pattern for `get_energy_report` across multiple devices — one bad device does not zero the totals; it is excluded with a note.

## 11. Timezone semantics

`get_energy_report` resolves `today`/`yesterday`/`week`/`month`/`year` using the timezone exposed by the system (`system.home.timezone`, e.g. `Europe/Berlin`). `week` = ISO week starting Monday in that timezone. `month`/`year` = calendar boundaries in that timezone. DST transitions are handled by `zoneinfo`.

## 12. Logging

- All logging to **stderr** (MCP uses stdout for the JSON-RPC channel).
- A `SecretRedactor` filter scrubs known sensitive substrings before emit: `VAILLANT_USERNAME`, `VAILLANT_PASSWORD`, all serial numbers seen in responses, all `system_id` UUIDs, all `device_uuid`s, access/refresh tokens. Replaces with `***REDACTED***`.
- Default `INFO`. `DEBUG` adds request/response shapes (still redacted).

## 13. Dependencies

```
mcp>=1.0.0,<2
myPyllant>=0.9.8,<0.10        # tight upper bound; reverse-engineered API breaks easily
aiohttp>=3.9                  # transitive via myPyllant, pinned for safety
cachetools>=5.3,<6
python-dateutil>=2.8
```

Dev:
```
pytest>=7
pytest-asyncio>=0.23
pytest-cov
ruff
mypy
```

Python `>=3.10,<3.14` (matches myPyllant). The user's local box runs 3.14 — flag in README that 3.10–3.13 is required and recommend `pyenv`.

## 14. Tests

- **Unit** (`tests/`): formatter functions tested against pinned sample responses captured from `scripts/probe.py`. Cache TTL behavior. Re-auth race (mock `MyPyllantAPI`, simulate concurrent 401s). Timezone edge cases (DST, week boundaries). Error mapping.
- **Smoke** (`scripts/probe.py`): unchanged; doubles as manual smoke test against real API.
- **Integration** (`tests/test_integration.py`): marked `@pytest.mark.integration`. Skipped by default. Runs against real API when `.env` is present and `pytest -m integration` is used. Not in CI default.
- **CI** (`.github/workflows/ci.yml`): ruff, mypy, pytest (unit only). On push and PR. Matrix Python 3.10–3.13. No credentials, no live calls.

## 15. Open-source readiness

- `LICENSE` — MIT.
- `README.md` — English. Sections: Features / Disclaimer (unofficial reverse-engineered API, not affiliated with Vaillant) / Prerequisites / Installation / Configuration (.env + Claude Desktop snippet) / Available Tools (table) / Architecture (one paragraph) / Credits / License.
- `Credits` block prominently names: signalkraft/mypyllant (link to repo + PyPI), MCP project, polestar-mcp pattern reference.
- `SECURITY.md` — points to GitHub's Private Vulnerability Reporting (Security tab → "Report a vulnerability"). Lists scope (credentials handled, cache contents, log redaction) and what qualifies. No email address; PVR must be enabled in repo settings on first push.
- `CONTRIBUTING.md` — dev setup, run tests, code style (ruff, mypy), how to capture new probe fixtures.
- `CHANGELOG.md` — Keep-a-Changelog format, starts at `[Unreleased]`.
- `.github/dependabot.yml` — weekly updates for pip + github-actions ecosystems.
- `manifest.json` — schema for MCP server catalogues; mirrors the tool list and config above.

## 16. Out of scope for v1 (future work)

- Write/control tools (`vaillant_set_quick_veto_temperature`, `vaillant_set_dhw_boost`, `vaillant_set_holiday`, …).
- `vaillant_get_devices` exposed as MCP **Resource** instead of Tool (more idiomatic for static reference data).
- Keyring-backed credential storage.
- Localization of tool descriptions.
- Yearly-report tool (`get_yearly_reports`) — superset can be derived from `get_energy_report` with `time_range=year`.
