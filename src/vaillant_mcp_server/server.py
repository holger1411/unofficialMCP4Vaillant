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
        try:
            return ZoneInfo(tz)
        except Exception:
            pass  # unrecognised string (e.g. repr of ZoneInfo from fixture JSON)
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
    """Sum get_data_by_device buckets per (device, operation_mode), normalized to kWh.

    Iterates ``system.devices`` (a list of properly parsed ``Device`` objects)
    rather than ``system.current_system`` (a raw dict where ``getattr`` does not
    work for keys). Filters to heat-generator-class devices.
    """
    candidate_devices = _heat_generator_devices(system)

    # bucket: (device_uuid, operation_mode) -> totals dict
    buckets: dict[tuple[str, str], dict[str, Any]] = {}

    async with client.api() as api:
        for device in candidate_devices:
            d_uuid = getattr(device, "device_uuid", None)
            if device_uuid and d_uuid != device_uuid:
                continue
            product = getattr(device, "product_name", None)

            async def _fetch(_device: Any = device, _api: Any = api) -> list[Any]:  # capture by default arg
                results: list[Any] = []
                async for b in _api.get_data_by_device(_device, data_from=start, data_to=end):
                    results.append(b)
                return results

            data_results = await client.with_retry(_fetch)

            bkey: tuple[str, str]
            for b in data_results:
                op = getattr(b, "operation_mode", None) or "UNKNOWN"
                # myPyllant exposes the API's ``energyType`` field as ``energy_type``;
                # ``value_type`` is only populated on the *request-side* device.data
                # entries (and on synthetic test fixtures), not on the response
                # buckets returned from the live API. Fall back to value_type so
                # existing test fixtures that use it keep working.
                vt = (
                    getattr(b, "energy_type", None)
                    or getattr(b, "value_type", None)
                    or "UNKNOWN"
                )
                bkey = (d_uuid or "?", op)
                entry = buckets.setdefault(
                    bkey,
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


_HEAT_GENERATOR_TYPES = {
    "HEATPUMP",
    "ELECTRIC_AUXILIARY_HEATER",
    "BOILER",
    "BACKUP_HEATER",
    "SECONDARY_HEAT_GENERATOR",
}


def _heat_generator_devices(system: Any) -> list[Any]:
    """Return parsed Device objects that produce heat or use electricity to do so.

    Reads ``system.devices`` (a list of myPyllant Device dataclasses) and falls
    back to digging through the ``current_system`` dict when ``devices`` is empty
    or absent — useful for tests that build systems from JSON fixtures via
    SimpleNamespace where the devices list isn't materialised.
    """
    devices = getattr(system, "devices", None) or []
    candidates = [d for d in devices if getattr(d, "device_type", None) in _HEAT_GENERATOR_TYPES]
    if candidates:
        return candidates

    # Fallback for fixture-shaped systems (SimpleNamespace from JSON dump).
    current_system = getattr(system, "current_system", None)
    if current_system is None:
        return []
    fallback: list[Any] = []
    for key in ("primary_heat_generator", "electric_backup_heater"):
        d = getattr(current_system, key, None)
        if d is not None:
            fallback.append(d)
    fallback.extend(getattr(current_system, "secondary_heat_generators", []) or [])
    return fallback


def _sum_bucket_to_kwh(b: Any) -> float:
    """Return the bucket's energy total in kWh.

    The myPyllant ``DeviceData`` dataclass carries a pre-computed
    ``total_consumption`` field — when present it is the authoritative figure
    for the requested window. Fall back to summing the per-timestamp
    ``DeviceDataBucket.value`` entries when the total is missing (older
    myPyllant versions, stubs in tests).
    """
    total = getattr(b, "total_consumption", None)
    if total is not None:
        result = float(total)
    else:
        points = getattr(b, "data", []) or []
        result = 0.0
        for p in points:
            # Real DeviceDataBucket: attribute access. Stub fallback: dict access.
            v = p.get("value") if isinstance(p, dict) else getattr(p, "value", None)
            if v is None:
                continue
            result += float(v)
    # myPyllant returns energy in Wh on the EMF buckets endpoint (no ``unit``
    # field on the response). Their own ``total_consumption_rounded`` helper
    # divides by 1000 unconditionally for the same reason. Treat missing unit
    # as Wh; only skip the conversion when the API explicitly says kWh/MWh.
    unit = (getattr(b, "unit", "") or "").lower()
    if unit in ("kwh", "kilowatt-hour", "kilowatt_hour"):
        return result
    if unit in ("mwh", "megawatt-hour", "megawatt_hour"):
        return result * 1000.0
    # Default + explicit Wh → divide by 1000.
    return result / 1000.0
