"""Shared pytest configuration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def system_fixture() -> dict:
    """Sanitized snapshot of a real aroTHERM plus + uniTOWER plus system."""
    return json.loads((FIXTURES / "system_aroTHERM_plus.json").read_text())
