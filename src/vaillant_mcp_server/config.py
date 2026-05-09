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
