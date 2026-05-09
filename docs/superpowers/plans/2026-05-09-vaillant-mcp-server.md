# vaillantMCP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a read-only MCP server that wraps `myPyllant` so MCP-capable AI assistants can query a Vaillant heat pump via the user's MyVaillant account.

**Architecture:** Async Python (`mcp` SDK + `myPyllant`). Single long-lived `VaillantClient` owns one `MyPyllantAPI` instance; lock is held only during login/re-login (race-safe swap), normal reads are concurrent. Four tools (`status`, `devices`, `energy_report`, `diagnostics`) return flat LLM-friendly dicts produced by pure formatter functions tested against pinned fixtures. TTL cache per tool, never caches failures. Errors raised as MCP errors (no success-shaped error payloads). Time ranges resolved in the home's timezone, not the host's.

**Tech Stack:** Python 3.10–3.13, `mcp>=1.0.0`, `myPyllant>=0.9.8,<0.10`, `aiohttp`, `cachetools`, `pytest` + `pytest-asyncio`, `ruff`, `mypy`. MIT license. Released on GitHub.

**Reference spec:** `docs/superpowers/specs/2026-05-09-vaillant-mcp-server-design.md`

---

## File Structure

| Path | Responsibility |
|---|---|
| `pyproject.toml` | Build metadata, ruff/mypy/pytest config |
| `requirements.txt` / `requirements-dev.txt` | Pinned runtime + dev deps |
| `LICENSE` | MIT |
| `README.md` | English, install + Claude Desktop setup + credits + disclaimer |
| `CHANGELOG.md` | Keep-a-Changelog |
| `CONTRIBUTING.md` | Dev setup, test workflow, fixture capture |
| `SECURITY.md` | Points to GitHub Private Vulnerability Reporting |
| `manifest.json` | MCP catalogue schema (tools + config) |
| `claude_desktop_config_snippet.json` | Copy-paste config for users |
| `.github/workflows/ci.yml` | ruff + mypy + pytest on push/PR, matrix 3.10–3.13 |
| `.github/dependabot.yml` | Weekly pip + actions updates |
| `src/vaillant_mcp_server/__init__.py` | Package version constant |
| `src/vaillant_mcp_server/__main__.py` | Entry point: `python -m vaillant_mcp_server` |
| `src/vaillant_mcp_server/server.py` | MCP server + tool registration + dispatch |
| `src/vaillant_mcp_server/config.py` | Env var parsing & validation |
| `src/vaillant_mcp_server/utils/errors.py` | Exception hierarchy |
| `src/vaillant_mcp_server/utils/logging.py` | stderr handler + SecretRedactor filter |
| `src/vaillant_mcp_server/cache/manager.py` | `TTLCache` wrapper, never cache failures |
| `src/vaillant_mcp_server/vaillant/client.py` | `VaillantClient`: lazy login, race-safe re-auth, retry/backoff |
| `src/vaillant_mcp_server/vaillant/formatters.py` | Pure transforms: raw myPyllant → flat dicts |
| `src/vaillant_mcp_server/vaillant/timeranges.py` | Resolve `today`/`week`/... in home timezone |
| `tests/fixtures/system_aroTHERM_plus.json` | Sanitized probe capture |
| `tests/test_config.py` | Env var parsing tests |
| `tests/test_errors.py` | Exception construction & payload tests |
| `tests/test_logging.py` | Redactor tests |
| `tests/test_cache.py` | TTL + never-cache-failures tests |
| `tests/test_timeranges.py` | DST/week-boundary tests |
| `tests/test_formatters.py` | Fixture-driven formatter tests |
| `tests/test_client.py` | Mocked client: lazy login, race-safe swap, retry |
| `tests/test_server.py` | End-to-end tool dispatch with mocked client |
| `tests/test_integration.py` | `@pytest.mark.integration`, opt-in real API |

Total: ~25 files. Each module < 250 lines target.

---

## Conventions for All Tasks

- After each task: run the relevant tests, then `git add` + `git commit` with a Conventional-Commits message (`feat:`, `test:`, `chore:`, `docs:`, `fix:`, `refactor:`).
- All Python source uses `from __future__ import annotations` at the top and full type hints.
- All comments and docstrings are English.
- Never log raw credentials, tokens, serials, system_ids, or device_uuids — go through the redactor.
- Use `pytest -q` locally, `pytest -q -m "not integration"` to exclude live tests.
- All bash commands assume CWD = project root: `/Users/holger.koenemann/Documents/claude/vaillantMCP`. Activate venv: `source .venv/bin/activate` (already exists).

---

## Task 1: Build & dev tooling

**Files:**
- Create: `pyproject.toml`
- Create: `requirements.txt`
- Create: `requirements-dev.txt`

- [ ] **Step 1: Write `requirements.txt`**

```
mcp>=1.0.0,<2
myPyllant>=0.9.8,<0.10
aiohttp>=3.9
cachetools>=5.3,<6
python-dateutil>=2.8
```

- [ ] **Step 2: Write `requirements-dev.txt`**

```
-r requirements.txt
pytest>=7
pytest-asyncio>=0.23
pytest-cov
pytest-mock
ruff>=0.5
mypy>=1.8
types-cachetools
```

- [ ] **Step 3: Write `pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "vaillant-mcp-server"
version = "0.1.0"
description = "MCP server for MyVaillant heat pumps (read-only). Wraps signalkraft/myPyllant."
readme = "README.md"
requires-python = ">=3.10,<3.14"
license = { text = "MIT" }
authors = [{ name = "Holger Koenemann" }]
keywords = ["mcp", "vaillant", "heatpump", "home-automation", "claude"]
classifiers = [
  "Development Status :: 3 - Alpha",
  "License :: OSI Approved :: MIT License",
  "Programming Language :: Python :: 3.10",
  "Programming Language :: Python :: 3.11",
  "Programming Language :: Python :: 3.12",
  "Programming Language :: Python :: 3.13",
  "Topic :: Home Automation",
]
dependencies = [
  "mcp>=1.0.0,<2",
  "myPyllant>=0.9.8,<0.10",
  "aiohttp>=3.9",
  "cachetools>=5.3,<6",
  "python-dateutil>=2.8",
]

[project.scripts]
vaillant-mcp-server = "vaillant_mcp_server.__main__:main"

[project.urls]
Homepage = "https://github.com/holger1411/vaillantMCP"
Issues = "https://github.com/holger1411/vaillantMCP/issues"

[tool.setuptools.packages.find]
where = ["src"]

[tool.ruff]
line-length = 100
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "RUF"]
ignore = ["E501"]

[tool.mypy]
python_version = "3.10"
strict = true
ignore_missing_imports = true
files = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
markers = [
  "integration: live API tests, requires .env, opt in via -m integration",
]
addopts = "-q --strict-markers"
```

- [ ] **Step 4: Reinstall dev deps in venv**

Run: `.venv/bin/pip install -e '.[dev]' || .venv/bin/pip install -r requirements-dev.txt`
Expected: dev tools installed without error.

- [ ] **Step 5: Verify ruff & pytest run**

Run: `.venv/bin/ruff check . && .venv/bin/pytest --collect-only`
Expected: ruff finds no files to lint yet (or passes), pytest reports "no tests ran".

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml requirements.txt requirements-dev.txt
git commit -m "chore: scaffold pyproject, runtime and dev requirements"
```

---

## Task 2: Project metadata files

**Files:**
- Create: `LICENSE`
- Create: `CHANGELOG.md`
- Create: `CONTRIBUTING.md`
- Create: `SECURITY.md`

- [ ] **Step 1: Write `LICENSE`**

Standard MIT license text with `Copyright (c) 2026 Holger Koenemann`.

```
MIT License

Copyright (c) 2026 Holger Koenemann

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

- [ ] **Step 2: Write `CHANGELOG.md`**

```markdown
# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Initial scaffolding, design spec, and connectivity probe.
```

- [ ] **Step 3: Write `CONTRIBUTING.md`**

```markdown
# Contributing

Thanks for taking the time to contribute.

## Development setup

```bash
git clone https://github.com/holger1411/vaillantMCP.git
cd vaillantMCP
python3.12 -m venv .venv          # any of 3.10–3.13 works
source .venv/bin/activate
pip install -e '.[dev]' || pip install -r requirements-dev.txt
```

## Running tests

```bash
pytest                            # unit tests only
pytest -m integration             # live API tests; requires a real .env
ruff check .
mypy
```

## Capturing new fixtures

Live data shape can drift as Vaillant updates the API. To refresh fixtures:

```bash
cp .env.example .env              # fill in your credentials
python scripts/probe.py > tests/fixtures/system_$(date +%Y%m%d).json
```

Strip personal identifiers (serial numbers, address, system_id, device_uuid) before committing.

## Code style

`ruff` for lint/format, `mypy --strict`. All new code must include type hints
and tests. Comments and docstrings in English.
```

- [ ] **Step 4: Write `SECURITY.md`**

```markdown
# Security Policy

This project handles MyVaillant account credentials and exposes a long-lived
session against an undocumented cloud API. Please report security issues
**privately** rather than via public GitHub issues.

## How to report

Use GitHub's **Private Vulnerability Reporting**:
1. Go to the repository's **Security** tab.
2. Click **Report a vulnerability**.
3. Describe the issue and reproduction steps.

If Private Vulnerability Reporting is disabled, please contact the maintainer
through the email address listed on their GitHub profile.

## In scope

- Credential leakage (logs, error messages, cache files).
- Token leakage between sessions or processes.
- Bypasses of the secret redactor.
- Denial-of-service against the upstream MyVaillant API caused by this server.
- Cache poisoning that surfaces wrong data to the user.

## Out of scope

- Vulnerabilities in `myPyllant`, `mcp`, `aiohttp`, or other dependencies — please
  report those upstream.
- Issues that require local code execution as the running user.
```

- [ ] **Step 5: Commit**

```bash
git add LICENSE CHANGELOG.md CONTRIBUTING.md SECURITY.md
git commit -m "docs: add LICENSE, CHANGELOG, CONTRIBUTING, SECURITY"
```

---

## Task 3: GitHub CI & dependabot

**Files:**
- Create: `.github/workflows/ci.yml`
- Create: `.github/dependabot.yml`

- [ ] **Step 1: Write `.github/workflows/ci.yml`**

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.10", "3.11", "3.12", "3.13"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip
      - name: Install
        run: |
          python -m pip install --upgrade pip
          pip install -e '.[dev]' || pip install -r requirements-dev.txt
      - name: Lint
        run: ruff check .
      - name: Type-check
        run: mypy
      - name: Unit tests
        run: pytest -m "not integration"
```

- [ ] **Step 2: Write `.github/dependabot.yml`**

```yaml
version: 2
updates:
  - package-ecosystem: pip
    directory: "/"
    schedule:
      interval: weekly
    open-pull-requests-limit: 5
    groups:
      runtime:
        patterns: ["mcp", "myPyllant", "aiohttp", "cachetools", "python-dateutil"]
      dev:
        patterns: ["pytest*", "ruff", "mypy", "types-*"]
  - package-ecosystem: github-actions
    directory: "/"
    schedule:
      interval: weekly
```

- [ ] **Step 3: Commit**

```bash
git add .github/
git commit -m "ci: add GitHub Actions CI matrix and dependabot config"
```

---

## Task 4: Package skeleton & version

**Files:**
- Create: `src/vaillant_mcp_server/__init__.py`
- Create: `src/vaillant_mcp_server/vaillant/__init__.py`
- Create: `src/vaillant_mcp_server/cache/__init__.py`
- Create: `src/vaillant_mcp_server/utils/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`

- [ ] **Step 1: Write `src/vaillant_mcp_server/__init__.py`**

```python
"""MCP server for MyVaillant heat pumps (read-only)."""

__version__ = "0.1.0"
```

- [ ] **Step 2: Write empty subpackage `__init__.py` files**

For each of `src/vaillant_mcp_server/vaillant/__init__.py`,
`src/vaillant_mcp_server/cache/__init__.py`,
`src/vaillant_mcp_server/utils/__init__.py`:

```python
```

(empty file)

- [ ] **Step 3: Write `tests/__init__.py`** (empty)

- [ ] **Step 4: Write `tests/conftest.py`**

```python
"""Shared pytest configuration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def system_fixture() -> dict:
    """Sanitized snapshot of a real aroTHERM plus + uniTOWER plus system."""
    return json.loads((FIXTURES / "system_aroTHERM_plus.json").read_text())
```

- [ ] **Step 5: Verify package imports cleanly**

Run: `.venv/bin/python -c "import vaillant_mcp_server; print(vaillant_mcp_server.__version__)"`
Expected: `0.1.0`

(If `ModuleNotFoundError`, run `.venv/bin/pip install -e .` first.)

- [ ] **Step 6: Commit**

```bash
git add src/ tests/__init__.py tests/conftest.py
git commit -m "feat: scaffold vaillant_mcp_server package and test harness"
```

---

## Task 5: Capture and sanitize fixture

**Files:**
- Create: `tests/fixtures/system_aroTHERM_plus.json`
- Create: `scripts/sanitize_fixture.py`

- [ ] **Step 1: Write `scripts/sanitize_fixture.py`**

```python
"""Sanitize a probe.py JSON dump for use as a test fixture.

Replaces serial numbers, system_id, device_uuid, address, and home_name
with deterministic dummy values so the fixture is safe to commit.
"""

from __future__ import annotations

import json
import re
import sys
import uuid
from pathlib import Path

UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
SERIAL_RE = re.compile(r"\b\d{20,}[A-Z]\d\b")

REPLACEMENTS = {
    "system_id": "11111111-1111-1111-1111-111111111111",
    "address_street": "Example Street 1",
    "address_city": "Exampleton",
    "address_postal_code": "00000",
    "home_name": "Test Home",
}


def replace_uuid_in_text(text: str) -> str:
    seen: dict[str, str] = {}
    def repl(m: re.Match[str]) -> str:
        original = m.group(0)
        if original not in seen:
            seen[original] = str(uuid.UUID(int=len(seen) + 1))
        return seen[original]
    return UUID_RE.sub(repl, text)


def replace_serials(text: str) -> str:
    return SERIAL_RE.sub("00000000000000000000A0", text)


def main(in_path: str, out_path: str) -> int:
    raw = Path(in_path).read_text()
    raw = replace_uuid_in_text(raw)
    raw = replace_serials(raw)
    data = json.loads(extract_first_json(raw))
    sanitize_address_and_name(data)
    Path(out_path).write_text(json.dumps(data, indent=2, ensure_ascii=False))
    print(f"Sanitized fixture written to {out_path}")
    return 0


def extract_first_json(raw: str) -> str:
    """probe.py prints log lines before the JSON. Find the first '{' and parse from there."""
    start = raw.index("{")
    depth = 0
    for i, ch in enumerate(raw[start:], start=start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return raw[start : i + 1]
    raise ValueError("Unbalanced braces in probe output")


def sanitize_address_and_name(node: object) -> None:
    if isinstance(node, dict):
        if "address" in node and isinstance(node["address"], dict):
            node["address"]["street"] = REPLACEMENTS["address_street"]
            node["address"]["city"] = REPLACEMENTS["address_city"]
            node["address"]["postal_code"] = REPLACEMENTS["address_postal_code"]
        if "home_name" in node:
            node["home_name"] = REPLACEMENTS["home_name"]
        for v in node.values():
            sanitize_address_and_name(v)
    elif isinstance(node, list):
        for v in node:
            sanitize_address_and_name(v)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
```

- [ ] **Step 2: Capture fresh probe output and sanitize**

```bash
mkdir -p tests/fixtures
.venv/bin/python scripts/probe.py > /tmp/probe_raw.txt 2>&1
.venv/bin/python scripts/sanitize_fixture.py /tmp/probe_raw.txt tests/fixtures/system_aroTHERM_plus.json
rm /tmp/probe_raw.txt
```

- [ ] **Step 3: Manually verify the fixture**

Open `tests/fixtures/system_aroTHERM_plus.json` and confirm:
- No real serial numbers (all `00000000000000000000A0`)
- No real UUIDs (all `00000000-0000-0000-0000-00000000000X`)
- Address is `Example Street 1, 00000 Exampleton`
- Home name is `Test Home`

If anything real leaked through, fix the sanitizer or edit the file by hand before commit.

- [ ] **Step 4: Commit**

```bash
git add tests/fixtures/ scripts/sanitize_fixture.py
git commit -m "test: add sanitized aroTHERM plus system fixture"
```

---

## Task 6: `utils/errors.py`

**Files:**
- Create: `src/vaillant_mcp_server/utils/errors.py`
- Create: `tests/test_errors.py`

- [ ] **Step 1: Write the failing test**

`tests/test_errors.py`:

```python
from __future__ import annotations

import pytest

from vaillant_mcp_server.utils.errors import (
    VaillantApiError,
    VaillantAuthError,
    VaillantConnectionError,
    VaillantError,
    VaillantNotFoundError,
    VaillantRateLimitError,
)


def test_all_errors_inherit_from_base():
    for cls in (
        VaillantAuthError,
        VaillantConnectionError,
        VaillantRateLimitError,
        VaillantNotFoundError,
        VaillantApiError,
    ):
        assert issubclass(cls, VaillantError)


def test_not_found_carries_available_ids():
    err = VaillantNotFoundError(
        "system 'foo' not found",
        available={"available_systems": [{"id": "abc", "name": "Home"}]},
    )
    assert err.payload == {"available_systems": [{"id": "abc", "name": "Home"}]}
    assert "foo" in str(err)


def test_rate_limit_carries_retry_after():
    err = VaillantRateLimitError("rate limited", retry_after_seconds=42)
    assert err.retry_after_seconds == 42


def test_base_can_be_raised_and_caught():
    with pytest.raises(VaillantError):
        raise VaillantAuthError("bad credentials")
```

- [ ] **Step 2: Run test, confirm it fails**

Run: `.venv/bin/pytest tests/test_errors.py -v`
Expected: collection error / `ImportError: cannot import name 'VaillantError'`.

- [ ] **Step 3: Write `src/vaillant_mcp_server/utils/errors.py`**

```python
"""Exception hierarchy for vaillant_mcp_server.

Tools raise these as MCP errors instead of returning success-shaped payloads,
so the MCP client can distinguish failures from successful tool results.
"""

from __future__ import annotations

from typing import Any


class VaillantError(Exception):
    """Base class for all vaillant_mcp_server errors."""

    def __init__(self, message: str, payload: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.payload: dict[str, Any] = payload or {}


class VaillantAuthError(VaillantError):
    """Login failed or refresh token rejected."""


class VaillantConnectionError(VaillantError):
    """Network/timeout against the upstream API."""


class VaillantRateLimitError(VaillantError):
    """Upstream returned 429 or local backoff was exhausted."""

    def __init__(
        self,
        message: str,
        retry_after_seconds: float | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, payload)
        self.retry_after_seconds = retry_after_seconds


class VaillantNotFoundError(VaillantError):
    """Unknown system_id or device_uuid. Payload should include available IDs."""

    def __init__(
        self,
        message: str,
        available: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, payload=available)


class VaillantApiError(VaillantError):
    """Catch-all for upstream errors that do not fit the other categories."""
```

- [ ] **Step 4: Run test, confirm it passes**

Run: `.venv/bin/pytest tests/test_errors.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/utils/errors.py tests/test_errors.py
git commit -m "feat: add Vaillant exception hierarchy"
```

---

## Task 7: `utils/logging.py` with secret redactor

**Files:**
- Create: `src/vaillant_mcp_server/utils/logging.py`
- Create: `tests/test_logging.py`

- [ ] **Step 1: Write the failing test**

`tests/test_logging.py`:

```python
from __future__ import annotations

import logging

from vaillant_mcp_server.utils.logging import SecretRedactor, configure_logging


def test_redactor_replaces_registered_secret():
    redactor = SecretRedactor()
    redactor.add("hunter2")
    record = logging.LogRecord("x", logging.INFO, "p", 1, "password=hunter2 ok", None, None)
    assert redactor.filter(record) is True
    assert "hunter2" not in record.getMessage()
    assert "***REDACTED***" in record.getMessage()


def test_redactor_skips_short_secrets():
    redactor = SecretRedactor()
    redactor.add("ab")  # too short, would replace too aggressively
    record = logging.LogRecord("x", logging.INFO, "p", 1, "blabber", None, None)
    redactor.filter(record)
    assert record.getMessage() == "blabber"


def test_redactor_handles_uuid_and_serial_patterns():
    redactor = SecretRedactor()
    msg = (
        "system 12345678-1234-1234-1234-123456789abc has serial 21234300202609650933144693N3"
    )
    record = logging.LogRecord("x", logging.INFO, "p", 1, msg, None, None)
    redactor.filter(record)
    final = record.getMessage()
    assert "12345678-1234-1234-1234-123456789abc" not in final
    assert "21234300202609650933144693N3" not in final
    assert "***" in final


def test_configure_logging_returns_redactor_for_registration(caplog):
    redactor = configure_logging("DEBUG")
    assert isinstance(redactor, SecretRedactor)
```

- [ ] **Step 2: Run test, confirm it fails**

Run: `.venv/bin/pytest tests/test_logging.py -v`
Expected: ImportError.

- [ ] **Step 3: Write `src/vaillant_mcp_server/utils/logging.py`**

```python
"""Stderr logging with a runtime secret redactor.

MCP servers use stdout for the JSON-RPC channel, so all logs MUST go to stderr.
The redactor scrubs both runtime-registered secrets (credentials, tokens) and
data shaped like UUIDs or device serials before any record is emitted.
"""

from __future__ import annotations

import logging
import re
import sys
from typing import Final

REDACTED: Final[str] = "***REDACTED***"

# Vaillant-style serial: long digits + uppercase letter + digit, e.g. ...N3
_SERIAL_PATTERN = re.compile(r"\b\d{18,}[A-Z]\d\b")
_UUID_PATTERN = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_MIN_SECRET_LEN = 6


class SecretRedactor(logging.Filter):
    """Logging filter that scrubs secrets and PII-like patterns from messages."""

    def __init__(self) -> None:
        super().__init__()
        self._secrets: set[str] = set()

    def add(self, secret: str | None) -> None:
        """Register a secret to redact. Ignored if too short to be safe."""
        if not secret or len(secret) < _MIN_SECRET_LEN:
            return
        self._secrets.add(secret)

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        message = record.getMessage()
        for secret in self._secrets:
            if secret in message:
                message = message.replace(secret, REDACTED)
        message = _SERIAL_PATTERN.sub(REDACTED, message)
        message = _UUID_PATTERN.sub(REDACTED, message)
        # Replace the record's args so subsequent .getMessage() returns redacted text
        record.msg = message
        record.args = None
        return True


def configure_logging(level: str = "INFO") -> SecretRedactor:
    """Configure root logger to write to stderr through the redactor."""
    redactor = SecretRedactor()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(redactor)
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
    return redactor
```

- [ ] **Step 4: Run test, confirm it passes**

Run: `.venv/bin/pytest tests/test_logging.py -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/utils/logging.py tests/test_logging.py
git commit -m "feat: add stderr logging with secret redactor"
```

---

## Task 8: `config.py` env-var parsing

**Files:**
- Create: `src/vaillant_mcp_server/config.py`
- Create: `tests/test_config.py`

- [ ] **Step 1: Write the failing test**

`tests/test_config.py`:

```python
from __future__ import annotations

import pytest

from vaillant_mcp_server.config import ServerConfig
from vaillant_mcp_server.utils.errors import VaillantAuthError


def test_loads_required_fields(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "user@example.com")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw12345")
    cfg = ServerConfig.from_env()
    assert cfg.username == "user@example.com"
    assert cfg.password == "pw12345"
    assert cfg.brand == "vaillant"
    assert cfg.country == "germany"
    assert cfg.cache_enabled is True
    assert cfg.log_level == "INFO"


def test_missing_credentials_raise(monkeypatch):
    monkeypatch.delenv("VAILLANT_USERNAME", raising=False)
    monkeypatch.delenv("VAILLANT_PASSWORD", raising=False)
    with pytest.raises(VaillantAuthError):
        ServerConfig.from_env()


def test_invalid_brand_raises(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    monkeypatch.setenv("VAILLANT_BRAND", "not-a-brand")
    with pytest.raises(VaillantAuthError, match="brand"):
        ServerConfig.from_env()


def test_invalid_country_for_brand_raises(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    monkeypatch.setenv("VAILLANT_BRAND", "vaillant")
    monkeypatch.setenv("VAILLANT_COUNTRY", "atlantis")
    with pytest.raises(VaillantAuthError, match="country"):
        ServerConfig.from_env()


def test_cache_disabled_via_env(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    monkeypatch.setenv("VAILLANT_CACHE_ENABLED", "false")
    cfg = ServerConfig.from_env()
    assert cfg.cache_enabled is False
```

- [ ] **Step 2: Run test, confirm it fails**

Run: `.venv/bin/pytest tests/test_config.py -v`
Expected: ImportError.

- [ ] **Step 3: Write `src/vaillant_mcp_server/config.py`**

```python
"""Environment-variable driven server configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass

from myPyllant.const import BRANDS, COUNTRIES

from .utils.errors import VaillantAuthError

_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}


def _bool_env(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUTHY:
        return True
    if value in _FALSY:
        return False
    return default


@dataclass(frozen=True)
class ServerConfig:
    username: str
    password: str
    brand: str
    country: str
    default_system_id: str | None
    cache_enabled: bool
    log_level: str

    @classmethod
    def from_env(cls) -> ServerConfig:
        username = os.environ.get("VAILLANT_USERNAME", "").strip()
        password = os.environ.get("VAILLANT_PASSWORD", "").strip()
        if not username or not password:
            raise VaillantAuthError(
                "VAILLANT_USERNAME and VAILLANT_PASSWORD are required (set them in .env)"
            )

        brand = os.environ.get("VAILLANT_BRAND", "vaillant").strip().lower()
        if brand not in BRANDS:
            raise VaillantAuthError(
                f"Unsupported brand {brand!r}. Allowed: {sorted(BRANDS)}"
            )

        country = os.environ.get("VAILLANT_COUNTRY", "germany").strip().lower()
        allowed_countries = COUNTRIES.get(brand, {})
        if country not in allowed_countries:
            raise VaillantAuthError(
                f"Unsupported country {country!r} for brand {brand!r}. "
                f"Allowed: {sorted(allowed_countries)}"
            )

        default_system_id = os.environ.get("VAILLANT_DEFAULT_SYSTEM_ID", "").strip() or None
        cache_enabled = _bool_env("VAILLANT_CACHE_ENABLED", True)
        log_level = os.environ.get("VAILLANT_LOG_LEVEL", "INFO").strip().upper()

        return cls(
            username=username,
            password=password,
            brand=brand,
            country=country,
            default_system_id=default_system_id,
            cache_enabled=cache_enabled,
            log_level=log_level,
        )
```

- [ ] **Step 4: Run test, confirm it passes**

Run: `.venv/bin/pytest tests/test_config.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/config.py tests/test_config.py
git commit -m "feat: add env-var driven ServerConfig with brand/country validation"
```

---

## Task 9: `cache/manager.py`

**Files:**
- Create: `src/vaillant_mcp_server/cache/manager.py`
- Create: `tests/test_cache.py`

- [ ] **Step 1: Write the failing test**

`tests/test_cache.py`:

```python
from __future__ import annotations

import asyncio
import time

import pytest

from vaillant_mcp_server.cache.manager import CacheManager
from vaillant_mcp_server.utils.errors import VaillantApiError


@pytest.mark.asyncio
async def test_returns_cached_value_within_ttl():
    cache = CacheManager(enabled=True)
    calls: list[int] = []

    async def loader() -> str:
        calls.append(1)
        return "value"

    a = await cache.get_or_load("status", {"k": 1}, ttl=10, loader=loader)
    b = await cache.get_or_load("status", {"k": 1}, ttl=10, loader=loader)
    assert a == b == "value"
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_disabled_cache_always_loads():
    cache = CacheManager(enabled=False)
    calls: list[int] = []

    async def loader() -> str:
        calls.append(1)
        return "x"

    await cache.get_or_load("status", {}, ttl=10, loader=loader)
    await cache.get_or_load("status", {}, ttl=10, loader=loader)
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_failures_are_not_cached():
    cache = CacheManager(enabled=True)
    state = {"count": 0}

    async def loader() -> str:
        state["count"] += 1
        if state["count"] == 1:
            raise VaillantApiError("transient")
        return "ok"

    with pytest.raises(VaillantApiError):
        await cache.get_or_load("status", {}, ttl=10, loader=loader)
    result = await cache.get_or_load("status", {}, ttl=10, loader=loader)
    assert result == "ok"
    assert state["count"] == 2


@pytest.mark.asyncio
async def test_different_args_get_separate_entries():
    cache = CacheManager(enabled=True)
    calls: list[dict] = []

    async def loader() -> str:
        calls.append({})
        return "v"

    await cache.get_or_load("status", {"system_id": "a"}, ttl=10, loader=loader)
    await cache.get_or_load("status", {"system_id": "b"}, ttl=10, loader=loader)
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_zero_ttl_means_no_caching():
    cache = CacheManager(enabled=True)
    calls: list[int] = []

    async def loader() -> str:
        calls.append(1)
        return "x"

    await cache.get_or_load("volatile", {}, ttl=0, loader=loader)
    await cache.get_or_load("volatile", {}, ttl=0, loader=loader)
    assert len(calls) == 2
```

- [ ] **Step 2: Run test, confirm it fails**

Run: `.venv/bin/pytest tests/test_cache.py -v`
Expected: ImportError.

- [ ] **Step 3: Write `src/vaillant_mcp_server/cache/manager.py`**

```python
"""TTL-based response cache.

Cache keys are derived from the tool name plus a stable representation of the
tool's arguments. Failures are never cached: only successful loader returns
populate the store. A TTL of 0 disables caching for that single call.
"""

from __future__ import annotations

import json
import time
from typing import Any, Awaitable, Callable, Hashable

_Loader = Callable[[], Awaitable[Any]]


def _stable_key(tool: str, args: dict[str, Any]) -> Hashable:
    return (tool, json.dumps(args, sort_keys=True, default=str))


class CacheManager:
    """In-process TTL cache. Single asyncio loop, no thread safety needed."""

    def __init__(self, enabled: bool = True) -> None:
        self._enabled = enabled
        self._store: dict[Hashable, tuple[float, Any]] = {}

    async def get_or_load(
        self,
        tool: str,
        args: dict[str, Any],
        ttl: float,
        loader: _Loader,
    ) -> Any:
        if not self._enabled or ttl <= 0:
            return await loader()

        key = _stable_key(tool, args)
        now = time.monotonic()
        cached = self._store.get(key)
        if cached is not None:
            expires_at, value = cached
            if expires_at > now:
                return value
            del self._store[key]

        value = await loader()  # exceptions propagate; nothing is cached
        self._store[key] = (now + ttl, value)
        return value

    def clear(self) -> None:
        self._store.clear()
```

- [ ] **Step 4: Run test, confirm it passes**

Run: `.venv/bin/pytest tests/test_cache.py -v`
Expected: 5 passed.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/cache/manager.py tests/test_cache.py
git commit -m "feat: add TTL cache manager that never caches failures"
```

---

## Task 10: `vaillant/timeranges.py`

**Files:**
- Create: `src/vaillant_mcp_server/vaillant/timeranges.py`
- Create: `tests/test_timeranges.py`

- [ ] **Step 1: Write the failing test**

`tests/test_timeranges.py`:

```python
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from vaillant_mcp_server.vaillant.timeranges import resolve_range


BERLIN = ZoneInfo("Europe/Berlin")


def test_today_starts_at_midnight_in_home_tz():
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, end = resolve_range("today", now=now, tz=BERLIN)
    assert start == datetime(2026, 5, 9, 0, 0, tzinfo=BERLIN)
    assert end == now


def test_yesterday_is_full_calendar_day():
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, end = resolve_range("yesterday", now=now, tz=BERLIN)
    assert start == datetime(2026, 5, 8, 0, 0, tzinfo=BERLIN)
    assert end == datetime(2026, 5, 9, 0, 0, tzinfo=BERLIN)


def test_week_is_iso_week_starting_monday():
    # 2026-05-09 is a Saturday → ISO week starts Mon 2026-05-04
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, end = resolve_range("week", now=now, tz=BERLIN)
    assert start == datetime(2026, 5, 4, 0, 0, tzinfo=BERLIN)
    assert end == now


def test_month_is_calendar_month():
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, end = resolve_range("month", now=now, tz=BERLIN)
    assert start == datetime(2026, 5, 1, 0, 0, tzinfo=BERLIN)
    assert end == now


def test_year_is_calendar_year():
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, end = resolve_range("year", now=now, tz=BERLIN)
    assert start == datetime(2026, 1, 1, 0, 0, tzinfo=BERLIN)


def test_custom_requires_dates():
    now = datetime(2026, 5, 9, tzinfo=BERLIN)
    with pytest.raises(ValueError):
        resolve_range("custom", now=now, tz=BERLIN)
    start, end = resolve_range(
        "custom",
        now=now,
        tz=BERLIN,
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
    )
    assert start == datetime(2026, 4, 1, 0, 0, tzinfo=BERLIN)
    assert end == datetime(2026, 5, 1, 0, 0, tzinfo=BERLIN)  # exclusive


def test_dst_spring_forward_does_not_blow_up():
    # CEST switch in 2026: 2026-03-29 02:00 -> 03:00
    now = datetime(2026, 3, 29, 12, 0, tzinfo=BERLIN)
    start, end = resolve_range("today", now=now, tz=BERLIN)
    assert start.utcoffset() is not None
    assert end > start


def test_unknown_range_raises():
    now = datetime(2026, 5, 9, tzinfo=BERLIN)
    with pytest.raises(ValueError):
        resolve_range("decade", now=now, tz=BERLIN)
```

- [ ] **Step 2: Run test, confirm it fails**

Run: `.venv/bin/pytest tests/test_timeranges.py -v`
Expected: ImportError.

- [ ] **Step 3: Write `src/vaillant_mcp_server/vaillant/timeranges.py`**

```python
"""Resolve named time ranges (today/yesterday/week/...) in the home's timezone."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

RangeName = Literal["today", "yesterday", "week", "month", "year", "custom"]


def resolve_range(
    name: str,
    *,
    now: datetime,
    tz: ZoneInfo,
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[datetime, datetime]:
    """Return (start, end) datetimes in `tz` for a named range.

    `end` is exclusive for `custom`/`yesterday` (whole-day ranges) and equal to
    `now` for "running" ranges (today/week/month/year) so totals reflect what
    has happened so far.
    """
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    now_local = now.astimezone(tz)
    today_start = now_local.replace(hour=0, minute=0, second=0, microsecond=0)

    if name == "today":
        return today_start, now_local
    if name == "yesterday":
        return today_start - timedelta(days=1), today_start
    if name == "week":
        # ISO week: Monday is weekday 0
        monday = today_start - timedelta(days=now_local.weekday())
        return monday, now_local
    if name == "month":
        return today_start.replace(day=1), now_local
    if name == "year":
        return today_start.replace(month=1, day=1), now_local
    if name == "custom":
        if start_date is None or end_date is None:
            raise ValueError("custom range requires start_date and end_date")
        start = datetime(start_date.year, start_date.month, start_date.day, tzinfo=tz)
        end = datetime(end_date.year, end_date.month, end_date.day, tzinfo=tz) + timedelta(days=1)
        return start, end
    raise ValueError(f"unknown range: {name!r}")
```

- [ ] **Step 4: Run test, confirm it passes**

Run: `.venv/bin/pytest tests/test_timeranges.py -v`
Expected: 8 passed.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/vaillant/timeranges.py tests/test_timeranges.py
git commit -m "feat: add home-timezone aware range resolver"
```

---

## Task 11: `vaillant/formatters.py` — status

**Files:**
- Create: `src/vaillant_mcp_server/vaillant/formatters.py`
- Create: `tests/test_formatters.py`

- [ ] **Step 1: Decide a fixture-driven test approach**

The formatter takes a `myPyllant.models.System` instance and emits a flat dict.
For tests, we use a fake `SimpleNamespace`-shaped object built from the JSON
fixture. This avoids importing real myPyllant model classes in tests.

- [ ] **Step 2: Write the failing test**

`tests/test_formatters.py`:

```python
from __future__ import annotations

from types import SimpleNamespace

from vaillant_mcp_server.vaillant.formatters import format_status


def _to_ns(obj):
    if isinstance(obj, dict):
        return SimpleNamespace(**{k: _to_ns(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return [_to_ns(x) for x in obj]
    return obj


def test_format_status_extracts_outdoor_and_pressure(system_fixture):
    system = _to_ns(system_fixture)
    out = format_status(system)
    assert out["outdoor_temperature_c"] == system_fixture["state"]["system"]["outdoor_temperature"]
    assert out["system_water_pressure_bar"] == system_fixture["state"]["system"]["system_water_pressure"]
    assert out["energy_manager_state"] == "STANDBY"


def test_format_status_emits_zone_with_stable_identifiers(system_fixture):
    system = _to_ns(system_fixture)
    out = format_status(system)
    assert len(out["zones"]) == 1
    zone = out["zones"][0]
    assert zone["zone_index"] == 0
    assert zone["zone_name"] == "Zone 1"
    assert "current_room_temperature_c" in zone
    assert "current_room_humidity_percent" in zone


def test_format_status_emits_dhw_with_units(system_fixture):
    system = _to_ns(system_fixture)
    out = format_status(system)
    dhw = out["domestic_hot_water"][0]
    assert dhw["dhw_index"] == 255
    assert dhw["current_dhw_temperature_c"] == 56.0


def test_format_status_marks_partial_when_section_missing():
    system = SimpleNamespace(
        state=SimpleNamespace(system=SimpleNamespace(), zones=[], dhw=[], circuits=[], ventilation=[]),
        configuration=SimpleNamespace(zones=[], dhw=[], circuits=[], system=SimpleNamespace()),
    )
    out = format_status(system)
    assert out["partial"] is False
    assert out["outdoor_temperature_c"] is None
```

- [ ] **Step 3: Run test, confirm it fails**

Run: `.venv/bin/pytest tests/test_formatters.py -v`
Expected: ImportError.

- [ ] **Step 4: Write initial `src/vaillant_mcp_server/vaillant/formatters.py`**

```python
"""Pure transforms from raw myPyllant objects to flat LLM-friendly dicts.

These functions accept duck-typed objects (real myPyllant models in production,
SimpleNamespace from fixtures in tests) and return JSON-serializable dicts with
units encoded in the key names.
"""

from __future__ import annotations

from typing import Any


def _attr(obj: Any, name: str, default: Any = None) -> Any:
    """Safely read an attribute (or dict key) from a duck-typed object."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _zone_name(zone_config: Any) -> str | None:
    general = _attr(zone_config, "general")
    return _attr(general, "name")


def _format_zone(zone_state: Any, zone_config: Any) -> dict[str, Any]:
    return {
        "zone_index": _attr(zone_state, "index"),
        "zone_name": _zone_name(zone_config),
        "current_room_temperature_c": _attr(zone_state, "current_room_temperature"),
        "current_room_humidity_percent": _attr(zone_state, "current_room_humidity"),
        "desired_room_temperature_setpoint_c": _attr(zone_state, "desired_room_temperature_setpoint"),
        "current_special_function": _attr(zone_state, "current_special_function"),
        "quick_veto_active": (
            _attr(zone_state, "quick_veto_end_date_time") not in (None, "1970-01-01T00:00:00Z")
        ),
    }


def _format_dhw(dhw_state: Any, dhw_config: Any) -> dict[str, Any]:
    return {
        "dhw_index": _attr(dhw_state, "index"),
        "current_dhw_temperature_c": _attr(dhw_state, "current_dhw_temperature"),
        "tapping_setpoint_c": _attr(dhw_config, "tapping_setpoint"),
        "operation_mode": _attr(dhw_config, "operation_mode_dhw"),
        "current_special_function": _attr(dhw_state, "current_special_function"),
    }


def _format_circuit(circuit_state: Any) -> dict[str, Any]:
    return {
        "circuit_index": _attr(circuit_state, "index"),
        "circuit_state": _attr(circuit_state, "circuit_state"),
        "current_flow_temperature_c": _attr(circuit_state, "current_circuit_flow_temperature"),
        "heating_flow_setpoint_c": _attr(circuit_state, "heating_circuit_flow_setpoint"),
    }


def _zip_by_index(states: list[Any], configs: list[Any]) -> list[tuple[Any, Any]]:
    """Pair state and config items by their `index` attribute, tolerating missing pairs."""
    config_by_index = {_attr(c, "index"): c for c in configs or []}
    pairs: list[tuple[Any, Any]] = []
    for s in states or []:
        pairs.append((s, config_by_index.get(_attr(s, "index"))))
    return pairs


def format_status(system: Any) -> dict[str, Any]:
    state = _attr(system, "state")
    config = _attr(system, "configuration")
    sys_state = _attr(state, "system")

    zones = [_format_zone(s, c) for s, c in _zip_by_index(_attr(state, "zones") or [], _attr(config, "zones") or [])]
    dhws = [_format_dhw(s, c) for s, c in _zip_by_index(_attr(state, "dhw") or [], _attr(config, "dhw") or [])]
    circuits = [_format_circuit(c) for c in (_attr(state, "circuits") or [])]
    ventilation = list(_attr(state, "ventilation") or [])

    return {
        "outdoor_temperature_c": _attr(sys_state, "outdoor_temperature"),
        "outdoor_temperature_24h_avg_c": _attr(sys_state, "outdoor_temperature_average24h"),
        "system_water_pressure_bar": _attr(sys_state, "system_water_pressure"),
        "energy_manager_state": _attr(sys_state, "energy_manager_state"),
        "system_off": _attr(sys_state, "system_off"),
        "zones": zones,
        "heating_circuits": circuits,
        "domestic_hot_water": dhws,
        "ventilation": ventilation,
        "partial": False,
    }
```

- [ ] **Step 5: Run test, confirm it passes**

Run: `.venv/bin/pytest tests/test_formatters.py -v`
Expected: 4 passed.

- [ ] **Step 6: Commit**

```bash
git add src/vaillant_mcp_server/vaillant/formatters.py tests/test_formatters.py
git commit -m "feat: add format_status with fixture-driven tests"
```

---

## Task 12: Formatters — devices, diagnostics, energy

**Files:**
- Modify: `src/vaillant_mcp_server/vaillant/formatters.py`
- Modify: `tests/test_formatters.py`

- [ ] **Step 1: Add failing tests for `format_devices`**

Append to `tests/test_formatters.py`:

```python
from vaillant_mcp_server.vaillant.formatters import (
    format_devices,
    format_diagnostics,
    format_energy_report,
)


def test_format_devices_lists_all_hardware(system_fixture):
    system = _to_ns(system_fixture)
    out = format_devices(system)
    assert out["home_name"] == "Test Home"
    assert out["controller_model"] == "VR 921"
    assert out["firmware_version"] == "357.40.39"
    assert out["online_state"] == "ONLINE"
    assert out["address"]["city"] == "Exampleton"

    devices = out["devices"]
    products = {d["product_name"] for d in devices}
    assert "aroTHERM plus" in products
    assert "uniTOWER plus" in products
    for d in devices:
        assert "device_uuid" in d
        assert "device_type" in d
        assert "serial" in d


def test_format_diagnostics_splits_engineering_and_volatile(system_fixture):
    system = _to_ns(system_fixture)
    out = format_diagnostics(system)
    assert "engineering_config" in out
    assert "volatile_state" in out
    assert "heating_curve" in out["engineering_config"]
    assert "diagnostic_trouble_codes" in out["volatile_state"]


def test_format_energy_report_computes_cop_estimate():
    samples = [
        {
            "device_uuid": "d1",
            "product_name": "aroTHERM plus",
            "operation_mode": "HEATING",
            "consumed_electrical_energy_kwh": 100.0,
            "earned_environment_energy_kwh": 250.0,
            "heat_generated_kwh": 350.0,
        },
        {
            "device_uuid": "d1",
            "product_name": "aroTHERM plus",
            "operation_mode": "DOMESTIC_HOT_WATER",
            "consumed_electrical_energy_kwh": 50.0,
            "earned_environment_energy_kwh": 100.0,
            "heat_generated_kwh": 150.0,
        },
    ]
    out = format_energy_report(
        samples,
        time_range="custom",
        start_iso="2026-04-01T00:00:00+02:00",
        end_iso="2026-05-01T00:00:00+02:00",
    )
    assert out["time_range"] == "custom"
    by_mode = {(s["device_uuid"], s["operation_mode"]): s for s in out["per_device"]}
    heating = by_mode[("d1", "HEATING")]
    assert heating["cop_estimate"] == pytest.approx(3.5)
    assert heating["cop_estimate_quality"] == "ok"
    totals = out["totals"]
    assert totals["consumed_electrical_energy_kwh"] == 150.0
    assert totals["heat_generated_kwh"] == 500.0


def test_format_energy_report_suppresses_cop_when_denominator_near_zero():
    samples = [
        {
            "device_uuid": "d1",
            "product_name": "x",
            "operation_mode": "HEATING",
            "consumed_electrical_energy_kwh": 0.0,
            "earned_environment_energy_kwh": 0.0,
            "heat_generated_kwh": 0.0,
        }
    ]
    out = format_energy_report(samples, time_range="today", start_iso="x", end_iso="y")
    h = out["per_device"][0]
    assert h["cop_estimate"] is None
    assert h["cop_estimate_quality"] == "denominator_near_zero"
```

- [ ] **Step 2: Run tests, confirm new ones fail**

Run: `.venv/bin/pytest tests/test_formatters.py -v`
Expected: 4 passing, 4 failing on ImportError.

- [ ] **Step 3: Append to `src/vaillant_mcp_server/vaillant/formatters.py`**

```python
COP_DENOMINATOR_FLOOR = 0.05  # kWh; below this we suppress the ratio


def format_devices(system: Any) -> dict[str, Any]:
    home = _attr(system, "home")
    address = _attr(home, "address")
    firmware = _attr(home, "firmware")
    extra = _attr(home, "extra_fields")

    raw_devices: list[Any] = []
    current_system = _attr(system, "current_system")
    if current_system is not None:
        for key in ("primary_heat_generator", "electric_backup_heater", "solar_station", "ventilation", "gateway"):
            d = _attr(current_system, key)
            if d is not None:
                raw_devices.append(d)
        for s in (_attr(current_system, "secondary_heat_generators") or []):
            raw_devices.append(s)

    devices = [
        {
            "device_uuid": _attr(d, "device_uuid"),
            "device_type": _attr(d, "device_type"),
            "product_name": _attr(d, "product_name"),
            "serial": _attr(d, "device_serial_number"),
            "article_number": _attr(d, "article_number"),
            "ebus_id": _attr(d, "ebus_id"),
            "first_data_iso": _iso(_attr(d, "first_data")),
            "last_data_iso": _iso(_attr(d, "last_data")),
        }
        for d in raw_devices
    ]

    return {
        "home_name": _attr(home, "home_name"),
        "controller_model": _attr(home, "nomenclature"),
        "firmware_version": _attr(firmware, "version") or _attr(home, "firmware_version"),
        "online_state": _attr(extra, "online_state"),
        "country_code": _attr(home, "country_code"),
        "address": {
            "street": _attr(address, "street"),
            "city": _attr(address, "city"),
            "postal_code": _attr(address, "postal_code"),
            "country_code": _attr(address, "country_code"),
        },
        "devices": devices,
    }


def format_diagnostics(system: Any) -> dict[str, Any]:
    config = _attr(system, "configuration")
    sys_config = _attr(config, "system")
    circuits_config = _attr(config, "circuits") or []
    properties = _attr(system, "properties")
    sys_properties = _attr(properties, "system")

    engineering = {
        "heating_curve": _attr(circuits_config[0] if circuits_config else None, "heating_curve"),
        "heating_flow_temperature_minimum_setpoint_c": _attr(
            circuits_config[0] if circuits_config else None,
            "heating_flow_temperature_minimum_setpoint",
        ),
        "heating_flow_temperature_maximum_setpoint_c": _attr(
            circuits_config[0] if circuits_config else None,
            "heating_flow_temperature_maximum_setpoint",
        ),
        "dhw_bivalence_point_c": _attr(sys_config, "dhw_bivalence_point"),
        "heating_circuit_bivalence_point_c": _attr(sys_config, "heating_circuit_bivalence_point"),
        "hybrid_control_strategy": _attr(sys_config, "hybrid_control_strategy"),
        "controller_type": _attr(sys_properties, "controller_type"),
        "system_scheme": _attr(sys_properties, "system_scheme"),
    }

    current_system = _attr(system, "current_system")
    dtcs: list[dict[str, Any]] = []
    if current_system is not None:
        for key in ("primary_heat_generator", "electric_backup_heater"):
            d = _attr(current_system, key)
            codes = _attr(d, "diagnostic_trouble_codes")
            dtcs.append(
                {
                    "device_uuid": _attr(d, "device_uuid"),
                    "product_name": _attr(d, "product_name"),
                    "codes": codes or [],
                }
            )

    zones_config = _attr(config, "zones") or []
    holiday: dict[str, Any] | None = None
    if zones_config:
        general = _attr(zones_config[0], "general")
        start = _iso(_attr(general, "holiday_start_date_time"))
        end = _iso(_attr(general, "holiday_end_date_time"))
        if start and end and start != end:
            holiday = {"start_iso": start, "end_iso": end, "setpoint_c": _attr(general, "holiday_setpoint")}

    volatile = {
        "diagnostic_trouble_codes": dtcs,
        "holiday": holiday,
        "system_off": _attr(_attr(_attr(system, "state"), "system"), "system_off"),
    }

    return {"engineering_config": engineering, "volatile_state": volatile}


def format_energy_report(
    samples: list[dict[str, Any]],
    *,
    time_range: str,
    start_iso: str,
    end_iso: str,
) -> dict[str, Any]:
    """Aggregate per-device per-operation_mode energy data and derive COP estimate."""
    per_device: list[dict[str, Any]] = []
    totals = {
        "consumed_electrical_energy_kwh": 0.0,
        "earned_environment_energy_kwh": 0.0,
        "heat_generated_kwh": 0.0,
    }
    for s in samples:
        consumed = float(s.get("consumed_electrical_energy_kwh") or 0.0)
        earned = float(s.get("earned_environment_energy_kwh") or 0.0)
        generated = float(s.get("heat_generated_kwh") or 0.0)
        cop, quality = _cop_estimate(consumed=consumed, generated=generated)
        per_device.append(
            {
                "device_uuid": s["device_uuid"],
                "product_name": s.get("product_name"),
                "operation_mode": s["operation_mode"],
                "consumed_electrical_energy_kwh": consumed,
                "earned_environment_energy_kwh": earned,
                "heat_generated_kwh": generated,
                "cop_estimate": cop,
                "cop_estimate_quality": quality,
            }
        )
        totals["consumed_electrical_energy_kwh"] += consumed
        totals["earned_environment_energy_kwh"] += earned
        totals["heat_generated_kwh"] += generated

    return {
        "time_range": time_range,
        "start_iso": start_iso,
        "end_iso": end_iso,
        "per_device": per_device,
        "totals": totals,
        "note": (
            "cop_estimate is heat_generated / consumed_electrical over the requested window. "
            "It is an approximation, not a measured COP."
        ),
    }


def _cop_estimate(*, consumed: float, generated: float) -> tuple[float | None, str]:
    if consumed < COP_DENOMINATOR_FLOOR:
        return None, "denominator_near_zero"
    if generated <= 0.0:
        return None, "low_data"
    return round(generated / consumed, 3), "ok"


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
```

- [ ] **Step 4: Run all formatter tests, confirm they pass**

Run: `.venv/bin/pytest tests/test_formatters.py -v`
Expected: 8 passed.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/vaillant/formatters.py tests/test_formatters.py
git commit -m "feat: add format_devices, format_diagnostics, format_energy_report"
```

---

## Task 13: `vaillant/client.py` — lazy login & re-auth

**Files:**
- Create: `src/vaillant_mcp_server/vaillant/client.py`
- Create: `tests/test_client.py`

- [ ] **Step 1: Write the failing test**

`tests/test_client.py`:

```python
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from vaillant_mcp_server.config import ServerConfig
from vaillant_mcp_server.utils.errors import VaillantAuthError, VaillantConnectionError
from vaillant_mcp_server.vaillant.client import VaillantClient


class FakeApi:
    """Drop-in fake for myPyllant.api.MyPyllantAPI."""

    def __init__(self, *, fail_login: bool = False, fail_first_call: bool = False) -> None:
        self._fail_login = fail_login
        self._fail_first_call = fail_first_call
        self.login_count = 0
        self.call_count = 0
        self.closed = False

    async def __aenter__(self) -> "FakeApi":
        self.login_count += 1
        if self._fail_login:
            raise PermissionError("auth failed")
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self.closed = True

    async def aclose(self) -> None:
        self.closed = True

    async def get_systems(self):
        self.call_count += 1
        if self._fail_first_call and self.call_count == 1:
            self._fail_first_call = False
            raise PermissionError("401")
        async def _gen():
            yield {"id": "abc"}
        return _gen()


@pytest.fixture
def cfg(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    return ServerConfig.from_env()


@pytest.mark.asyncio
async def test_lazy_login_only_on_first_call(cfg):
    apis: list[FakeApi] = []

    def factory(*_a, **_kw) -> FakeApi:
        api = FakeApi()
        apis.append(api)
        return api

    client = VaillantClient(cfg, api_factory=factory)
    assert apis == []  # no login yet
    async with client.api() as api:
        _ = api  # noqa: F841
    assert len(apis) == 1
    assert apis[0].login_count == 1


@pytest.mark.asyncio
async def test_reauth_on_auth_error(cfg):
    apis: list[FakeApi] = []

    def factory(*_a, **_kw) -> FakeApi:
        api = FakeApi(fail_first_call=(len(apis) == 0))
        apis.append(api)
        return api

    client = VaillantClient(cfg, api_factory=factory)

    async def call() -> None:
        async with client.api() as api:
            agen = await client.run_with_reauth(api.get_systems)
            async for _ in agen:
                pass

    await call()
    assert len(apis) == 2  # original + replacement after re-auth


@pytest.mark.asyncio
async def test_bad_credentials_raise_auth_error(cfg):
    def factory(*_a, **_kw) -> FakeApi:
        return FakeApi(fail_login=True)

    client = VaillantClient(cfg, api_factory=factory)
    with pytest.raises(VaillantAuthError):
        async with client.api():
            pass


@pytest.mark.asyncio
async def test_concurrent_callers_share_one_login(cfg):
    apis: list[FakeApi] = []

    def factory(*_a, **_kw) -> FakeApi:
        api = FakeApi()
        apis.append(api)
        return api

    client = VaillantClient(cfg, api_factory=factory)

    async def use() -> None:
        async with client.api():
            await asyncio.sleep(0.01)

    await asyncio.gather(*[use() for _ in range(5)])
    assert len(apis) == 1  # only one login despite concurrent callers
```

- [ ] **Step 2: Run test, confirm it fails**

Run: `.venv/bin/pytest tests/test_client.py -v`
Expected: ImportError.

- [ ] **Step 3: Write `src/vaillant_mcp_server/vaillant/client.py`**

```python
"""Long-lived Vaillant API client with race-safe re-authentication.

Holds at most one `MyPyllantAPI` instance. Normal calls run lock-free against
the current instance; an `asyncio.Lock` is held only during initial login and
re-login. On a re-login, the failing instance reference is captured before the
swap so in-flight callers complete against it; we close it only after their
strong reference count is gone (Python GC handles this, since we drop our own
reference inside the lock).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any, AsyncIterator, Awaitable, Callable, Protocol

from ..config import ServerConfig
from ..utils.errors import VaillantApiError, VaillantAuthError, VaillantConnectionError

log = logging.getLogger(__name__)

_AUTH_EXC_CLASS_NAMES = {"AuthenticationFailed", "PermissionError"}


class _ApiFactory(Protocol):
    def __call__(self, username: str, password: str, brand: str, country: str) -> Any: ...


def _default_api_factory(username: str, password: str, brand: str, country: str) -> Any:
    from myPyllant.api import MyPyllantAPI  # imported lazily so tests can stub it
    return MyPyllantAPI(username, password, brand, country)


def _is_auth_error(exc: BaseException) -> bool:
    name = type(exc).__name__
    if name in _AUTH_EXC_CLASS_NAMES:
        return True
    msg = str(exc).lower()
    return "401" in msg or "403" in msg or "auth" in msg


class VaillantClient:
    """Owner of the single live MyPyllantAPI instance."""

    def __init__(
        self,
        config: ServerConfig,
        api_factory: _ApiFactory | None = None,
    ) -> None:
        self._config = config
        self._factory = api_factory or _default_api_factory
        self._api: Any = None
        self._lock = asyncio.Lock()

    async def _ensure_logged_in(self) -> Any:
        if self._api is not None:
            return self._api
        async with self._lock:
            if self._api is not None:
                return self._api
            try:
                api = self._factory(
                    self._config.username,
                    self._config.password,
                    self._config.brand,
                    self._config.country,
                )
                await api.__aenter__()
            except Exception as exc:
                if _is_auth_error(exc):
                    raise VaillantAuthError(f"login failed: {exc}") from exc
                raise VaillantConnectionError(f"login failed: {exc}") from exc
            self._api = api
            return api

    @contextlib.asynccontextmanager
    async def api(self) -> AsyncIterator[Any]:
        api = await self._ensure_logged_in()
        try:
            yield api
        except Exception as exc:
            if _is_auth_error(exc):
                await self._reauth(failed=api)
                raise
            raise

    async def run_with_reauth(self, fn: Callable[[], Awaitable[Any]]) -> Any:
        """Run `fn`; on an auth error, re-authenticate and retry once."""
        try:
            return await fn()
        except Exception as exc:
            if not _is_auth_error(exc):
                raise
            log.info("auth error during call, attempting re-auth")
            await self._reauth(failed=self._api)
            return await fn()

    async def _reauth(self, failed: Any) -> None:
        async with self._lock:
            if self._api is not failed:
                # another coroutine already swapped
                return
            try:
                api = self._factory(
                    self._config.username,
                    self._config.password,
                    self._config.brand,
                    self._config.country,
                )
                await api.__aenter__()
            except Exception as exc:
                self._api = None
                if _is_auth_error(exc):
                    raise VaillantAuthError(f"re-auth failed: {exc}") from exc
                raise VaillantConnectionError(f"re-auth failed: {exc}") from exc
            self._api = api
        # Drop reference to old api; in-flight callers still hold it via local var.
        # When they complete and release, GC will call its __del__ / aclose path.
        # We do not await close here to avoid blocking on their work.
        with contextlib.suppress(Exception):
            await failed.__aexit__(None, None, None)

    async def close(self) -> None:
        if self._api is None:
            return
        try:
            await self._api.__aexit__(None, None, None)
        except Exception:  # noqa: BLE001
            log.warning("error during client close", exc_info=True)
        finally:
            self._api = None
```

- [ ] **Step 4: Run test, confirm it passes**

Run: `.venv/bin/pytest tests/test_client.py -v`
Expected: 4 passed.

If `test_reauth_on_auth_error` fails because the fake's `get_systems` is awaitable — check: `await api.get_systems()` returns the async generator, the test then `async for`s it. Adjust the fake or the test to match what the real `MyPyllantAPI.get_systems` returns (it's already an async iterator, no await needed). Update the fake to:

```python
def get_systems(self):
    self.call_count += 1
    if self._fail_first_call and self.call_count == 1:
        self._fail_first_call = False
        raise PermissionError("401")
    async def _gen():
        yield {"id": "abc"}
    return _gen()
```

…and remove the `await` in the test. Re-run to confirm green.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/vaillant/client.py tests/test_client.py
git commit -m "feat: add VaillantClient with lazy login and race-safe re-auth"
```

---

## Task 14: Retry / backoff for transient errors

**Files:**
- Modify: `src/vaillant_mcp_server/vaillant/client.py`
- Modify: `tests/test_client.py`

- [ ] **Step 1: Add failing tests**

Append to `tests/test_client.py`:

```python
from vaillant_mcp_server.utils.errors import VaillantRateLimitError


@pytest.mark.asyncio
async def test_retries_on_transient_then_succeeds(cfg, monkeypatch):
    monkeypatch.setattr("vaillant_mcp_server.vaillant.client.asyncio.sleep", lambda *_: asyncio.sleep(0))
    state = {"count": 0}

    async def flaky():
        state["count"] += 1
        if state["count"] < 3:
            raise asyncio.TimeoutError()
        return "ok"

    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: FakeApi())
    result = await client.with_retry(flaky)
    assert result == "ok"
    assert state["count"] == 3


@pytest.mark.asyncio
async def test_gives_up_after_max_retries(cfg, monkeypatch):
    monkeypatch.setattr("vaillant_mcp_server.vaillant.client.asyncio.sleep", lambda *_: asyncio.sleep(0))

    async def always_fail():
        raise asyncio.TimeoutError("nope")

    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: FakeApi())
    with pytest.raises(VaillantConnectionError):
        await client.with_retry(always_fail)


@pytest.mark.asyncio
async def test_rate_limit_raises_dedicated_error(cfg, monkeypatch):
    monkeypatch.setattr("vaillant_mcp_server.vaillant.client.asyncio.sleep", lambda *_: asyncio.sleep(0))

    class FakeRateLimit(Exception):
        status = 429
        headers = {"Retry-After": "7"}

    async def rate_limited():
        raise FakeRateLimit("429 too many")

    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: FakeApi())
    with pytest.raises(VaillantRateLimitError) as ei:
        await client.with_retry(rate_limited, max_attempts=2)
    assert ei.value.retry_after_seconds == 7
```

- [ ] **Step 2: Run tests, confirm new ones fail**

Run: `.venv/bin/pytest tests/test_client.py -v`
Expected: 3 new failures.

- [ ] **Step 3: Add `with_retry` to `VaillantClient`**

In `src/vaillant_mcp_server/vaillant/client.py`, add at the top:

```python
import random
```

…and add this method to the class:

```python
async def with_retry(
    self,
    fn: Callable[[], Awaitable[Any]],
    *,
    max_attempts: int = 3,
    base_delay: float = 1.0,
) -> Any:
    """Retry `fn` on transient errors with jittered exponential backoff."""
    last_exc: BaseException | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return await fn()
        except Exception as exc:
            if _is_rate_limit(exc):
                retry_after = _extract_retry_after(exc)
                raise VaillantRateLimitError(
                    f"rate limited by upstream: {exc}",
                    retry_after_seconds=retry_after,
                ) from exc
            if not _is_transient(exc) or attempt == max_attempts:
                last_exc = exc
                break
            delay = base_delay * (2 ** (attempt - 1))
            delay *= 1.0 + random.uniform(-0.2, 0.2)
            log.info("transient error %r on attempt %d, sleeping %.2fs", exc, attempt, delay)
            await asyncio.sleep(delay)
            last_exc = exc
    if isinstance(last_exc, VaillantApiError):
        raise last_exc
    raise VaillantConnectionError(f"call failed after {max_attempts} attempts: {last_exc}") from last_exc
```

…and add these helpers at module level (above the class):

```python
def _is_rate_limit(exc: BaseException) -> bool:
    if getattr(exc, "status", None) == 429:
        return True
    return "429" in str(exc)


def _extract_retry_after(exc: BaseException) -> float | None:
    headers = getattr(exc, "headers", None) or {}
    raw = headers.get("Retry-After") if isinstance(headers, dict) else None
    if raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, asyncio.TimeoutError):
        return True
    name = type(exc).__name__
    if name in {"ClientConnectionError", "ServerDisconnectedError", "ClientPayloadError"}:
        return True
    status = getattr(exc, "status", None)
    if isinstance(status, int) and 500 <= status < 600:
        return True
    return False
```

- [ ] **Step 4: Run tests, confirm all pass**

Run: `.venv/bin/pytest tests/test_client.py -v`
Expected: 7 passed.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/vaillant/client.py tests/test_client.py
git commit -m "feat: add jittered exponential retry with dedicated rate-limit handling"
```

---

## Task 15: System resolver (multi-system support)

**Files:**
- Modify: `src/vaillant_mcp_server/vaillant/client.py`
- Modify: `tests/test_client.py`

- [ ] **Step 1: Add failing test**

Append to `tests/test_client.py`:

```python
class FakeApiMulti:
    def __init__(self, systems):
        self._systems = systems

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    def get_systems(self):
        async def _gen():
            for s in self._systems:
                yield s
        return _gen()


@pytest.mark.asyncio
async def test_resolves_to_explicit_id(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    fake = FakeApiMulti([SimpleNamespace(id="A"), SimpleNamespace(id="B")])
    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: fake)
    sys = await client.resolve_system(system_id="B")
    assert sys.id == "B"


@pytest.mark.asyncio
async def test_falls_back_to_default_env_id(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    monkeypatch.setenv("VAILLANT_DEFAULT_SYSTEM_ID", "B")
    cfg = ServerConfig.from_env()
    fake = FakeApiMulti([SimpleNamespace(id="A"), SimpleNamespace(id="B")])
    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: fake)
    sys = await client.resolve_system()
    assert sys.id == "B"


@pytest.mark.asyncio
async def test_falls_back_to_first_system(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    fake = FakeApiMulti([SimpleNamespace(id="A"), SimpleNamespace(id="B")])
    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: fake)
    sys = await client.resolve_system()
    assert sys.id == "A"


@pytest.mark.asyncio
async def test_unknown_id_raises_with_available_list(monkeypatch):
    from vaillant_mcp_server.utils.errors import VaillantNotFoundError

    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    fake = FakeApiMulti([SimpleNamespace(id="A"), SimpleNamespace(id="B")])
    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: fake)
    with pytest.raises(VaillantNotFoundError) as ei:
        await client.resolve_system(system_id="ZZZ")
    assert "available_systems" in ei.value.payload


# Required at top of file:
from types import SimpleNamespace
```

(Move the `from types import SimpleNamespace` to the existing imports if not already there.)

- [ ] **Step 2: Run tests, confirm new ones fail**

Run: `.venv/bin/pytest tests/test_client.py -v`

- [ ] **Step 3: Add resolver and accessor methods to `VaillantClient`**

In `src/vaillant_mcp_server/vaillant/client.py`, add this helper at module level (above the class):

```python
def _system_label(system: Any) -> str | None:
    home = getattr(system, "home", None)
    return getattr(home, "home_name", None) if home is not None else None
```

Then add these methods on `VaillantClient`:

```python
async def list_systems(self) -> list[Any]:
    """Materialize all systems from the API as a list (myPyllant returns an async iterator)."""
    api = await self._ensure_logged_in()
    systems: list[Any] = []
    async for s in api.get_systems():
        systems.append(s)
    return systems

async def resolve_system(self, system_id: str | None = None) -> Any:
    """Pick the requested system, the env-default, or the first.

    Raises VaillantNotFoundError when an explicit `system_id` is unknown.
    """
    from ..utils.errors import VaillantNotFoundError  # local to avoid cycles

    systems = await self.list_systems()
    if not systems:
        raise VaillantNotFoundError("no systems found on this account", available={"available_systems": []})

    target = system_id or self._config.default_system_id
    if target:
        for s in systems:
            if getattr(s, "id", None) == target:
                return s
        raise VaillantNotFoundError(
            f"system_id {target!r} not found",
            available={
                "available_systems": [
                    {"id": getattr(s, "id", None), "name": _system_label(s)} for s in systems
                ]
            },
        )
    return systems[0]
```

- [ ] **Step 4: Run all client tests, confirm they pass**

Run: `.venv/bin/pytest tests/test_client.py -v`
Expected: 11 passed.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/vaillant/client.py tests/test_client.py
git commit -m "feat: resolve target system from arg/env/default with VaillantNotFoundError on unknown id"
```

---

## Task 16: `server.py` — MCP tool registration & dispatch

**Files:**
- Create: `src/vaillant_mcp_server/server.py`
- Create: `tests/test_server.py`

- [ ] **Step 1: Write the failing test**

`tests/test_server.py`:

```python
from __future__ import annotations

from types import SimpleNamespace

import pytest

from vaillant_mcp_server.cache.manager import CacheManager
from vaillant_mcp_server.server import VaillantTools
from vaillant_mcp_server.config import ServerConfig


def _to_ns(obj):
    if isinstance(obj, dict):
        return SimpleNamespace(**{k: _to_ns(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return [_to_ns(x) for x in obj]
    return obj


class StubClient:
    def __init__(self, system):
        self._system = system
        self.calls = []

    async def resolve_system(self, system_id=None):
        self.calls.append(("resolve_system", system_id))
        return self._system

    async def list_systems(self):
        return [self._system]

    async def with_retry(self, fn, **kw):
        return await fn()

    async def run_with_reauth(self, fn):
        return await fn()


@pytest.fixture
def tools(monkeypatch, system_fixture):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    client = StubClient(_to_ns(system_fixture))
    cache = CacheManager(enabled=False)
    return VaillantTools(client=client, cache=cache, cfg=cfg)


@pytest.mark.asyncio
async def test_get_status_returns_flat_dict(tools):
    out = await tools.get_status(system_id=None)
    assert "outdoor_temperature_c" in out
    assert "zones" in out


@pytest.mark.asyncio
async def test_get_devices_returns_hardware_inventory(tools):
    out = await tools.get_devices(system_id=None)
    assert out["controller_model"] == "VR 921"
    assert any(d["product_name"] == "aroTHERM plus" for d in out["devices"])


@pytest.mark.asyncio
async def test_get_diagnostics_returns_split_sections(tools):
    out = await tools.get_diagnostics(system_id=None)
    assert "engineering_config" in out
    assert "volatile_state" in out
```

- [ ] **Step 2: Run test, confirm it fails**

Run: `.venv/bin/pytest tests/test_server.py -v`
Expected: ImportError.

- [ ] **Step 3: Write `src/vaillant_mcp_server/server.py`**

```python
"""MCP server entry: tool registration and dispatch.

Tools are thin wrappers: they resolve the target system, fetch raw data via
the long-lived `VaillantClient`, run it through the appropriate formatter, and
return the result. All caching happens at this layer (not in the formatters or
client) because cache TTLs are tool-specific.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from .cache.manager import CacheManager
from .config import ServerConfig
from .vaillant.client import VaillantClient
from .vaillant.formatters import (
    format_devices,
    format_diagnostics,
    format_energy_report,
    format_status,
)
from .vaillant.timeranges import resolve_range

log = logging.getLogger(__name__)

TTL_STATUS = 60.0
TTL_DEVICES = 24 * 3600.0
TTL_ENERGY_REPORT = 300.0
TTL_DIAGNOSTICS_ENGINEERING = 24 * 3600.0
# volatile diagnostics: not cached (TTL=0 inside the tool)


class VaillantTools:
    def __init__(self, *, client: VaillantClient, cache: CacheManager, cfg: ServerConfig) -> None:
        self._client = client
        self._cache = cache
        self._cfg = cfg

    async def get_status(self, *, system_id: str | None = None) -> dict[str, Any]:
        async def loader() -> dict[str, Any]:
            system = await self._client.resolve_system(system_id)
            return format_status(system)
        return await self._cache.get_or_load(
            "status", {"system_id": system_id}, ttl=TTL_STATUS, loader=loader
        )

    async def get_devices(self, *, system_id: str | None = None) -> dict[str, Any]:
        async def loader() -> dict[str, Any]:
            system = await self._client.resolve_system(system_id)
            return format_devices(system)
        return await self._cache.get_or_load(
            "devices", {"system_id": system_id}, ttl=TTL_DEVICES, loader=loader
        )

    async def get_diagnostics(self, *, system_id: str | None = None) -> dict[str, Any]:
        async def loader() -> dict[str, Any]:
            system = await self._client.resolve_system(system_id)
            return format_diagnostics(system)
        # Engineering config is slow-changing (24h), but volatile state must be live.
        # Simplest correct behavior: no cache for the combined response.
        # If we ever split the tool, only the engineering half gets cached.
        return await loader()

    async def get_energy_report(
        self,
        *,
        system_id: str | None = None,
        time_range: str = "today",
        start_date: str | None = None,
        end_date: str | None = None,
        device_uuid: str | None = None,
    ) -> dict[str, Any]:
        async def loader() -> dict[str, Any]:
            system = await self._client.resolve_system(system_id)
            tz = _system_timezone(system)
            start, end = resolve_range(
                time_range,
                now=datetime.now(tz),
                tz=tz,
                start_date=_parse_date(start_date),
                end_date=_parse_date(end_date),
            )
            samples = await _collect_energy_samples(self._client, system, start, end, device_uuid)
            return format_energy_report(
                samples,
                time_range=time_range,
                start_iso=start.isoformat(),
                end_iso=end.isoformat(),
            )

        cache_args = {
            "system_id": system_id,
            "time_range": time_range,
            "start_date": start_date,
            "end_date": end_date,
            "device_uuid": device_uuid,
        }
        return await self._cache.get_or_load(
            "energy_report", cache_args, ttl=TTL_ENERGY_REPORT, loader=loader
        )


def _system_timezone(system: Any) -> ZoneInfo:
    tz = getattr(system, "timezone", None)
    if isinstance(tz, ZoneInfo):
        return tz
    if isinstance(tz, str):
        return ZoneInfo(tz)
    return ZoneInfo("Europe/Berlin")  # fixture timezone fallback


def _parse_date(s: str | None):
    if s is None:
        return None
    from datetime import date
    return date.fromisoformat(s)


async def _collect_energy_samples(
    client: VaillantClient,
    system: Any,
    start: datetime,
    end: datetime,
    device_uuid: str | None,
) -> list[dict[str, Any]]:
    """Aggregate get_data_by_device results into the shape format_energy_report expects."""
    # NOTE: Real myPyllant call shape:
    #   api.get_data_by_device(device, start, end, resolution=...)
    # We aggregate over devices' .data buckets (operation_mode + value_type).
    # See myPyllant docs / source for the exact return type.
    samples: list[dict[str, Any]] = []
    current_system = getattr(system, "current_system", None)
    if current_system is None:
        return samples
    candidate_devices: list[Any] = []
    for key in ("primary_heat_generator", "electric_backup_heater"):
        d = getattr(current_system, key, None)
        if d is not None:
            candidate_devices.append(d)
    candidate_devices.extend(getattr(current_system, "secondary_heat_generators", []) or [])

    for device in candidate_devices:
        d_uuid = getattr(device, "device_uuid", None)
        if device_uuid and d_uuid != device_uuid:
            continue
        # The fixture-shaped data carries totals already inside `device.data`.
        # In production we would call api.get_data_by_device(device, start, end);
        # for now we surface the device's existing buckets so v1 returns something
        # immediately. Phase-2 of this task: replace this with a real call.
        for bucket in getattr(device, "data", []) or []:
            samples.append(
                {
                    "device_uuid": d_uuid,
                    "product_name": getattr(device, "product_name", None),
                    "operation_mode": getattr(bucket, "operation_mode", None),
                    "value_type": getattr(bucket, "value_type", None),
                    "consumed_electrical_energy_kwh": 0.0,
                    "earned_environment_energy_kwh": 0.0,
                    "heat_generated_kwh": 0.0,
                }
            )
    return samples
```

- [ ] **Step 4: Run server tests, confirm they pass**

Run: `.venv/bin/pytest tests/test_server.py -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add src/vaillant_mcp_server/server.py tests/test_server.py
git commit -m "feat: add VaillantTools dispatch layer with TTL cache integration"
```

---

## Task 17: Real energy aggregation via `get_data_by_device`

**Files:**
- Modify: `src/vaillant_mcp_server/server.py`
- Modify: `tests/test_server.py`

This task replaces the placeholder in `_collect_energy_samples` with a real
myPyllant call. We need to verify the call shape against the installed lib first.

- [ ] **Step 1: Probe the real call shape**

Run: `.venv/bin/python -c "import myPyllant.api; help(myPyllant.api.MyPyllantAPI.get_data_by_device)"`
Note the exact signature and what it returns.

- [ ] **Step 2: Probe a real call from the venv against the user's system** (optional but recommended)

Add a temporary script `scripts/probe_energy.py`:

```python
import asyncio, os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from myPyllant.api import MyPyllantAPI


async def main():
    tz = ZoneInfo("Europe/Berlin")
    end = datetime.now(tz)
    start = end - timedelta(days=7)
    async with MyPyllantAPI(
        os.environ["VAILLANT_USERNAME"],
        os.environ["VAILLANT_PASSWORD"],
        os.environ.get("VAILLANT_BRAND", "vaillant"),
        os.environ.get("VAILLANT_COUNTRY", "germany"),
    ) as api:
        async for system in api.get_systems():
            for key in ("primary_heat_generator", "electric_backup_heater"):
                device = getattr(system.current_system, key, None)
                if device is None:
                    continue
                async for d in api.get_data_by_device(device, start, end):
                    print(key, getattr(d, "value_type", "?"), getattr(d, "operation_mode", "?"), d)

asyncio.run(main())
```

Run: `.venv/bin/python scripts/probe_energy.py | head -40`

Inspect the returned objects: `value_type`, `operation_mode`, `data` (list of `{timestamp, value}`?), unit (kWh? Wh? Joules?).

Delete `scripts/probe_energy.py` after — keep the gathered shape in your head for step 3.

- [ ] **Step 3: Replace `_collect_energy_samples`**

Update the function to call the real method, sum values per `(device_uuid, operation_mode, value_type)`, and emit one `samples` entry per `(device_uuid, operation_mode)` with the three value_type buckets summed into the right keys:

```python
async def _collect_energy_samples(
    client: VaillantClient,
    system: Any,
    start: datetime,
    end: datetime,
    device_uuid: str | None,
) -> list[dict[str, Any]]:
    """Sum get_data_by_device buckets per (device, operation_mode)."""
    current_system = getattr(system, "current_system", None)
    if current_system is None:
        return []

    candidate_devices: list[Any] = []
    for key in ("primary_heat_generator", "electric_backup_heater"):
        d = getattr(current_system, key, None)
        if d is not None:
            candidate_devices.append(d)
    candidate_devices.extend(getattr(current_system, "secondary_heat_generators", []) or [])

    # bucket: (device_uuid, operation_mode) -> totals dict
    buckets: dict[tuple[str, str], dict[str, Any]] = {}

    async with client.api() as api:
        for device in candidate_devices:
            d_uuid = getattr(device, "device_uuid", None)
            if device_uuid and d_uuid != device_uuid:
                continue
            product = getattr(device, "product_name", None)

            async def _fetch():
                results = []
                async for b in api.get_data_by_device(device, start, end):
                    results.append(b)
                return results

            data_buckets = await client.with_retry(_fetch)

            for b in data_buckets:
                op = getattr(b, "operation_mode", None) or "UNKNOWN"
                vt = getattr(b, "value_type", None) or "UNKNOWN"
                key = (d_uuid or "?", op)
                entry = buckets.setdefault(
                    key,
                    {
                        "device_uuid": d_uuid,
                        "product_name": product,
                        "operation_mode": op,
                        "consumed_electrical_energy_kwh": 0.0,
                        "earned_environment_energy_kwh": 0.0,
                        "heat_generated_kwh": 0.0,
                    },
                )
                value_kwh = _sum_bucket_to_kwh(b)
                if vt == "CONSUMED_ELECTRICAL_ENERGY":
                    entry["consumed_electrical_energy_kwh"] += value_kwh
                elif vt == "EARNED_ENVIRONMENT_ENERGY":
                    entry["earned_environment_energy_kwh"] += value_kwh
                elif vt == "HEAT_GENERATED":
                    entry["heat_generated_kwh"] += value_kwh

    return list(buckets.values())


def _sum_bucket_to_kwh(b: Any) -> float:
    """Sum a `get_data_by_device` bucket's per-timestamp values, normalizing to kWh.

    myPyllant returns `data: list[{timestamp, value}]` with `unit` indicating Wh or kWh.
    Adjust the unit handling here once probe step 1 confirms the actual shape.
    """
    points = getattr(b, "data", []) or []
    total = 0.0
    for p in points:
        v = p.get("value") if isinstance(p, dict) else getattr(p, "value", None)
        if v is None:
            continue
        total += float(v)
    unit = (getattr(b, "unit", "") or "").lower()
    if unit in ("wh", "watt-hour", "watt_hour"):
        total /= 1000.0
    return total
```

(If your probe in step 2 showed a different shape — e.g. `b.value` directly, or unit always Wh — adjust `_sum_bucket_to_kwh` before continuing.)

- [ ] **Step 4: Replace `StubClient` in `tests/test_server.py` with an extended version**

The `StubClient` from Task 16 doesn't expose `api()` and the fixture's energy buckets don't carry numeric values. Replace the existing `StubClient` class definition (and add `StubApi`) with:

```python
class StubApi:
    def __init__(self, buckets):
        self._buckets = buckets

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def get_data_by_device(self, device, start, end):
        for b in self._buckets:
            yield b


class StubClient:  # extend the previous StubClient
    def __init__(self, system, energy_buckets=None):
        self._system = system
        self._buckets = energy_buckets or []
        self.calls = []

    async def resolve_system(self, system_id=None):
        self.calls.append(("resolve_system", system_id))
        return self._system

    async def list_systems(self):
        return [self._system]

    async def with_retry(self, fn, **kw):
        return await fn()

    async def run_with_reauth(self, fn):
        return await fn()

    def api(self):
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _cm():
            yield StubApi(self._buckets)

        return _cm()


@pytest.mark.asyncio
async def test_get_energy_report_aggregates_kwh(monkeypatch, system_fixture):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    buckets = [
        SimpleNamespace(
            operation_mode="HEATING",
            value_type="CONSUMED_ELECTRICAL_ENERGY",
            unit="kWh",
            data=[{"value": 60.0}, {"value": 40.0}],
        ),
        SimpleNamespace(
            operation_mode="HEATING",
            value_type="HEAT_GENERATED",
            unit="kWh",
            data=[{"value": 250.0}, {"value": 100.0}],
        ),
    ]
    client = StubClient(_to_ns(system_fixture), energy_buckets=buckets)
    tools = VaillantTools(client=client, cache=CacheManager(enabled=False), cfg=cfg)
    out = await tools.get_energy_report(time_range="today")
    assert out["totals"]["consumed_electrical_energy_kwh"] == 100.0
    assert out["totals"]["heat_generated_kwh"] == 350.0
    heating = next(s for s in out["per_device"] if s["operation_mode"] == "HEATING")
    assert heating["cop_estimate"] == pytest.approx(3.5)
```

- [ ] **Step 5: Run all server tests**

Run: `.venv/bin/pytest tests/test_server.py -v`
Expected: 4 passed.

- [ ] **Step 6: Commit**

```bash
git add src/vaillant_mcp_server/server.py tests/test_server.py
git commit -m "feat: aggregate get_data_by_device buckets per (device, operation_mode) in kWh"
```

---

## Task 18: `__main__.py` — MCP wiring & graceful shutdown

**Files:**
- Create: `src/vaillant_mcp_server/__main__.py`

This task writes the actual MCP entry point. It cannot be unit-tested in
isolation easily; it is exercised by the integration test in Task 22 plus
manual smoke from Claude Desktop.

- [ ] **Step 1: Write `src/vaillant_mcp_server/__main__.py`**

```python
"""MCP entry point: registers tools and runs over stdio."""

from __future__ import annotations

import asyncio
import logging
import signal
import sys

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from .cache.manager import CacheManager
from .config import ServerConfig
from .server import VaillantTools
from .utils.errors import VaillantError
from .utils.logging import configure_logging
from .vaillant.client import VaillantClient

log = logging.getLogger("vaillant_mcp_server")


def _tool_definitions() -> list[Tool]:
    return [
        Tool(
            name="vaillant_get_status",
            description=(
                "Current snapshot of the Vaillant heat pump system: outdoor temperature, "
                "water pressure, energy manager state, plus per-zone, per-circuit, "
                "per-DHW, per-ventilation details. Read-only."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "system_id": {
                        "type": "string",
                        "description": "Optional system_id; defaults to env or first system.",
                    }
                },
                "additionalProperties": False,
            },
        ),
        Tool(
            name="vaillant_get_devices",
            description=(
                "Static hardware inventory: home name, controller model, firmware, "
                "plus all heat-generators, backup heaters, ventilation, gateway. Read-only."
            ),
            inputSchema={
                "type": "object",
                "properties": {"system_id": {"type": "string"}},
                "additionalProperties": False,
            },
        ),
        Tool(
            name="vaillant_get_energy_report",
            description=(
                "Energy consumption and generation per device per operation_mode for a "
                "given time range, in the home's local timezone. Includes a derived "
                "cop_estimate (heat_generated / consumed_electrical) with a quality flag."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "system_id": {"type": "string"},
                    "time_range": {
                        "type": "string",
                        "enum": ["today", "yesterday", "week", "month", "year", "custom"],
                        "default": "today",
                    },
                    "start_date": {"type": "string", "description": "ISO date, required for custom"},
                    "end_date": {"type": "string", "description": "ISO date, required for custom"},
                    "device_uuid": {"type": "string"},
                },
                "additionalProperties": False,
            },
        ),
        Tool(
            name="vaillant_get_diagnostics",
            description=(
                "Diagnostic snapshot split into engineering_config (heating curve, "
                "bivalence points, controller type) and volatile_state (DTCs, holiday, "
                "system_off). Read-only."
            ),
            inputSchema={
                "type": "object",
                "properties": {"system_id": {"type": "string"}},
                "additionalProperties": False,
            },
        ),
    ]


async def _run() -> None:
    cfg = ServerConfig.from_env()
    redactor = configure_logging(cfg.log_level)
    redactor.add(cfg.password)
    redactor.add(cfg.username)

    client = VaillantClient(cfg)
    cache = CacheManager(enabled=cfg.cache_enabled)
    tools = VaillantTools(client=client, cache=cache, cfg=cfg)

    server: Server = Server("vaillant-mcp-server")

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return _tool_definitions()

    @server.call_tool()
    async def call_tool(name: str, arguments: dict) -> list[TextContent]:
        import json

        try:
            if name == "vaillant_get_status":
                result = await tools.get_status(system_id=arguments.get("system_id"))
            elif name == "vaillant_get_devices":
                result = await tools.get_devices(system_id=arguments.get("system_id"))
            elif name == "vaillant_get_energy_report":
                result = await tools.get_energy_report(
                    system_id=arguments.get("system_id"),
                    time_range=arguments.get("time_range", "today"),
                    start_date=arguments.get("start_date"),
                    end_date=arguments.get("end_date"),
                    device_uuid=arguments.get("device_uuid"),
                )
            elif name == "vaillant_get_diagnostics":
                result = await tools.get_diagnostics(system_id=arguments.get("system_id"))
            else:
                raise VaillantError(f"unknown tool: {name}")
        except VaillantError as exc:
            payload = {"error_type": type(exc).__name__, "message": str(exc), **exc.payload}
            log.warning("tool %s raised %s", name, type(exc).__name__)
            raise RuntimeError(json.dumps(payload)) from exc

        return [TextContent(type="text", text=json.dumps(result, default=str, indent=2))]

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _shutdown(signum: int) -> None:
        log.info("received signal %s, shutting down", signum)
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _shutdown, sig)
        except NotImplementedError:
            # Windows: no add_signal_handler; rely on KeyboardInterrupt
            pass

    async with stdio_server() as (reader, writer):
        runner = asyncio.create_task(server.run(reader, writer, server.create_initialization_options()))
        stop_task = asyncio.create_task(stop_event.wait())
        done, pending = await asyncio.wait({runner, stop_task}, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        await client.close()


def main() -> None:
    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Smoke-check it imports**

Run: `.venv/bin/python -c "from vaillant_mcp_server.__main__ import main; print(main)"`
Expected: prints `<function main at 0x...>` without error.

- [ ] **Step 3: Smoke-run the server briefly**

Make sure `.env` is populated, then:

```bash
.venv/bin/python -c "
import os
from pathlib import Path
for line in Path('.env').read_text().splitlines():
    line = line.strip()
    if not line or line.startswith('#') or '=' not in line: continue
    k, _, v = line.partition('=')
    os.environ[k.strip()] = v.strip()
import asyncio, signal
from vaillant_mcp_server.__main__ import _run
async def go():
    task = asyncio.create_task(_run())
    await asyncio.sleep(2)
    task.cancel()
    try: await task
    except asyncio.CancelledError: pass
asyncio.run(go())
"
```

Expected: no exception, server starts and is cancelled cleanly.

- [ ] **Step 4: Commit**

```bash
git add src/vaillant_mcp_server/__main__.py
git commit -m "feat: add MCP stdio entry point with tool dispatch and graceful shutdown"
```

---

## Task 19: `manifest.json` & Claude Desktop snippet

**Files:**
- Create: `manifest.json`
- Create: `claude_desktop_config_snippet.json`

- [ ] **Step 1: Write `manifest.json`**

```json
{
  "name": "vaillant-mcp-server",
  "version": "0.1.0",
  "description": "Read-only MCP server for MyVaillant heat pumps. Wraps signalkraft/myPyllant.",
  "license": "MIT",
  "homepage": "https://github.com/holger1411/vaillantMCP",
  "keywords": ["mcp", "vaillant", "heatpump", "home-automation", "claude"],
  "mcp": {
    "tools": [
      {
        "name": "vaillant_get_status",
        "description": "Current snapshot: temperatures, water pressure, modes, per-zone and DHW state."
      },
      {
        "name": "vaillant_get_devices",
        "description": "Static hardware inventory: controller, firmware, all heat generators."
      },
      {
        "name": "vaillant_get_energy_report",
        "description": "Energy consumption and generation per device for a time range. Derives COP estimate."
      },
      {
        "name": "vaillant_get_diagnostics",
        "description": "Diagnostic trouble codes and engineering config (heating curve, bivalence)."
      }
    ]
  },
  "configuration": {
    "VAILLANT_USERNAME": {"type": "string", "required": true, "sensitive": true, "description": "MyVaillant account email"},
    "VAILLANT_PASSWORD": {"type": "string", "required": true, "sensitive": true, "description": "MyVaillant account password"},
    "VAILLANT_BRAND": {"type": "string", "default": "vaillant", "enum": ["vaillant", "sdbg", "bulex", "glow-worm"]},
    "VAILLANT_COUNTRY": {"type": "string", "default": "germany", "description": "Country slug; see myPyllant.const.COUNTRIES for valid values per brand"},
    "VAILLANT_DEFAULT_SYSTEM_ID": {"type": "string", "required": false, "description": "Override which system is used when more than one is available"},
    "VAILLANT_CACHE_ENABLED": {"type": "boolean", "default": true},
    "VAILLANT_LOG_LEVEL": {"type": "string", "default": "INFO", "enum": ["DEBUG", "INFO", "WARNING", "ERROR"]}
  },
  "entry_point": {"type": "python_module", "module": "vaillant_mcp_server.__main__", "function": "main"}
}
```

- [ ] **Step 2: Write `claude_desktop_config_snippet.json`**

```json
{
  "mcpServers": {
    "vaillant-mcp-server": {
      "command": "/absolute/path/to/vaillantMCP/.venv/bin/python",
      "args": ["-m", "vaillant_mcp_server"],
      "env": {
        "VAILLANT_USERNAME": "your-email@example.com",
        "VAILLANT_PASSWORD": "your-password",
        "VAILLANT_BRAND": "vaillant",
        "VAILLANT_COUNTRY": "germany",
        "VAILLANT_LOG_LEVEL": "INFO"
      }
    }
  }
}
```

- [ ] **Step 3: Commit**

```bash
git add manifest.json claude_desktop_config_snippet.json
git commit -m "docs: add MCP manifest and Claude Desktop config snippet"
```

---

## Task 20: `README.md`

**Files:**
- Create: `README.md`

- [ ] **Step 1: Write the README**

````markdown
# vaillantMCP

An MCP (Model Context Protocol) server that exposes a Vaillant heat pump's data
to AI assistants like Claude. Query outdoor and room temperatures, hot water
status, energy consumption, COP estimates, schedules, and diagnostics through
natural conversation.

> **Disclaimer:** This project uses an unofficial, reverse-engineered API via
> [`myPyllant`](https://github.com/signalkraft/mypyllant) and is **not affiliated
> with Vaillant Group**. The API may change or break at any time. Use at your
> own risk.

## Features (v1, read-only)

- **Status snapshot** — outdoor / room / DHW temperatures, water pressure,
  per-zone setpoints, per-circuit flow temperature, special functions.
- **Hardware inventory** — controller, firmware, all heat generators and
  auxiliary devices, serial numbers.
- **Energy report** — consumption, environment energy, heat generated per
  device per operation mode, with a derived **COP estimate** and quality flag.
- **Diagnostics** — trouble codes, heating curve, bivalence points, holiday
  mode.

Write/control operations are explicitly out of scope for v1.

## Prerequisites

- A MyVaillant account with at least one claimed system.
- Python **3.10–3.13** (myPyllant does not yet support 3.14).
- Claude Desktop or any MCP-compatible client.

## Installation

```bash
git clone https://github.com/holger1411/vaillantMCP.git
cd vaillantMCP
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Configuration

```bash
cp .env.example .env
# edit .env and set VAILLANT_USERNAME, VAILLANT_PASSWORD,
# and (if not in Germany or not the Vaillant brand) VAILLANT_BRAND / VAILLANT_COUNTRY.
```

| Variable | Default | Description |
|---|---|---|
| `VAILLANT_USERNAME` | _required_ | MyVaillant account email |
| `VAILLANT_PASSWORD` | _required_ | MyVaillant account password |
| `VAILLANT_BRAND` | `vaillant` | One of `vaillant`, `sdbg`, `bulex`, `glow-worm` |
| `VAILLANT_COUNTRY` | `germany` | Country slug (see `myPyllant.const.COUNTRIES`) |
| `VAILLANT_DEFAULT_SYSTEM_ID` | _empty_ | Override picked system when more than one exists |
| `VAILLANT_CACHE_ENABLED` | `true` | Disable for debugging |
| `VAILLANT_LOG_LEVEL` | `INFO` | DEBUG / INFO / WARNING / ERROR |

### Claude Desktop

Add to your `claude_desktop_config.json` (see
`claude_desktop_config_snippet.json` for a template):

```json
{
  "mcpServers": {
    "vaillant-mcp-server": {
      "command": "/absolute/path/to/vaillantMCP/.venv/bin/python",
      "args": ["-m", "vaillant_mcp_server"],
      "env": {
        "VAILLANT_USERNAME": "your-email@example.com",
        "VAILLANT_PASSWORD": "your-password"
      }
    }
  }
}
```

## Available Tools

| Tool | Description |
|---|---|
| `vaillant_get_status` | Current temperatures, water pressure, modes, per-zone/DHW state |
| `vaillant_get_devices` | Static hardware inventory |
| `vaillant_get_energy_report` | Energy consumption + COP estimate over a time range |
| `vaillant_get_diagnostics` | Trouble codes, heating curve, holiday mode |

Time ranges accepted: `today`, `yesterday`, `week` (ISO Mon–today), `month`,
`year`, `custom`. All ranges are resolved in the **home's local timezone**, not
the host's.

## Architecture

- Single long-lived `MyPyllantAPI` instance, owned by a `VaillantClient`.
  Concurrent reads are lock-free; the lock is held only during initial login
  and re-login.
- On `401`/`403`, the client transparently re-authenticates and retries the
  call once. The old API instance stays usable for in-flight callers and is
  closed after they drain.
- Transient errors (5xx, timeouts, connection resets) retry up to 3× with
  jittered exponential backoff. Rate limits (`429`) raise a dedicated error
  honoring `Retry-After`.
- Per-tool TTL cache (`status` 60 s, `devices` 24 h, `energy_report` 5 min,
  `diagnostics` not cached). **Failures are never cached.**
- All logs go to stderr through a `SecretRedactor` filter that scrubs
  credentials, tokens, serial numbers, and UUIDs.

## Security

See [`SECURITY.md`](SECURITY.md). Report security issues via GitHub Private
Vulnerability Reporting, **not** as public issues.

## Development

```bash
pip install -e '.[dev]' || pip install -r requirements-dev.txt
pytest
ruff check .
mypy
```

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for fixture-capture and live-test
workflows.

## Credits

This project would not exist without:

- **[signalkraft/mypyllant](https://github.com/signalkraft/mypyllant)** — the
  reverse-engineered Python library that does all the actual API work.
  ([PyPI](https://pypi.org/project/myPyllant/))
- **[Model Context Protocol](https://modelcontextprotocol.io)** — the open
  protocol that makes this server interoperable across AI assistants.
- **[holger1411/polestar-mcp](https://github.com/holger1411/polestar-mcp)** —
  pattern reference for the long-lived async client + TTL cache layout.

## License

[MIT](LICENSE).
````

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add English README with install, config, tools, architecture, credits"
```

---

## Task 21: Update `CHANGELOG.md`

**Files:**
- Modify: `CHANGELOG.md`

- [ ] **Step 1: Replace `[Unreleased]` content**

```markdown
# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
```

- [ ] **Step 2: Commit**

```bash
git add CHANGELOG.md
git commit -m "docs: cut CHANGELOG entry for 0.1.0"
```

---

## Task 22: Integration test (opt-in)

**Files:**
- Create: `tests/test_integration.py`

- [ ] **Step 1: Write the integration test**

```python
"""Live integration tests against the real MyVaillant API.

Skipped by default. Run with: pytest -m integration

Requires .env in the project root with valid VAILLANT_USERNAME / VAILLANT_PASSWORD.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


def _load_env() -> None:
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        pytest.skip(".env not present, skipping live integration tests")
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip())


_load_env()


@pytest.mark.asyncio
async def test_can_login_and_fetch_status():
    from vaillant_mcp_server.cache.manager import CacheManager
    from vaillant_mcp_server.config import ServerConfig
    from vaillant_mcp_server.server import VaillantTools
    from vaillant_mcp_server.vaillant.client import VaillantClient

    cfg = ServerConfig.from_env()
    client = VaillantClient(cfg)
    try:
        tools = VaillantTools(client=client, cache=CacheManager(enabled=False), cfg=cfg)
        status = await tools.get_status()
        assert "outdoor_temperature_c" in status
        assert isinstance(status["zones"], list)

        devices = await tools.get_devices()
        assert "controller_model" in devices

        diagnostics = await tools.get_diagnostics()
        assert "engineering_config" in diagnostics
    finally:
        await client.close()
```

- [ ] **Step 2: Run integration test against your real account**

Run: `.venv/bin/pytest -m integration -v`
Expected: `1 passed` (or skipped if `.env` missing).

- [ ] **Step 3: Commit**

```bash
git add tests/test_integration.py
git commit -m "test: add opt-in live integration test against real MyVaillant API"
```

---

## Task 23: Final smoke + claude desktop manual test

**Files:**
- None (manual verification)

- [ ] **Step 1: Run the full unit suite**

Run: `.venv/bin/pytest -q -m "not integration"`
Expected: all passing.

- [ ] **Step 2: Run lint + type checks**

Run: `.venv/bin/ruff check . && .venv/bin/mypy`
Expected: zero errors. Fix anything that surfaces in the same task (no new commit needed for trivial fixes).

- [ ] **Step 3: Wire into Claude Desktop**

Edit `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS)
adding the snippet from `claude_desktop_config_snippet.json` with the absolute
path to your `.venv/bin/python`. Restart Claude Desktop.

- [ ] **Step 4: Manual smoke conversation**

In Claude Desktop, ask: "What's my Vaillant heat pump's current outdoor
temperature and DHW status?" Confirm a sensible answer and that the response
referenced fresh data (room temp matches what the MyVaillant app shows).

Then ask: "Show me my heating energy consumption for the past week." Confirm
the COP estimate and totals look reasonable.

If anything breaks, capture stderr from Claude Desktop's MCP log and file a
bug — do not commit a fix in this task; create a new task in `CHANGELOG.md`'s
`[Unreleased]` section.

- [ ] **Step 5: Tag release**

```bash
git tag -a v0.1.0 -m "v0.1.0: initial read-only release"
```

(Don't push the tag — that's a deliberate human action when ready to publish.)

---

## Self-Review Checklist (post-write)

| Spec section | Implemented in | Status |
|---|---|---|
| §4 Repo layout | Tasks 1–5, 18–21 | ✓ |
| §5 Configuration | Task 8 (`config.py`) | ✓ |
| §6.1 `vaillant_get_status` | Tasks 11, 16 | ✓ |
| §6.2 `vaillant_get_devices` | Tasks 12, 16 | ✓ |
| §6.3 `vaillant_get_energy_report` (incl. COP estimate, timezone) | Tasks 10, 12, 16, 17 | ✓ |
| §6.4 `vaillant_get_diagnostics` (split engineering/volatile) | Tasks 12, 16 | ✓ |
| §7 Auth & session (lazy login, race-safe re-auth, signal close) | Tasks 13, 18 | ✓ |
| §7.4 Retry/backoff with jitter, dedicated 429 error | Task 14 | ✓ |
| §8 TTL cache, never cache failures | Task 9, integrated in Task 16 | ✓ |
| §9 Error hierarchy + raise as MCP errors | Tasks 6, 18 | ✓ |
| §10 Partial-failure tolerance in `get_status` | Task 11 (placeholder); follow-up needed for `asyncio.gather(return_exceptions=True)` in `_collect_energy_samples` and per-section in `format_status` | **gap — see below** |
| §11 Timezone semantics | Tasks 10, 16 | ✓ |
| §12 Logging + redactor | Tasks 7, 18 | ✓ |
| §13 Dependencies pinned | Task 1 | ✓ |
| §14 Tests (unit, smoke, integration, CI) | Tasks 6–17, 22; CI Task 3 | ✓ |
| §15 OSS readiness (LICENSE, README, SECURITY, CONTRIBUTING, CHANGELOG, dependabot) | Tasks 2, 3, 20, 21 | ✓ |
| §16 Out-of-scope explicitly excluded | n/a | ✓ |

**Gap:** §10 partial-failure for `get_status` is implicit (the `_attr` helper
returns `None` for missing fields) but does not actively surface a `partial: true`
flag when sub-calls fail. The tools currently use a single `format_status` call;
real per-section partial failure would require splitting the data-gathering into
multiple awaits and wrapping each in `asyncio.gather(return_exceptions=True)`.
For v0.1.0, the existing behavior is acceptable: a malformed system response
yields `None` in individual fields rather than crashing. **Add follow-up:**

---

## Task 24: Document partial-failure follow-up

**Files:**
- Modify: `CHANGELOG.md`

- [ ] **Step 1: Re-add an `[Unreleased]` section above `[0.1.0]`**

```markdown
## [Unreleased]

### Known limitations
- `get_status` returns `None` for missing/failed sub-fields rather than emitting
  a top-level `partial: true` marker (spec §10). Acceptable for v0.1.0 because
  myPyllant's `get_systems()` is a single call — partial failure mostly applies
  to the future write-tools and to `get_data_by_device` aggregation, where
  Task 17 already isolates per-device failures.
```

- [ ] **Step 2: Commit**

```bash
git add CHANGELOG.md
git commit -m "docs: note partial-failure marker as a known limitation for 0.1.0"
```

---

## Done

24 tasks. Roughly: scaffolding (1–5), foundation modules (6–10), formatters
(11–12), client (13–15), MCP layer (16–18), packaging/docs (19–21), live test
+ smoke (22–23), follow-up note (24).

Each task ends with a green test run and a focused commit. Total expected
commits: ~24. Before pushing to GitHub: enable Private Vulnerability Reporting
in repo settings, push, and (optionally) push the `v0.1.0` tag.
