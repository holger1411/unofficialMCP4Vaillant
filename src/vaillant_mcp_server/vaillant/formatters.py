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
