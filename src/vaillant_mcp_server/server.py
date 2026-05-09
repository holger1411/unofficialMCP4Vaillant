"""MCP server entry: tool registration and dispatch.

Tools are thin wrappers: they resolve the target system, fetch raw data via
the long-lived `VaillantClient`, run it through the appropriate formatter, and
return the result. All caching happens at this layer (not in the formatters or
client) because cache TTLs are tool-specific.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, cast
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

        return cast(
            dict[str, Any],
            await self._cache.get_or_load(
                "status", {"system_id": system_id}, ttl=TTL_STATUS, loader=loader
            ),
        )

    async def get_devices(self, *, system_id: str | None = None) -> dict[str, Any]:
        async def loader() -> dict[str, Any]:
            system = await self._client.resolve_system(system_id)
            return format_devices(system)

        return cast(
            dict[str, Any],
            await self._cache.get_or_load(
                "devices", {"system_id": system_id}, ttl=TTL_DEVICES, loader=loader
            ),
        )

    async def get_diagnostics(self, *, system_id: str | None = None) -> dict[str, Any]:
        # Engineering config is slow-changing (24h), but volatile state must be live.
        # Simplest correct behavior: no cache for the combined response.
        # If we ever split the tool, only the engineering half gets cached.
        system = await self._client.resolve_system(system_id)
        return format_diagnostics(system)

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
        return cast(
            dict[str, Any],
            await self._cache.get_or_load(
                "energy_report", cache_args, ttl=TTL_ENERGY_REPORT, loader=loader
            ),
        )


def _system_timezone(system: Any) -> ZoneInfo:
    tz = getattr(system, "timezone", None)
    if isinstance(tz, ZoneInfo):
        return tz
    if isinstance(tz, str):
        return ZoneInfo(tz)
    return ZoneInfo("Europe/Berlin")  # fixture timezone fallback


def _parse_date(s: str | None) -> date | None:
    if s is None:
        return None
    return date.fromisoformat(s)


async def _collect_energy_samples(
    client: VaillantClient,
    system: Any,
    start: datetime,
    end: datetime,
    device_uuid: str | None,
) -> list[dict[str, Any]]:
    """Placeholder. Task 17 replaces this with a real api.get_data_by_device call."""
    return []
