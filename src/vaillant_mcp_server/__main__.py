"""MCP entry point: registers tools and runs over stdio."""

from __future__ import annotations

import asyncio
import json
import logging
import signal
import sys

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from .cache.manager import CacheManager
from .config import ServerConfig
from .server import VaillantTools
from .utils.errors import VaillantError
from .utils.logging import configure_logging
from .vaillant.client import VaillantClient

log = logging.getLogger("vaillant_mcp_server")


def _tool_definitions() -> list[Tool]:
    return [
        Tool(
            name="vaillant_get_status",
            description=(
                "Current snapshot of the Vaillant heat pump system: outdoor temperature, "
                "water pressure, energy manager state, plus per-zone, per-circuit, "
                "per-DHW, per-ventilation details. Read-only."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "system_id": {
                        "type": "string",
                        "description": "Optional system_id; defaults to env or first system.",
                    }
                },
                "additionalProperties": False,
            },
        ),
        Tool(
            name="vaillant_get_devices",
            description=(
                "Static hardware inventory: home name, controller model, firmware, "
                "plus all heat-generators, backup heaters, ventilation, gateway. Read-only."
            ),
            inputSchema={
                "type": "object",
                "properties": {"system_id": {"type": "string"}},
                "additionalProperties": False,
            },
        ),
        Tool(
            name="vaillant_get_energy_report",
            description=(
                "Energy consumption and generation per device per operation_mode for a "
                "given time range, in the home's local timezone. Includes a derived "
                "cop_estimate (heat_generated / consumed_electrical) with a quality flag."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "system_id": {"type": "string"},
                    "time_range": {
                        "type": "string",
                        "enum": ["today", "yesterday", "week", "month", "year", "custom"],
                        "default": "today",
                    },
                    "start_date": {"type": "string", "description": "ISO date, required for custom"},
                    "end_date": {"type": "string", "description": "ISO date, required for custom"},
                    "device_uuid": {"type": "string"},
                },
                "additionalProperties": False,
            },
        ),
        Tool(
            name="vaillant_get_diagnostics",
            description=(
                "Diagnostic snapshot split into engineering_config (heating curve, "
                "bivalence points, controller type) and volatile_state (DTCs, holiday, "
                "system_off). Read-only."
            ),
            inputSchema={
                "type": "object",
                "properties": {"system_id": {"type": "string"}},
                "additionalProperties": False,
            },
        ),
    ]


async def _run() -> None:
    cfg = ServerConfig.from_env()
    redactor = configure_logging(cfg.log_level)
    redactor.add(cfg.password)
    redactor.add(cfg.username)

    client = VaillantClient(cfg)
    cache = CacheManager(enabled=cfg.cache_enabled)
    tools = VaillantTools(client=client, cache=cache, cfg=cfg)

    server: Server = Server("unofficial-mcp4vaillant")

    @server.list_tools()  # type: ignore[no-untyped-call,untyped-decorator]
    async def list_tools() -> list[Tool]:
        return _tool_definitions()

    @server.call_tool()  # type: ignore[untyped-decorator]
    async def call_tool(name: str, arguments: dict[str, str]) -> list[TextContent]:
        try:
            if name == "vaillant_get_status":
                result = await tools.get_status(system_id=arguments.get("system_id"))
            elif name == "vaillant_get_devices":
                result = await tools.get_devices(system_id=arguments.get("system_id"))
            elif name == "vaillant_get_energy_report":
                result = await tools.get_energy_report(
                    system_id=arguments.get("system_id"),
                    time_range=arguments.get("time_range", "today"),
                    start_date=arguments.get("start_date"),
                    end_date=arguments.get("end_date"),
                    device_uuid=arguments.get("device_uuid"),
                )
            elif name == "vaillant_get_diagnostics":
                result = await tools.get_diagnostics(system_id=arguments.get("system_id"))
            else:
                raise VaillantError(f"unknown tool: {name}")
        except VaillantError as exc:
            payload = {"error_type": type(exc).__name__, "message": str(exc), **exc.payload}
            log.warning("tool %s raised %s", name, type(exc).__name__)
            raise RuntimeError(json.dumps(payload)) from exc

        return [TextContent(type="text", text=json.dumps(result, default=str, indent=2))]

    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def _shutdown(signum: int) -> None:
        log.info("received signal %s, shutting down", signum)
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _shutdown, sig)
        except NotImplementedError:
            # Windows: no add_signal_handler; rely on KeyboardInterrupt
            pass

    async with stdio_server() as (reader, writer):
        runner = asyncio.create_task(server.run(reader, writer, server.create_initialization_options()))
        stop_task = asyncio.create_task(stop_event.wait())
        _done, pending = await asyncio.wait({runner, stop_task}, return_when=asyncio.FIRST_COMPLETED)
        for t in pending:
            t.cancel()
        await client.close()


def main() -> None:
    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
