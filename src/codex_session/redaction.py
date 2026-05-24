"""Redaction helpers for secrets before storage or display."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

SECRET_VALUE = "[REDACTED]"
SENSITIVE_KEY_PARTS = ("token", "password", "secret", "api_key", "apikey", "authorization")

_AUTH_RE = re.compile(r"(Authorization\s*:\s*)(?:Bearer\s+)?[A-Za-z0-9._~+/=-]{8,}", re.I)
_OPENAI_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b")


def redact_text(text: str | None) -> str | None:
    """Return text with common credential patterns replaced.

    Args:
        text: Input text that may include credentials.

    Returns:
        The redacted text, or `None` when the input is `None`.
    """

    if text is None:
        return None
    redacted = _AUTH_RE.sub(r"\1" + SECRET_VALUE, text)
    return _OPENAI_KEY_RE.sub(SECRET_VALUE, redacted)


def redact_mapping(value: Any) -> Any:
    """Recursively redact mappings and sequences by key and string pattern."""

    if isinstance(value, Mapping):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if any(part in str(key).lower() for part in SENSITIVE_KEY_PARTS):
                redacted[str(key)] = SECRET_VALUE
            else:
                redacted[str(key)] = redact_mapping(item)
        return redacted
    if isinstance(value, list):
        return [redact_mapping(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
