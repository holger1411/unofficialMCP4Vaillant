from __future__ import annotations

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
