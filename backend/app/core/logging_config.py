"""Secret-scrubbing logging setup."""
from __future__ import annotations

import logging
import re

_SECRET_PATTERNS = [
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(gsk_[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(xai-[0-9A-Za-z\-_]{16,})"),
    re.compile(r"(Bearer\s+[0-9A-Za-z\-_\.]+)", re.IGNORECASE),
]


def sanitize_text(text: str) -> str:
    """Redact API keys and bearer tokens from diagnostic messages."""
    cleaned = str(text)
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned[:400]


class SecretRedactingFilter(logging.Filter):
    """Ensure logs never emit configured API keys or authorization headers."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = sanitize_text(record.msg)
        if record.args:
            record.args = tuple(sanitize_text(a) if isinstance(a, str) else a for a in record.args)
        return True


def configure_logging() -> logging.Logger:
    logger = logging.getLogger("renewal_console")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        handler.addFilter(SecretRedactingFilter())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger
