"""Pure transforms from raw myPyllant objects to flat LLM-friendly dicts.

These functions accept duck-typed objects (real myPyllant models in production,
SimpleNamespace from fixtures in tests) and return JSON-serializable dicts with
units encoded in the key names.
"""

from __future__ import annotations

from typing import Any


def _attr(obj: Any, name: str, default: Any = None) -> Any:
    """Safely read an attribute (or dict key) from a duck-typed object."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _zone_name(zone_config: Any) -> str | None:
    general = _attr(zone_config, "general")
    name = _attr(general, "name")
    return str(name) if name is not None else None


def _format_zone(zone_state: Any, zone_config: Any) -> dict[str, Any]:
    return {
        "zone_index": _attr(zone_state, "index"),
        "zone_name": _zone_name(zone_config),
        "current_room_temperature_c": _attr(zone_state, "current_room_temperature"),
        "current_room_humidity_percent": _attr(zone_state, "current_room_humidity"),
        "desired_room_temperature_setpoint_c": _attr(zone_state, "desired_room_temperature_setpoint"),
        "current_special_function": _attr(zone_state, "current_special_function"),
        "quick_veto_active": (
            _attr(zone_state, "quick_veto_end_date_time") not in (None, "1970-01-01T00:00:00Z")
        ),
    }


def _format_dhw(dhw_state: Any, dhw_config: Any) -> dict[str, Any]:
    return {
        "dhw_index": _attr(dhw_state, "index"),
        "current_dhw_temperature_c": _attr(dhw_state, "current_dhw_temperature"),
        "tapping_setpoint_c": _attr(dhw_config, "tapping_setpoint"),
        "operation_mode": _attr(dhw_config, "operation_mode_dhw"),
        "current_special_function": _attr(dhw_state, "current_special_function"),
    }


def _format_circuit(circuit_state: Any) -> dict[str, Any]:
    return {
        "circuit_index": _attr(circuit_state, "index"),
        "circuit_state": _attr(circuit_state, "circuit_state"),
        "current_flow_temperature_c": _attr(circuit_state, "current_circuit_flow_temperature"),
        "heating_flow_setpoint_c": _attr(circuit_state, "heating_circuit_flow_setpoint"),
    }


def _zip_by_index(states: list[Any], configs: list[Any]) -> list[tuple[Any, Any]]:
    """Pair state and config items by their `index` attribute, tolerating missing pairs."""
    config_by_index = {_attr(c, "index"): c for c in configs or []}
    pairs: list[tuple[Any, Any]] = []
    for s in states or []:
        pairs.append((s, config_by_index.get(_attr(s, "index"))))
    return pairs


COP_DENOMINATOR_FLOOR = 0.05  # kWh; below this we suppress the ratio


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        return str(value.isoformat())
    return str(value)


def format_devices(system: Any) -> dict[str, Any]:
    home = _attr(system, "home")
    address = _attr(home, "address")
    firmware = _attr(home, "firmware")
    extra = _attr(home, "extra_fields")

    raw_devices: list[Any] = []
    current_system = _attr(system, "current_system")
    if current_system is not None:
        for key in ("primary_heat_generator", "electric_backup_heater", "solar_station", "ventilation", "gateway"):
            d = _attr(current_system, key)
            if d is not None:
                raw_devices.append(d)
        for s in (_attr(current_system, "secondary_heat_generators") or []):
            raw_devices.append(s)

    devices = [
        {
            "device_uuid": _attr(d, "device_uuid"),
            "device_type": _attr(d, "device_type"),
            "product_name": _attr(d, "product_name"),
            "serial": _attr(d, "device_serial_number"),
            "article_number": _attr(d, "article_number"),
            "ebus_id": _attr(d, "ebus_id"),
            "first_data_iso": _iso(_attr(d, "first_data")),
            "last_data_iso": _iso(_attr(d, "last_data")),
        }
        for d in raw_devices
    ]

    return {
        "home_name": _attr(home, "home_name"),
        "controller_model": _attr(home, "nomenclature"),
        "firmware_version": _attr(firmware, "version") or _attr(home, "firmware_version"),
        "online_state": _attr(extra, "online_state"),
        "country_code": _attr(home, "country_code"),
        "address": {
            "street": _attr(address, "street"),
            "city": _attr(address, "city"),
            "postal_code": _attr(address, "postal_code"),
            "country_code": _attr(address, "country_code"),
        },
        "devices": devices,
    }


def format_diagnostics(system: Any) -> dict[str, Any]:
    config = _attr(system, "configuration")
    sys_config = _attr(config, "system")
    circuits_config = _attr(config, "circuits") or []
    properties = _attr(system, "properties")
    sys_properties = _attr(properties, "system")

    first_circuit = circuits_config[0] if circuits_config else None
    engineering: dict[str, Any] = {
        "heating_curve": _attr(first_circuit, "heating_curve"),
        "heating_flow_temperature_minimum_setpoint_c": _attr(
            first_circuit, "heating_flow_temperature_minimum_setpoint"
        ),
        "heating_flow_temperature_maximum_setpoint_c": _attr(
            first_circuit, "heating_flow_temperature_maximum_setpoint"
        ),
        "dhw_bivalence_point_c": _attr(sys_config, "dhw_bivalence_point"),
        "heating_circuit_bivalence_point_c": _attr(sys_config, "heating_circuit_bivalence_point"),
        "hybrid_control_strategy": _attr(sys_config, "hybrid_control_strategy"),
        "controller_type": _attr(sys_properties, "controller_type"),
        "system_scheme": _attr(sys_properties, "system_scheme"),
    }

    current_system = _attr(system, "current_system")
    dtcs: list[dict[str, Any]] = []
    if current_system is not None:
        for key in ("primary_heat_generator", "electric_backup_heater"):
            d = _attr(current_system, key)
            if d is None:
                continue
            codes = _attr(d, "diagnostic_trouble_codes")
            dtcs.append(
                {
                    "device_uuid": _attr(d, "device_uuid"),
                    "product_name": _attr(d, "product_name"),
                    "codes": codes or [],
                }
            )

    zones_config = _attr(config, "zones") or []
    holiday: dict[str, Any] | None = None
    if zones_config:
        general = _attr(zones_config[0], "general")
        start = _iso(_attr(general, "holiday_start_date_time"))
        end = _iso(_attr(general, "holiday_end_date_time"))
        if start and end and start != end:
            holiday = {"start_iso": start, "end_iso": end, "setpoint_c": _attr(general, "holiday_setpoint")}

    volatile: dict[str, Any] = {
        "diagnostic_trouble_codes": dtcs,
        "holiday": holiday,
        "system_off": _attr(_attr(_attr(system, "state"), "system"), "system_off"),
    }

    return {"engineering_config": engineering, "volatile_state": volatile}


def format_energy_report(
    samples: list[dict[str, Any]],
    *,
    time_range: str,
    start_iso: str,
    end_iso: str,
) -> dict[str, Any]:
    """Aggregate per-device per-operation_mode energy data and derive COP estimate."""
    per_device: list[dict[str, Any]] = []
    totals: dict[str, float] = {
        "consumed_electrical_energy_kwh": 0.0,
        "earned_environment_energy_kwh": 0.0,
        "heat_generated_kwh": 0.0,
    }
    for s in samples:
        consumed = float(s.get("consumed_electrical_energy_kwh") or 0.0)
        earned = float(s.get("earned_environment_energy_kwh") or 0.0)
        generated = float(s.get("heat_generated_kwh") or 0.0)
        cop, quality = _cop_estimate(consumed=consumed, generated=generated)
        per_device.append(
            {
                "device_uuid": s["device_uuid"],
                "product_name": s.get("product_name"),
                "operation_mode": s["operation_mode"],
                "consumed_electrical_energy_kwh": consumed,
                "earned_environment_energy_kwh": earned,
                "heat_generated_kwh": generated,
                "cop_estimate": cop,
                "cop_estimate_quality": quality,
            }
        )
        totals["consumed_electrical_energy_kwh"] += consumed
        totals["earned_environment_energy_kwh"] += earned
        totals["heat_generated_kwh"] += generated

    return {
        "time_range": time_range,
        "start_iso": start_iso,
        "end_iso": end_iso,
        "per_device": per_device,
        "totals": totals,
        "note": (
            "cop_estimate is heat_generated / consumed_electrical over the requested window. "
            "It is an approximation, not a measured COP."
        ),
    }


def _cop_estimate(*, consumed: float, generated: float) -> tuple[float | None, str]:
    if consumed < COP_DENOMINATOR_FLOOR:
        return None, "denominator_near_zero"
    if generated <= 0.0:
        return None, "low_data"
    return round(generated / consumed, 3), "ok"


def format_status(system: Any) -> dict[str, Any]:
    state = _attr(system, "state")
    config = _attr(system, "configuration")
    sys_state = _attr(state, "system")

    zones = [_format_zone(s, c) for s, c in _zip_by_index(_attr(state, "zones") or [], _attr(config, "zones") or [])]
    dhws = [_format_dhw(s, c) for s, c in _zip_by_index(_attr(state, "dhw") or [], _attr(config, "dhw") or [])]
    circuits = [_format_circuit(c) for c in (_attr(state, "circuits") or [])]
    ventilation = list(_attr(state, "ventilation") or [])

    return {
        "outdoor_temperature_c": _attr(sys_state, "outdoor_temperature"),
        "outdoor_temperature_24h_avg_c": _attr(sys_state, "outdoor_temperature_average24h"),
        "system_water_pressure_bar": _attr(sys_state, "system_water_pressure"),
        "energy_manager_state": _attr(sys_state, "energy_manager_state"),
        "system_off": _attr(sys_state, "system_off"),
        "zones": zones,
        "heating_circuits": circuits,
        "domestic_hot_water": dhws,
        "ventilation": ventilation,
        "partial": False,
    }
