"""Stage 4 — email provider (TEST MODE by default).

Same outbox pattern as sms_provider.py: every email is recorded
in the outbox first, and in test mode NOTHING is sent — the
message is logged with status 'test-logged'.

Live sending is SMTP only, credentials from environment only:
    SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASSWORD,
    SMTP_FROM (or ALERT_EMAIL_FROM — same thing, the address
    alerts come from), SMTP_USE_TLS (default true).
    Alert recipients: ALERT_EMAIL_TO (or ALERT_EMAIL_RECIPIENTS),
    comma-separated.
EMAIL_TEST_MODE=true (default) means test mode; live only when
explicitly false/"0" AND SMTP credentials are present.

The SMS provider falls back to this module when SMS fails after
3 attempts (see sms_provider.send_sms, email_fallback callback).
"""

from __future__ import annotations

import os
import smtplib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage


def _utcnow_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _parse_bool(value, default=True):
    """Parse a true/false env value (true/false, 1/0, yes/no,
    on/off). Unknown text -> default, so a typo can never
    silently switch live sending on."""
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return default


def _smtp_from():
    """The address alert mail comes from: ALERT_EMAIL_FROM first,
    then SMTP_FROM, then the SMTP login. Both names are accepted
    so .env only needs the one the user remembers."""
    return (os.environ.get("ALERT_EMAIL_FROM") or "").strip() \
        or (os.environ.get("SMTP_FROM") or "").strip()


def get_alert_email_recipients():
    """Alert email recipients from the environment:
    ALERT_EMAIL_TO first, ALERT_EMAIL_RECIPIENTS as the older
    name. Comma-separated. Empty list = no email configured."""
    raw = (os.environ.get("ALERT_EMAIL_TO") or "").strip() \
        or (os.environ.get("ALERT_EMAIL_RECIPIENTS") or "").strip()
    return [r.strip() for r in raw.split(",") if r.strip()]


def is_test_mode():
    if _parse_bool(os.environ.get("EMAIL_TEST_MODE", "true"), default=True):
        return True
    return not (os.environ.get("SMTP_HOST") and os.environ.get("SMTP_USER")
                and os.environ.get("SMTP_PASSWORD"))


@dataclass
class InMemoryEmailOutbox:
    records: list = field(default_factory=list)

    def add(self, record):
        record = dict(record)
        record.setdefault("id", f"out-{uuid.uuid4().hex[:12]}")
        record.setdefault("created_at", _utcnow_iso())
        self.records.append(record)
        return dict(record)

    def list(self, alert_id=None, status=None):
        out = list(self.records)
        if alert_id is not None:
            out = [r for r in out if r.get("alert_id") == alert_id]
        if status is not None:
            out = [r for r in out if r.get("status") == status]
        return [dict(r) for r in out]


def format_alert_email(alert, is_test=True):
    """Subject + body for an alert email. TEST is the first word
    of the subject for test/synthetic data, so nobody mistakes a
    drill for a real outbreak."""
    disease = alert.get("disease", "?")
    district = alert.get("district_name", "?")
    state = alert.get("state_ut", "?")
    level = alert.get("level", "?")
    week = str(alert.get("period_start", "?"))
    counts = alert.get("counts_json") or {}
    reason = alert.get("plain_reason", "")
    test = bool(is_test or alert.get("is_test"))
    prefix = "TEST ALERT" if test else "OUTBREAK ALERT"
    if disease == "Beds" and counts.get("hospital_name"):
        # Bed alert: hospital + bed numbers in the subject, so the
        # shortage is visible without opening the mail.
        subject = (f"{prefix} — {level}: Beds at {counts['hospital_name']}, "
                   f"{district}, {state} "
                   f"({counts.get('free_beds', '?')} free of "
                   f"{counts.get('total_beds', '?')}, reported {week})")
    else:
        subject = f"{prefix} — {level}: {disease} in {district}, {state} (week of {week})"
    lines = [
        subject,
        "",
        reason,
        "",
        f"Level: {level}",
        f"District: {district}, {state}",
        f"Disease: {disease}",
        f"Week: {week}",
        f"Counts: {counts}",
        f"Data dates: {alert.get('data_dates') or '?'}",
        f"Source: {alert.get('source') or '?'}",
        "",
        "This is TEST data, not a real outbreak." if test
        else "This is based on reported data. Verify with the district surveillance officer before acting.",
        "",
        "Act: open the tracker dashboard, acknowledge the alert, and follow the district response plan.",
    ]
    return subject, "\n".join(lines)


def send_email(to, subject, body, alert_id=None, is_test=True,
               outbox=None, smtp_config=None):
    """Send one email, or log it in test mode. Returns the outbox
    record. Never raises for a failed send — failures are records.
    A missing/invalid address raises ValueError (caller error).
    """
    if not to or "@" not in str(to):
        raise ValueError(f"Bad email address {to!r}.")
    outbox = outbox or InMemoryEmailOutbox()
    base = {"alert_id": alert_id, "channel": "email", "recipient": to,
            "template_id": None, "sender_id": _smtp_from(),
            "body": body, "subject": subject, "provider_msg_id": None,
            "attempts": 0, "next_retry_at": None, "cost_estimate": 0,
            "is_test": bool(is_test)}
    if is_test_mode() or is_test:
        return outbox.add({**base, "status": "test-logged",
                           "note": "TEST MODE — logged only, no email sent."})
    cfg = smtp_config or {}
    host = cfg.get("host") or os.environ.get("SMTP_HOST")
    port = int(cfg.get("port") or os.environ.get("SMTP_PORT", "587"))
    user = cfg.get("user") or os.environ.get("SMTP_USER")
    password = cfg.get("password") or os.environ.get("SMTP_PASSWORD")
    from_addr = cfg.get("from") or _smtp_from() or user
    use_tls = str(cfg.get("use_tls", os.environ.get("SMTP_USE_TLS", "true"))).lower() == "true"
    if not (host and user and password):
        return outbox.add({**base, "status": "failed",
                           "note": "SMTP not configured: missing SMTP_HOST/SMTP_USER/SMTP_PASSWORD. No email sent."})
    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(host, port, timeout=30) as server:
            if use_tls:
                server.starttls()
            server.login(user, password)
            server.send_message(msg)
        return outbox.add({**base, "status": "sent", "attempts": 1,
                           "note": "Sent via SMTP."})
    except Exception as exc:
        return outbox.add({**base, "status": "failed", "attempts": 1,
                           "note": f"SMTP send failed: {exc}"})


def send_alert_email(alert, recipients, outbox=None, smtp_config=None):
    """Send an alert email to each recipient address. Returns the
    list of outbox records."""
    outbox = outbox or InMemoryEmailOutbox()
    subject, body = format_alert_email(alert, is_test=bool(alert.get("is_test", True)))
    return [send_email(r, subject, body, alert_id=alert.get("id"),
                       is_test=bool(alert.get("is_test", True)),
                       outbox=outbox, smtp_config=smtp_config)
            for r in recipients]
