"""Connectivity probe for myPyllant.

Logs in with the credentials from .env, lists all systems and dumps the
shape of what's available (zones, DHW, ventilation, diagnostic codes, etc.)
so we can design the MCP tools against the real data.

Run from project root:
    .venv/bin/python scripts/probe.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

# Tiny .env loader (no extra dep)
def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


load_env(Path(__file__).resolve().parent.parent / ".env")

from myPyllant.api import MyPyllantAPI  # noqa: E402


def safe_dump(obj, depth: int = 0, max_depth: int = 4):
    """Best-effort serialization of arbitrary myPyllant objects to JSON-ish dict."""
    if depth > max_depth:
        return f"<...truncated at depth {depth}>"
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, (list, tuple)):
        return [safe_dump(x, depth + 1, max_depth) for x in obj]
    if isinstance(obj, dict):
        return {str(k): safe_dump(v, depth + 1, max_depth) for k, v in obj.items()}
    # Dataclass-like / pydantic-like: try __dict__ then attribute introspection
    if hasattr(obj, "__dict__"):
        out = {"__type__": type(obj).__name__}
        for k, v in vars(obj).items():
            if k.startswith("_"):
                continue
            try:
                out[k] = safe_dump(v, depth + 1, max_depth)
            except Exception as exc:  # noqa: BLE001
                out[k] = f"<unserializable: {exc}>"
        return out
    return repr(obj)


async def main() -> int:
    user = os.environ.get("VAILLANT_USERNAME")
    pwd = os.environ.get("VAILLANT_PASSWORD")
    brand = os.environ.get("VAILLANT_BRAND", "vaillant")
    country = os.environ.get("VAILLANT_COUNTRY", "germany")

    if not user or not pwd:
        print("ERROR: VAILLANT_USERNAME and VAILLANT_PASSWORD must be set in .env", file=sys.stderr)
        return 2

    print(f"Logging in: brand={brand} country={country} user={user[:3]}***")

    async with MyPyllantAPI(user, pwd, brand, country) as api:
        print("Login OK. Token type:", type(api.access_token).__name__ if hasattr(api, "access_token") else "?")

        systems = []
        async for system in api.get_systems():
            systems.append(system)

        print(f"Found {len(systems)} system(s).")

        for i, system in enumerate(systems):
            print(f"\n===== SYSTEM #{i} =====")
            dumped = safe_dump(system, max_depth=5)
            print(json.dumps(dumped, indent=2, ensure_ascii=False, default=str))

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
