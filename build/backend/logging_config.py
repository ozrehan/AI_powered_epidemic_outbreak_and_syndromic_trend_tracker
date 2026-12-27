"""Stage 6 — structured JSON logging with secret/PII redaction.

Every log line is one JSON object on a single line, so it can be
shipped to a file, journald, or a log collector without parsing
free text. Fields: ``ts`` (UTC ISO), ``level``, ``logger``,
``msg``, plus any extra fields the caller passed.

What is NEVER logged (redacted before the line is written)
----------------------------------------------------------
* Passwords (``password``, ``passwd``, ``pwd``) and password hashes.
* Tokens and secrets: ``token``, ``jwt``, ``secret``, ``api_key``,
  ``apikey``, ``authorization`` header values.
* Phone numbers: any value under a key containing ``phone`` or
  ``mobile``, and digit strings that look like Indian mobile
  numbers (10 digits starting 6-9, optionally +91) anywhere in
  a message.
* Full email addresses in messages are left as-is ONLY when the
  caller passes them as the structured ``actor`` field (audit
  needs to know who acted); emails inside free-text messages are
  redacted to ``<email>``.

Errors go to BOTH stderr and a rotating file
(``logs/app.log`` by default, 5 MB x 5 files). The file path and
level come from env: ``LOG_FILE``, ``LOG_LEVEL``.

Usage (coordinator wires it in main.py — see docs/HARDENING.md):
    from logging_config import setup_logging
    logger = setup_logging("epidemic-tracker")
    logger.info("ingest complete", extra={"rows": 12, "state": "Maharashtra"})
    logger.error("forecast failed", extra={"state": "Maharashtra"})
"""

import json
import logging
import logging.handlers
import os
import re
from datetime import datetime, timezone

# Keys whose VALUES are always redacted (case-insensitive substring match).
REDACTED_KEYS = (
    "password", "passwd", "pwd", "password_hash",
    "token", "jwt", "secret", "api_key", "apikey",
    "authorization", "phone", "mobile", "otp",
)

# Patterns redacted inside free-text messages.
_MOBILE_RE = re.compile(r"(?:\+91[\s-]?)?[6-9]\d{9}\b")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-~+/=]+")


def redact_value(key: str, value):
    """Redact a single structured field by its key name."""
    if key is None:
        return value
    lowered = str(key).lower()
    if any(bad in lowered for bad in REDACTED_KEYS):
        return "***REDACTED***"
    if isinstance(value, str):
        return redact_text(value)
    return value


def redact_text(text: str) -> str:
    """Redact secrets/PII inside a free-text string."""
    if not isinstance(text, str):
        return text
    text = _BEARER_RE.sub(r"\1***REDACTED***", text)
    text = _MOBILE_RE.sub("***PHONE***", text)
    text = _EMAIL_RE.sub("<email>", text)
    return text


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Extra fields are redacted by key."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact_text(record.getMessage()),
        }
        # Structured extras: everything the caller passed via extra={...}
        # except the standard LogRecord attributes.
        standard = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__)
        for key, value in record.__dict__.items():
            if key in standard or key in ("message", "asctime"):
                continue
            entry[key] = redact_value(key, value)
        if record.exc_info:
            entry["exc"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(entry, default=str)


def setup_logging(name: str = "epidemic-tracker",
                  level: str | None = None,
                  log_file: str | None = None) -> logging.Logger:
    """Configure root + named logger. Idempotent: safe to call twice.

    * stderr handler: always on, JSON lines.
    * file handler: rotating file (5 MB x 5), default logs/app.log.
      Set LOG_FILE="" to disable the file, LOG_FILE=/path to move it.
    """
    level_name = (level or os.environ.get("LOG_LEVEL", "INFO")).upper()
    level_no = getattr(logging, level_name, logging.INFO)
    file_path = log_file if log_file is not None else os.environ.get("LOG_FILE", "logs/app.log")

    logger = logging.getLogger(name)
    logger.setLevel(level_no)
    logger.propagate = False
    if logger.handlers:
        return logger  # already configured

    formatter = JsonFormatter()

    stderr_handler = logging.StreamHandler()
    stderr_handler.setFormatter(formatter)
    logger.addHandler(stderr_handler)

    if file_path:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
            file_handler = logging.handlers.RotatingFileHandler(
                file_path, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except OSError:
            # Logging must never break the app: stderr still works.
            logger.warning("could not open log file %s; stderr only", file_path)

    return logger
