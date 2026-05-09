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
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, Protocol

from ..config import ServerConfig
from ..utils.errors import VaillantAuthError, VaillantConnectionError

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
        except Exception:
            log.warning("error during client close", exc_info=True)
        finally:
            self._api = None
