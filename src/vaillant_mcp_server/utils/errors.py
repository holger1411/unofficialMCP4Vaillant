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
