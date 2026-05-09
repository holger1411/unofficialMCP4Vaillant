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
        pytest.skip(".env not present, skipping live integration tests", allow_module_level=True)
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
