"""Sanitize a probe.py JSON dump for use as a test fixture.

Replaces serial numbers, system_id, device_uuid, address, and home_name
with deterministic dummy values so the fixture is safe to commit.
"""

from __future__ import annotations

import json
import re
import sys
import uuid
from pathlib import Path

UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
SERIAL_RE = re.compile(r"\b\d{20,}[A-Z]\d\b")

REPLACEMENTS = {
    "system_id": "11111111-1111-1111-1111-111111111111",
    "address_street": "Example Street 1",
    "address_city": "Exampleton",
    "address_postal_code": "00000",
    "home_name": "Test Home",
    # Generic install-date / last-data window so the fixture does not reveal
    # when the user's real device first reported. Keep first_data < last_data
    # by ~3 weeks so any code that diffs them sees a sensible window.
    "first_data": "2024-01-01T00:00:00Z",
    "last_data": "2024-01-21T00:00:00Z",
}


def replace_uuid_in_text(text: str) -> str:
    seen: dict[str, str] = {}
    def repl(m: re.Match[str]) -> str:
        original = m.group(0)
        if original not in seen:
            seen[original] = str(uuid.UUID(int=len(seen) + 1))
        return seen[original]
    return UUID_RE.sub(repl, text)


def replace_serials(text: str) -> str:
    return SERIAL_RE.sub("00000000000000000000A0", text)


def main(in_path: str, out_path: str) -> int:
    raw = Path(in_path).read_text()
    raw = replace_uuid_in_text(raw)
    raw = replace_serials(raw)
    data = json.loads(extract_first_json(raw))
    sanitize_address_and_name(data)
    Path(out_path).write_text(json.dumps(data, indent=2, ensure_ascii=False))
    print(f"Sanitized fixture written to {out_path}")
    return 0


def extract_first_json(raw: str) -> str:
    """probe.py prints log lines before the JSON. Find the first '{' and parse from there."""
    start = raw.index("{")
    depth = 0
    for i, ch in enumerate(raw[start:], start=start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return raw[start : i + 1]
    raise ValueError("Unbalanced braces in probe output")


def sanitize_address_and_name(node: object) -> None:
    if isinstance(node, dict):
        if "address" in node and isinstance(node["address"], dict):
            node["address"]["street"] = REPLACEMENTS["address_street"]
            node["address"]["city"] = REPLACEMENTS["address_city"]
            node["address"]["postal_code"] = REPLACEMENTS["address_postal_code"]
        if "home_name" in node:
            node["home_name"] = REPLACEMENTS["home_name"]
        # Per-device install / last-seen timestamps reveal when the real
        # heat pump was commissioned and when the snapshot was taken.
        if "first_data" in node:
            node["first_data"] = REPLACEMENTS["first_data"]
        if "last_data" in node:
            node["last_data"] = REPLACEMENTS["last_data"]
        for v in node.values():
            sanitize_address_and_name(v)
    elif isinstance(node, list):
        for v in node:
            sanitize_address_and_name(v)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
