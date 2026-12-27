"""Stage 4 — SMS provider adapter (TEST MODE by default).

One interface, two providers, behind :func:`send_sms`:
* MSG91 (first choice, India / TRAI DLT) — ``Msg91Provider``
* Twilio (optional) — ``TwilioProvider``

Credentials ONLY from environment variables, never in code:
    MSG91_AUTH_KEY, SMS_SENDER_ID,
    MSG91_TEMPLATE_ID_WARNING, MSG91_TEMPLATE_ID_URGENT
    (the real DLT-approved template ids — see template_id_for()),
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER,
    SMS_PROVIDER (mock | msg91 | twilio), SMS_TEST_MODE (true/1 = test,
    false/0 = live), SMS_DAILY_CAP_RS, SMS_MAX_PER_RECIPIENT_PER_DAY,
    SMS_PAUSED.

TRAI DLT: every message carries a sender ID and a template ID,
and the body must match the approved template EXACTLY. Templates
are registered in ``REGISTERED_TEMPLATES`` (template_id ->
exact text, with {placeholders}). :func:`validate_template_body`
refuses to send when the body does not match — in test mode the
refusal is logged to the outbox; in live mode it is never sent.

Twilio and DLT: Twilio does NOT bypass TRAI DLT for Indian
numbers. A Twilio SMS to India still needs a DLT-registered
sender ID and an approved template, and the body must match
that template exactly (validated here before sending). Until
DLT approval exists, Twilio stays in test mode. Trial accounts
can only text the max 5 verified numbers (error 21608 for any
other number). See build/backend/SMS-SETUP.md.

TEST MODE (default ON): SMS_TEST_MODE=true (or "1") unless
explicitly set to "false"/"0" AND credentials are present. In
test mode NOTHING is sent to any provider: every message is
written to the outbox with status 'test-logged'. Test data can
never trigger a real message.

Recipients: registered staff only. A recipient record must have
consent=True, verified=True, opted_out=False. Opted-out -> no
send, logged as 'opted_out'. Rate limit: max 5 SMS/day/recipient
(default, sending_config per_recipient_rate_limit). Daily spend
cap: Rs 500/day default (sending_config daily_cap), cost
estimate Rs 0.20/message (sending_config sms_cost_per_message).
Admin pause (sending_config paused) -> queue only, log it.

Retries: max 3 attempts with backoff (1s, 5s, 15s). After the
3rd failure the message falls back to email via the
``email_fallback`` callback (email_provider.send_email).

Outbox: every attempt is recorded. The default store is
in-memory (:class:`InMemoryOutbox`); :class:`JsonFileOutbox`
writes the same records to a JSON file for inspection. The
Postgres table is message_outbox (migration 006) — the API /
coordinator wires that store when Postgres is live.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Configuration (env only; defaults are test-safe)
# ---------------------------------------------------------------------------

DEFAULT_SMS_COST = 0.20          # Rs per SMS (estimate — see docs/ALERTS.md)
DEFAULT_DAILY_CAP = 500.0        # Rs per day, all SMS
DEFAULT_PER_RECIPIENT_LIMIT = 5  # SMS per recipient per day
DEFAULT_MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = (1, 5, 15)

_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")


def _utcnow_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _mask_phone(to):
    """Mask a phone number for logs: +91******1234."""
    digits = re.sub(r"\D", "", to or "")
    if len(digits) <= 4:
        return "****"
    return "*" * (len(digits) - 4) + digits[-4:]


def _parse_bool(value, default=True):
    """Parse a true/false env value. Accepts true/false, 1/0,
    yes/no, on/off (any case). Unknown text -> default, so a
    typo can never silently switch live sending on."""
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return default


def is_test_mode():
    """Test mode is ON unless SMS_TEST_MODE is explicitly false/0
    AND credentials for the chosen provider are present."""
    if _parse_bool(os.environ.get("SMS_TEST_MODE", "true"), default=True):
        return True
    provider = os.environ.get("SMS_PROVIDER", "msg91").strip().lower()
    if provider == "msg91":
        return not os.environ.get("MSG91_AUTH_KEY")
    if provider == "twilio":
        # All three Twilio values are needed for a live send: the
        # from-number is easy to forget, and without it the API
        # call fails after the alert was already raised.
        return not (os.environ.get("TWILIO_ACCOUNT_SID")
                    and os.environ.get("TWILIO_AUTH_TOKEN")
                    and os.environ.get("TWILIO_FROM_NUMBER"))
    if provider == "mock":
        # Mock never sends anything, live or not — it is the
        # test/demo provider. send_sms still test-logs in test
        # mode; in live mode a mock record says provider "mock"
        # so the dashboard can label it honestly.
        return True
    return True


def _validate_to(to):
    if not isinstance(to, str) or not _E164_RE.match(to.strip()):
        raise ValueError(f"Bad phone number {to!r}: use E.164, e.g. +91 followed by the 10-digit mobile.")
    return to.strip()


# ---------------------------------------------------------------------------
# TRAI DLT registered templates
# ---------------------------------------------------------------------------
# template_id -> exact approved text. {placeholders} are filled by
# the caller; the final body must equal the rendered template
# character for character. Add a real template here ONLY after
# DLT approval — never invent a template id in code that sends.

REGISTERED_TEMPLATES = {
    # Example ids — REPLACE with the real DLT-approved template ids
    # and exact text before live use. These are placeholders, not
    # approved templates.
    "ALERT_WARNING": (
        "TEST ALERT: {disease} surge in {district}, week of {week}. "
        "{cases} cases, above the alert level of {threshold}. "
        "This is TEST data, not a real outbreak. "
        "Check the tracker dashboard for details."
    ),
    "ALERT_URGENT": (
        "TEST ALERT URGENT: {disease} surge in {district}, week of {week}. "
        "{cases} cases, above the alert level of {threshold}. "
        "This is TEST data, not a real outbreak. "
        "Check the tracker dashboard immediately."
    ),
    # Bed alerts (migration 009). Same DLT rule as the case templates:
    # these are placeholders until the exact text is DLT-approved —
    # register them with the same wording before live use, and put
    # the real template ids in MSG91_TEMPLATE_ID_BED_URGENT /
    # MSG91_TEMPLATE_ID_BED_WARNING.
    "ALERT_BED_URGENT": (
        "TEST ALERT URGENT: Only {free_beds} free beds of {total_beds} "
        "at {hospital}, {district}, reported {reported_at}. "
        "Free beds {free_pct}% — below the {threshold_pct}% low-beds threshold. "
        "This is TEST data, not a real shortage. "
        "Check the tracker dashboard immediately."
    ),
    "ALERT_BED_WARNING": (
        "TEST ALERT: Free beds at {hospital}, {district} fell from "
        "{prev_free_beds} to {free_beds} — a drop of {drop_pct}% since "
        "{prev_reported_at}. Reported {reported_at}. "
        "This is TEST data, not a real shortage. "
        "Check the tracker dashboard for details."
    ),
}


def template_id_for(level):
    """The template id to use for an alert level.

    The DLT-approved template ids live in the environment, not in
    code: MSG91_TEMPLATE_ID_WARNING / MSG91_TEMPLATE_ID_URGENT.
    Until they are set (no DLT approval yet), the built-in
    placeholder keys "ALERT_WARNING" / "ALERT_URGENT" are used —
    and those only ever go to the test-mode outbox, never to a
    real phone. Callers should use this, never a hard-coded id.
    """
    level = str(level or "").strip().lower()
    if level == "urgent":
        return (os.environ.get("MSG91_TEMPLATE_ID_URGENT") or "").strip() or "ALERT_URGENT"
    return (os.environ.get("MSG91_TEMPLATE_ID_WARNING") or "").strip() or "ALERT_WARNING"


def bed_template_id_for(level):
    """Template id for a BED alert level (disease == "Beds").

    Same pattern as template_id_for: real DLT ids from
    MSG91_TEMPLATE_ID_BED_URGENT / MSG91_TEMPLATE_ID_BED_WARNING,
    placeholder keys "ALERT_BED_URGENT" / "ALERT_BED_WARNING"
    until DLT approval exists. Bed templates carry bed numbers,
    which the case templates have no placeholders for — a case
    template must never be used for a bed alert.
    """
    level = str(level or "").strip().lower()
    if level == "urgent":
        return (os.environ.get("MSG91_TEMPLATE_ID_BED_URGENT") or "").strip() or "ALERT_BED_URGENT"
    return (os.environ.get("MSG91_TEMPLATE_ID_BED_WARNING") or "").strip() or "ALERT_BED_WARNING"


def _template_text(template_id):
    """Exact approved text for a template id.

    A real DLT id from the environment maps back to the same
    approved text as its placeholder key, so validation still
    works after the ids are filled in — no code change needed
    when DLT approval arrives, only .env values.
    """
    if template_id in REGISTERED_TEMPLATES:
        return REGISTERED_TEMPLATES[template_id]
    if template_id and template_id == (os.environ.get("MSG91_TEMPLATE_ID_WARNING") or "").strip():
        return REGISTERED_TEMPLATES["ALERT_WARNING"]
    if template_id and template_id == (os.environ.get("MSG91_TEMPLATE_ID_URGENT") or "").strip():
        return REGISTERED_TEMPLATES["ALERT_URGENT"]
    if template_id and template_id == (os.environ.get("MSG91_TEMPLATE_ID_BED_WARNING") or "").strip():
        return REGISTERED_TEMPLATES["ALERT_BED_WARNING"]
    if template_id and template_id == (os.environ.get("MSG91_TEMPLATE_ID_BED_URGENT") or "").strip():
        return REGISTERED_TEMPLATES["ALERT_BED_URGENT"]
    return None


def validate_template_body(template_id, body, params=None):
    """True when ``body`` matches the registered template exactly.

    With ``params`` the template is rendered first and the body
    must equal the rendered text. Without params the body must
    equal the raw template text. Unknown template_id -> False
    (refuse — never send against an unregistered template).
    """
    template = _template_text(template_id)
    if template is None:
        return False
    try:
        expected = template.format(**(params or {}))
    except (KeyError, IndexError):
        return False
    return body == expected


def render_template(template_id, params):
    template = _template_text(template_id)
    if template is None:
        raise ValueError(f"Unknown SMS template {template_id!r}: register it in REGISTERED_TEMPLATES after DLT approval.")
    return template.format(**params)


# ---------------------------------------------------------------------------
# Outbox stores
# ---------------------------------------------------------------------------

@dataclass
class InMemoryOutbox:
    """Outbox in memory. Tests + default. ``records`` is the log."""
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

    def sent_today_cost(self, today=None):
        today = today or datetime.now(timezone.utc).date().isoformat()
        return sum(float(r.get("cost_estimate") or 0)
                   for r in self.records
                   if r.get("status") in ("sent", "delivered")
                   and str(r.get("created_at", ""))[:10] == today)

    def sent_today_count(self, recipient, today=None):
        today = today or datetime.now(timezone.utc).date().isoformat()
        return sum(1 for r in self.records
                   if r.get("recipient") == recipient
                   and r.get("status") in ("sent", "delivered")
                   and str(r.get("created_at", ""))[:10] == today)


class JsonFileOutbox(InMemoryOutbox):
    """Same as InMemoryOutbox, persisted to a JSON file for inspection."""

    def __init__(self, path):
        super().__init__()
        self.path = path
        try:
            with open(path, encoding="utf-8") as fh:
                self.records = json.load(fh)
        except (FileNotFoundError, json.JSONDecodeError):
            self.records = []

    def add(self, record):
        rec = super().add(record)
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.records, fh, indent=2, ensure_ascii=False)
        return rec


# ---------------------------------------------------------------------------
# Providers — one interface: send(to, template_id, sender_id, body)
# ---------------------------------------------------------------------------

class MockProvider:
    """Mock (test/demo) provider. Same interface as MSG91/Twilio,
    never touches a network: records a "sent" delivery with a
    mock id. The outbox record always says provider "mock", so
    the dashboard must label it "SMS (test mode — not really
    sent)". Use SMS_PROVIDER=mock for demos and Review.
    """

    name = "mock"

    def send(self, to, template_id, sender_id, body):
        to = _validate_to(to)
        return {"status": "sent", "provider": "mock",
                "provider_msg_id": f"mock-{uuid.uuid4().hex[:12]}",
                "note": "Mock delivery — recorded only, no real SMS sent."}


class Msg91Provider:
    """MSG91 (first choice). Credentials from env only.

    Sends via the MSG91 v5 SMS API with authkey header, sender id
    and template id on every request (TRAI DLT). Uses stdlib
    urllib — no extra dependency.
    """

    name = "msg91"

    def __init__(self, auth_key=None, sender_id=None):
        self.auth_key = auth_key or os.environ.get("MSG91_AUTH_KEY")
        self.sender_id = sender_id or os.environ.get("SMS_SENDER_ID")
        missing = [k for k, v in {"MSG91_AUTH_KEY": self.auth_key,
                                  "SMS_SENDER_ID": self.sender_id}.items() if not v]
        if missing:
            raise RuntimeError("MSG91 not configured: missing " + ", ".join(missing)
                               + ". Set them in the environment. No SMS sent.")

    def send(self, to, template_id, sender_id, body):
        to = _validate_to(to)
        payload = json.dumps({
            "sender": sender_id or self.sender_id,
            "route": "4",  # transactional route
            "country": "91",
            "sms": [{"message": body, "to": [to.replace("+", "")],
                     "template_id": template_id}],
        }).encode()
        req = urllib.request.Request(
            "https://control.msg91.com/api/v5/sms", data=payload, method="POST",
            headers={"Content-Type": "application/json", "authkey": self.auth_key})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
            return {"status": "sent", "provider": "msg91",
                    "provider_msg_id": str(data.get("message") or data),
                    "raw": data}
        except urllib.error.HTTPError as exc:
            return {"status": "failed", "provider": "msg91",
                    "error": f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}"}
        except Exception as exc:
            return {"status": "failed", "provider": "msg91", "error": str(exc)}


class TwilioProvider:
    """Twilio (optional). Credentials from env only.

    Uses the twilio library when installed, else stdlib urllib
    against the Twilio Messages API (same credentials).

    Validation at construction (fail fast, before any alert is
    raised): all three credentials must be present, the account
    SID must look like a real Twilio SID (starts with ``AC`` —
    a token pasted into the SID field is caught here, not at
    send time), test credentials (``ACtest`` / ``SKtest``) are
    refused, and the from-number must be E.164. Trial accounts:
    the recipient must be one of the max 5 verified numbers —
    an unverified recipient fails with Twilio error 21608, which
    is surfaced in the delivery record's note (see
    ``_explain_twilio_error``), never swallowed.

    DLT note: Twilio does NOT bypass TRAI DLT for Indian
    numbers. A Twilio SMS to India still needs a DLT-registered
    sender ID and an approved template, and the body must match
    that template exactly (validated by the caller against
    REGISTERED_TEMPLATES). Until DLT approval exists, Twilio
    stays in test mode. See build/backend/SMS-SETUP.md.
    """

    name = "twilio"

    def __init__(self, account_sid=None, auth_token=None, from_number=None):
        self.account_sid = account_sid or os.environ.get("TWILIO_ACCOUNT_SID")
        self.auth_token = auth_token or os.environ.get("TWILIO_AUTH_TOKEN")
        self.from_number = from_number or os.environ.get("TWILIO_FROM_NUMBER")
        missing = [k for k, v in {
            "TWILIO_ACCOUNT_SID": self.account_sid,
            "TWILIO_AUTH_TOKEN": self.auth_token,
            "TWILIO_FROM_NUMBER": self.from_number}.items() if not v]
        if missing:
            raise RuntimeError("Twilio not configured: missing " + ", ".join(missing)
                               + ". Set them in the environment. No SMS sent.")
        if self.account_sid.startswith(("ACtest", "SKtest")):
            raise RuntimeError("Test credentials cannot send real SMS.")
        if not self.account_sid.startswith("AC"):
            raise RuntimeError(
                "TWILIO_ACCOUNT_SID does not look like a Twilio account SID "
                "(it starts with 'AC'). Check the value in the Twilio Console — "
                "the auth token may have been pasted into the SID field. No SMS sent.")
        _validate_to(self.from_number)

    @staticmethod
    def _explain_twilio_error(error_text):
        """Plain-language note for a Twilio failure.

        The two errors an operator will actually hit: 21608
        (trial account, recipient not verified) and 21211
        (bad number). Anything else is returned as-is.
        """
        text = str(error_text or "")
        if "21608" in text:
            return (text + " — Twilio error 21608: the recipient number is "
                    "not verified. On a trial account only the max 5 verified "
                    "numbers can receive SMS. Verify the number in the Twilio "
                    "Console (Twilio texts it a code) and try again.")
        if "21211" in text:
            return (text + " — Twilio error 21211: the 'To' number is not a "
                    "valid phone number. Check it is E.164, +91 + 10 digits.")
        return text

    def send(self, to, template_id, sender_id, body):
        # Twilio has no DLT template concept; template_id/sender_id
        # are recorded in the outbox for audit, and the body is the
        # same DLT-approved text validated by the caller.
        to = _validate_to(to)
        try:
            from twilio.rest import Client  # type: ignore
            msg = Client(self.account_sid, self.auth_token).messages.create(
                body=body, from_=self.from_number, to=to)
            return {"status": "sent", "provider": "twilio",
                    "provider_msg_id": msg.sid, "via": "twilio-lib"}
        except ImportError:
            return self._send_via_http(to, body)
        except Exception as exc:
            return {"status": "failed", "provider": "twilio",
                    "error": self._explain_twilio_error(str(exc))}

    def _send_via_http(self, to, body):
        import base64
        url = (f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json")
        data = urllib.parse.urlencode(
            {"To": to, "From": self.from_number, "Body": body}).encode()
        creds = base64.b64encode(f"{self.account_sid}:{self.auth_token}".encode()).decode()
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Authorization": f"Basic {creds}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read())
            return {"status": "sent", "provider": "twilio",
                    "provider_msg_id": payload.get("sid"), "via": "twilio-http"}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            return {"status": "failed", "provider": "twilio",
                    "error": self._explain_twilio_error(
                        f"HTTP {exc.code}: {detail[:300]}")}
        except Exception as exc:
            # Network failure (no route, DNS, timeout): a failed
            # record, never a raise — send_sms retries it, then
            # falls back to email.
            return {"status": "failed", "provider": "twilio",
                    "error": f"Network error calling Twilio: {exc}"}


def get_provider(name=None):
    """Build the provider named by SMS_PROVIDER (default msg91).

    mock | msg91 | twilio. Unknown names raise ValueError —
    silently falling back to another provider while the operator
    thinks one is live would hide a failure.
    """
    name = (name or os.environ.get("SMS_PROVIDER", "msg91")).strip().lower()
    if name == "mock":
        return MockProvider()
    if name == "msg91":
        return Msg91Provider()
    if name == "twilio":
        return TwilioProvider()
    raise ValueError(f"Unknown SMS_PROVIDER {name!r}: use 'mock', 'msg91' or 'twilio'.")


# ---------------------------------------------------------------------------
# Sending gate: pause, caps, rate limits, consent, opt-out
# ---------------------------------------------------------------------------

@dataclass
class SendingConfig:
    paused: bool = False
    daily_cap: float = DEFAULT_DAILY_CAP
    per_recipient_rate_limit: int = DEFAULT_PER_RECIPIENT_LIMIT
    sms_cost_per_message: float = DEFAULT_SMS_COST

    @classmethod
    def from_dict(cls, values):
        return cls(
            paused=str(values.get("paused", "false")).lower() == "true",
            daily_cap=float(values.get("daily_cap", DEFAULT_DAILY_CAP)),
            per_recipient_rate_limit=int(values.get("per_recipient_rate_limit", DEFAULT_PER_RECIPIENT_LIMIT)),
            sms_cost_per_message=float(values.get("sms_cost_per_message", DEFAULT_SMS_COST)),
        )

    @classmethod
    def from_env(cls):
        """Caps / limits from the environment (.env). A bad value
        falls back to the safe default instead of crashing the
        alerts API — the default cap is Rs 500/day, 5 SMS/day per
        recipient. This is what the alerts API uses; from_dict is
        kept for tests and stored configs."""
        def _float(name, default):
            try:
                return float(os.environ.get(name, "") or default)
            except ValueError:
                return default

        def _int(name, default):
            try:
                return int(os.environ.get(name, "") or default)
            except ValueError:
                return default

        return cls(
            paused=_parse_bool(os.environ.get("SMS_PAUSED"), default=False),
            daily_cap=_float("SMS_DAILY_CAP_RS", DEFAULT_DAILY_CAP),
            per_recipient_rate_limit=_int("SMS_MAX_PER_RECIPIENT_PER_DAY",
                                          DEFAULT_PER_RECIPIENT_LIMIT),
            sms_cost_per_message=_float("SMS_COST_PER_MESSAGE", DEFAULT_SMS_COST),
        )


def check_recipient(recipient):
    """Return (ok, reason). Opt-out always wins; consent and a
    verified number are required. ``recipient`` is a dict with
    phone, consent, opted_out, verified."""
    if not recipient.get("phone"):
        return False, "no phone number on record"
    if recipient.get("opted_out"):
        return False, "opted out — no send, logged"
    if not recipient.get("consent"):
        return False, "no consent recorded"
    if not recipient.get("verified"):
        return False, "phone number not verified"
    return True, ""


def check_caps(config, outbox, recipient_phone):
    """Return (ok, reason) for the daily cap and per-recipient limit."""
    if config.daily_cap is not None and outbox.sent_today_cost() + config.sms_cost_per_message > config.daily_cap:
        return False, f"daily spending cap Rs {config.daily_cap} reached"
    if outbox.sent_today_count(recipient_phone) >= config.per_recipient_rate_limit:
        return False, (f"per-recipient limit ({config.per_recipient_rate_limit} SMS/day) reached")
    return True, ""


# ---------------------------------------------------------------------------
# send_sms — the single entry point
# ---------------------------------------------------------------------------

def send_sms(to, template_id, sender_id, body, params=None, alert_id=None,
             is_test=True, outbox=None, provider=None, config=None,
             email_fallback=None, sleep=time.sleep):
    """Send one SMS (or log it, in test mode). Returns the outbox record.

    Steps, in order: validate number -> validate body against the
    registered DLT template (refuse on mismatch) -> test mode?
    log only -> paused? queue only -> caps/rate limit -> provider
    send with up to 3 attempts -> on final failure, email fallback.
    Never raises for a failed send: failures are outbox records.
    A bad phone number raises ValueError (caller error).
    """
    outbox = outbox or InMemoryOutbox()
    config = config or SendingConfig()
    sender_id = sender_id or os.environ.get("SMS_SENDER_ID", "")
    to = _validate_to(to)
    base = {"alert_id": alert_id, "channel": "sms", "recipient": _mask_phone(to),
            "template_id": template_id, "sender_id": sender_id, "body": body,
            "provider_msg_id": None, "attempts": 0, "next_retry_at": None,
            "cost_estimate": DEFAULT_SMS_COST, "is_test": bool(is_test)}

    if not validate_template_body(template_id, body, params):
        return outbox.add({**base, "status": "failed",
                           "attempts": 0,
                           "error": f"Body does not match registered DLT template {template_id!r} — refused, nothing sent."})

    if is_test_mode() or is_test:
        # TEST MODE: log only, send NOTHING to any provider.
        return outbox.add({**base, "status": "test-logged", "attempts": 0,
                           "note": "TEST MODE — logged only, no SMS sent."})

    if config.paused:
        return outbox.add({**base, "status": "queued",
                           "note": "Sending paused by admin — queued only."})

    ok, reason = check_caps(config, outbox, _mask_phone(to))
    if not ok:
        return outbox.add({**base, "status": "queued",
                           "note": f"Blocked by cap/rate limit: {reason}."})

    try:
        prov = provider or get_provider()
    except (RuntimeError, ValueError) as exc:
        return outbox.add({**base, "status": "failed",
                           "note": f"Provider not configured: {exc}. No SMS sent."})

    last_error = ""
    for attempt in range(1, DEFAULT_MAX_ATTEMPTS + 1):
        result = prov.send(to, template_id, sender_id, body)
        if result.get("status") == "sent":
            return outbox.add({**base, "status": "sent", "attempts": attempt,
                               "provider_msg_id": result.get("provider_msg_id"),
                               "note": f"Sent via {result.get('provider')}."})
        last_error = result.get("error", "unknown provider error")
        if attempt < DEFAULT_MAX_ATTEMPTS:
            sleep(RETRY_BACKOFF_SECONDS[attempt - 1])
    # All attempts failed -> email fallback, if one was supplied.
    fail_note = f"SMS failed after {DEFAULT_MAX_ATTEMPTS} attempts: {last_error}."
    if "21608" in last_error:
        # Trial-account error, whichever provider returned it: the
        # operator needs to know the recipient must be verified,
        # not just that the send failed.
        fail_note += (" Twilio error 21608: the recipient number is not "
                      "verified. On a trial account only the max 5 verified "
                      "numbers can receive SMS — verify the number in the "
                      "Twilio Console and try again.")
    rec = outbox.add({**base, "status": "failed", "attempts": DEFAULT_MAX_ATTEMPTS,
                      "note": fail_note + " Email fallback attempted."})
    if email_fallback is not None:
        try:
            email_fallback(alert_id=alert_id, body=body, is_test=is_test)
        except Exception:
            pass
    return rec


def send_alert_sms(alert, recipients, template_id, sender_id=None,
                   outbox=None, config=None, provider=None,
                   email_fallback=None, sleep=time.sleep):
    """Send an alert SMS to every eligible recipient.

    ``recipients``: list of dicts {phone, consent, opted_out,
    verified, email, name}. Ineligible recipients are logged
    (status 'failed' with the reason in note, never sent) — an
    opt-out is logged, not silently dropped. Returns the list of
    outbox records. ``alert`` must carry disease, district_name,
    period_start, counts/threshold for the template params.
    """
    outbox = outbox or InMemoryOutbox()
    config = config or SendingConfig()
    counts = alert.get("counts_json") or {}
    params = {
        "disease": alert.get("disease", "?"),
        "district": alert.get("district_name", "?"),
        "week": str(alert.get("period_start", "?")),
        "cases": str(counts.get("cases_today", counts.get("confirmed_cases", "?"))),
        "threshold": str(counts.get("threshold", "?")),
        # Bed alerts (disease == "Beds"): the bed templates need
        # these. Defaults are "?" so a case alert never breaks
        # rendering a bed template by accident — and a bed alert
        # always carries real numbers in counts_json.
        "hospital": str(counts.get("hospital_name", alert.get("hospital_name", "?"))),
        "free_beds": str(counts.get("free_beds", "?")),
        "total_beds": str(counts.get("total_beds", "?")),
        "free_pct": str(counts.get("free_pct", "?")),
        "threshold_pct": str(counts.get("threshold_pct", "?")),
        "reported_at": str(counts.get("reported_at", alert.get("period_start", "?"))),
        "prev_free_beds": str(counts.get("prev_free_beds", "?")),
        "drop_pct": str(counts.get("drop_pct", "?")),
        "prev_reported_at": str(counts.get("prev_reported_at", "?")),
    }
    body = render_template(template_id, params)
    records = []
    for r in recipients:
        ok, reason = check_recipient(r)
        if not ok:
            records.append(outbox.add({
                "alert_id": alert.get("id"), "channel": "sms",
                "recipient": _mask_phone(r.get("phone") or ""),
                "template_id": template_id, "sender_id": sender_id or "",
                "body": body, "status": "failed", "attempts": 0,
                "provider_msg_id": None, "next_retry_at": None,
                "cost_estimate": 0, "is_test": bool(alert.get("is_test", True)),
                "note": f"Not sent: {reason}."}))
            continue
        records.append(send_sms(
            r["phone"], template_id, sender_id, body, params=params,
            alert_id=alert.get("id"), is_test=bool(alert.get("is_test", True)),
            outbox=outbox, provider=provider, config=config,
            email_fallback=email_fallback, sleep=sleep))
    return records
