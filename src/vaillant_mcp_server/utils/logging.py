"""Stderr logging with a runtime secret redactor.

MCP servers use stdout for the JSON-RPC channel, so all logs MUST go to stderr.
The redactor scrubs both runtime-registered secrets (credentials, tokens) and
data shaped like UUIDs or device serials before any record is emitted.
"""

from __future__ import annotations

import logging
import re
import sys
from typing import Final

REDACTED: Final[str] = "***REDACTED***"

# Vaillant-style serial: long digits + uppercase letter + digit, e.g. ...N3
_SERIAL_PATTERN = re.compile(r"\b\d{18,}[A-Z]\d\b")
_UUID_PATTERN = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_MIN_SECRET_LEN = 6


class SecretRedactor(logging.Filter):
    """Logging filter that scrubs secrets and PII-like patterns from messages."""

    def __init__(self) -> None:
        super().__init__()
        self._secrets: set[str] = set()

    def add(self, secret: str | None) -> None:
        """Register a secret to redact. Ignored if too short to be safe."""
        if not secret or len(secret) < _MIN_SECRET_LEN:
            return
        self._secrets.add(secret)

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        for secret in self._secrets:
            if secret in message:
                message = message.replace(secret, REDACTED)
        message = _SERIAL_PATTERN.sub(REDACTED, message)
        message = _UUID_PATTERN.sub(REDACTED, message)
        # Replace the record's args so subsequent .getMessage() returns redacted text
        record.msg = message
        record.args = None
        return True


def configure_logging(level: str = "INFO") -> SecretRedactor:
    """Configure root logger to write to stderr through the redactor."""
    redactor = SecretRedactor()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    handler.addFilter(redactor)
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
    return redactor
