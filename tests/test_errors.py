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
