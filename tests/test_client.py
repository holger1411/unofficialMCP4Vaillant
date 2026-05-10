from __future__ import annotations

import asyncio
import typing
from types import SimpleNamespace
from typing import Any

import pytest

from vaillant_mcp_server.config import ServerConfig
from vaillant_mcp_server.utils.errors import (
    VaillantAuthError,
    VaillantConnectionError,
    VaillantRateLimitError,
)
from vaillant_mcp_server.vaillant.client import VaillantClient


class FakeApi:
    """Drop-in fake for myPyllant.api.MyPyllantAPI."""

    def __init__(self, *, fail_login: bool = False, fail_first_call: bool = False) -> None:
        self._fail_login = fail_login
        self._fail_first_call = fail_first_call
        self.login_count = 0
        self.call_count = 0
        self.closed = False

    async def __aenter__(self) -> FakeApi:
        self.login_count += 1
        if self._fail_login:
            raise PermissionError("auth failed")
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self.closed = True

    async def aclose(self) -> None:
        self.closed = True

    def get_systems(self):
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
        _ = api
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

    async def fetch():
        # ensure logged in, then exercise the call that throws once
        async with client.api() as api:
            results = []
            async for item in api.get_systems():
                results.append(item)
            return results

    # First fetch raises PermissionError from the failing-call path.
    # run_with_reauth should swap the api and retry once, then succeed.
    out = await client.run_with_reauth(fetch)
    assert len(apis) == 2
    assert out == [{"id": "abc"}]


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


@pytest.mark.asyncio
async def test_retries_on_transient_then_succeeds(cfg, monkeypatch):
    monkeypatch.setattr(
        "vaillant_mcp_server.vaillant.client._sleep",
        lambda *_: asyncio.sleep(0),
    )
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
    monkeypatch.setattr(
        "vaillant_mcp_server.vaillant.client._sleep",
        lambda *_: asyncio.sleep(0),
    )

    async def always_fail():
        raise asyncio.TimeoutError("nope")

    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: FakeApi())
    with pytest.raises(VaillantConnectionError):
        await client.with_retry(always_fail)


@pytest.mark.asyncio
async def test_rate_limit_raises_dedicated_error(cfg, monkeypatch):
    monkeypatch.setattr(
        "vaillant_mcp_server.vaillant.client._sleep",
        lambda *_: asyncio.sleep(0),
    )

    class FakeRateLimit(Exception):
        status = 429
        headers: typing.ClassVar[dict[str, str]] = {"Retry-After": "7"}

    async def rate_limited():
        raise FakeRateLimit("429 too many")

    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: FakeApi())
    with pytest.raises(VaillantRateLimitError) as ei:
        await client.with_retry(rate_limited, max_attempts=2)
    assert ei.value.retry_after_seconds == 7


class FakeApiMulti:
    def __init__(self, systems):
        self._systems = systems
        self.get_systems_calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    def get_systems(self):
        self.get_systems_calls += 1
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


@pytest.mark.asyncio
async def test_systems_snapshot_is_cached_within_ttl(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    fake = FakeApiMulti([SimpleNamespace(id="A")])
    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: fake, systems_cache_ttl=60.0)

    # Three calls in quick succession should hit the API exactly once.
    await client.list_systems()
    await client.resolve_system()
    await client.resolve_system(system_id="A")
    assert fake.get_systems_calls == 1


@pytest.mark.asyncio
async def test_systems_snapshot_refetches_after_ttl(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    fake = FakeApiMulti([SimpleNamespace(id="A")])

    fake_clock = {"now": 1000.0}

    def clock() -> float:
        return fake_clock["now"]

    client = VaillantClient(
        cfg, api_factory=lambda *_a, **_kw: fake, systems_cache_ttl=30.0, clock=clock
    )

    await client.list_systems()
    assert fake.get_systems_calls == 1

    fake_clock["now"] += 31.0  # advance past TTL
    await client.list_systems()
    assert fake.get_systems_calls == 2


@pytest.mark.asyncio
async def test_systems_cache_can_be_disabled(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    fake = FakeApiMulti([SimpleNamespace(id="A")])
    client = VaillantClient(cfg, api_factory=lambda *_a, **_kw: fake, systems_cache_ttl=0.0)

    await client.list_systems()
    await client.list_systems()
    assert fake.get_systems_calls == 2


@pytest.mark.asyncio
async def test_systems_cache_invalidated_on_reauth(monkeypatch):
    monkeypatch.setenv("VAILLANT_USERNAME", "u@x")
    monkeypatch.setenv("VAILLANT_PASSWORD", "pw")
    cfg = ServerConfig.from_env()
    fakes: list[FakeApiMulti] = []

    def factory(*_a, **_kw) -> FakeApiMulti:
        f = FakeApiMulti([SimpleNamespace(id="A")])
        fakes.append(f)
        return f

    client = VaillantClient(cfg, api_factory=factory, systems_cache_ttl=60.0)

    await client.list_systems()
    assert fakes[0].get_systems_calls == 1

    # Force a re-auth — cache should be cleared so next list_systems re-fetches.
    await client._reauth(failed=client._api)
    await client.list_systems()
    assert len(fakes) == 2
    assert fakes[1].get_systems_calls == 1
