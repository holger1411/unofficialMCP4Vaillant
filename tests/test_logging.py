from __future__ import annotations

import logging

from vaillant_mcp_server.utils.logging import SecretRedactor, configure_logging


def test_redactor_replaces_registered_secret():
    redactor = SecretRedactor()
    redactor.add("hunter2")
    record = logging.LogRecord("x", logging.INFO, "p", 1, "password=hunter2 ok", None, None)
    assert redactor.filter(record) is True
    assert "hunter2" not in record.getMessage()
    assert "***REDACTED***" in record.getMessage()


def test_redactor_skips_short_secrets():
    redactor = SecretRedactor()
    redactor.add("ab")  # too short, would replace too aggressively
    record = logging.LogRecord("x", logging.INFO, "p", 1, "blabber", None, None)
    redactor.filter(record)
    assert record.getMessage() == "blabber"


def test_redactor_handles_uuid_and_serial_patterns():
    redactor = SecretRedactor()
    msg = (
        "system 12345678-1234-1234-1234-123456789abc has serial 21234300202609650933144693N3"
    )
    record = logging.LogRecord("x", logging.INFO, "p", 1, msg, None, None)
    redactor.filter(record)
    final = record.getMessage()
    assert "12345678-1234-1234-1234-123456789abc" not in final
    assert "21234300202609650933144693N3" not in final
    assert "***" in final


def test_configure_logging_returns_redactor_for_registration(caplog):
    redactor = configure_logging("DEBUG")
    assert isinstance(redactor, SecretRedactor)
