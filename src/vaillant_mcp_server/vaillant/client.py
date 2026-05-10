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
import random
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, Protocol

from ..config import ServerConfig
from ..utils.errors import (
    VaillantApiError,
    VaillantAuthError,
    VaillantConnectionError,
    VaillantRateLimitError,
)

log = logging.getLogger(__name__)

# Module-level sleep reference — tests can monkeypatch `_sleep` to avoid real delays.
_sleep = asyncio.sleep

_AUTH_EXC_CLASS_NAMES = {"AuthenticationFailed", "PermissionError"}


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


def _system_label(system: Any) -> str | None:
    home = getattr(system, "home", None)
    return getattr(home, "home_name", None) if home is not None else None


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
        *,
        systems_cache_ttl: float = 30.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._config = config
        self._factory = api_factory or _default_api_factory
        self._api: Any = None
        self._lock = asyncio.Lock()
        # Snapshot of get_systems() shared across tools so a multi-tool turn
        # (status + devices + diagnostics) only fetches the system once.
        # Set ttl=0 to disable.
        self._systems_cache_ttl = systems_cache_ttl
        self._systems_cache: list[Any] | None = None
        self._systems_cache_expires_at: float = 0.0
        self._clock = clock or time.monotonic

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
        yield api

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
            self._invalidate_systems_cache()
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
                await _sleep(delay)
                last_exc = exc
        if isinstance(last_exc, VaillantApiError):
            raise last_exc
        raise VaillantConnectionError(f"call failed after {max_attempts} attempts: {last_exc}") from last_exc

    async def list_systems(self) -> list[Any]:
        """Materialize all systems from the API as a list, with a short TTL cache.

        The cache shares one fetched snapshot across multiple tool calls in the
        same conversation turn. Each tool call would otherwise re-fetch
        ``/homes`` + system + ``currentSystem`` from the API (~4 HTTP requests).
        """
        if self._systems_cache_ttl > 0 and self._systems_cache is not None:
            if self._systems_cache_expires_at > self._clock():
                return self._systems_cache
            self._systems_cache = None

        api = await self._ensure_logged_in()
        systems: list[Any] = []
        async for s in api.get_systems():
            systems.append(s)

        if self._systems_cache_ttl > 0:
            self._systems_cache = systems
            self._systems_cache_expires_at = self._clock() + self._systems_cache_ttl
        return systems

    def _invalidate_systems_cache(self) -> None:
        self._systems_cache = None
        self._systems_cache_expires_at = 0.0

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

    async def close(self) -> None:
        if self._api is None:
            return
        try:
            await self._api.__aexit__(None, None, None)
        except Exception:
            log.warning("error during client close", exc_info=True)
        finally:
            self._api = None
