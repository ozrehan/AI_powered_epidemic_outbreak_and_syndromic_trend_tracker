"""Twilio SMS provider tests (pytest).

Run from build/backend:
    python -m pytest tests/test_twilio.py -v

What this proves, without ever sending a real SMS:
* TwilioProvider refuses to be built without all three credentials,
  with test credentials, with a SID that does not start with "AC",
  or with a bad from-number — fail fast, before any alert is raised.
* Test mode is the default and is honoured: with SMS_TEST_MODE=true
  (or a missing credential) the Twilio adapter is never called and
  the message is logged as "test-logged".
* Provider selection works for mock / msg91 / twilio, and an unknown
  name raises instead of silently falling back.
* A failing Twilio send retries exactly 3 times, then falls back
  to email. Trial error 21608 (unverified recipient) is surfaced
  in plain language in the delivery record.
* The Twilio library path and the stdlib-urllib HTTP fallback both
  return delivery records (sent / failed) — a network failure is a
  failed record, never a raise.
* The existing Pune TEST flow (60 cases, Urgent) goes through the
  Twilio adapter in test mode with no network call at all.

No test here touches the network: the Twilio library and
urllib.request.urlopen are stubbed wherever a send path is
exercised, and the live-mode tests use fake providers.
"""

import io
import os
import sys
import urllib.error
from datetime import date
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sms_provider import (  # noqa: E402
    InMemoryOutbox,
    MockProvider,
    Msg91Provider,
    TwilioProvider,
    get_provider,
    is_test_mode,
    render_template,
    send_alert_sms,
    send_sms,
)

SID = "AC" + "0" * 32
TOKEN = "test-auth-token-for-tests-only"
FROM = "+15005550006"  # Twilio's documented test number (never dialled here)
TO = "+919876543210"


def _twilio_env(monkeypatch, test_mode="0"):
    """Live-mode env for Twilio, with dummy credentials."""
    monkeypatch.setenv("SMS_TEST_MODE", test_mode)
    monkeypatch.setenv("SMS_PROVIDER", "twilio")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", SID)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("TWILIO_FROM_NUMBER", FROM)


def _body():
    return render_template("ALERT_WARNING", {
        "disease": "Dengue", "district": "Pune",
        "week": "2026-12-14", "cases": "60", "threshold": "50"})


def _params():
    return {"disease": "Dengue", "district": "Pune",
            "week": "2026-12-14", "cases": "60", "threshold": "50"}


class FakeProvider:
    """Counts calls; succeeds or fails on demand. Never touches a network."""
    def __init__(self, fail=False, error="simulated provider failure"):
        self.fail = fail
        self.error = error
        self.calls = []

    def send(self, to, template_id, sender_id, body):
        self.calls.append((to, template_id, sender_id, body))
        if self.fail:
            return {"status": "failed", "provider": "fake", "error": self.error}
        return {"status": "sent", "provider": "fake", "provider_msg_id": "fake-123"}


# ---------------------------------------------------------------------------
# Construction-time validation (fail fast, before any alert is raised)
# ---------------------------------------------------------------------------

def test_twilio_provider_missing_credentials_raises(monkeypatch):
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    monkeypatch.delenv("TWILIO_FROM_NUMBER", raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        TwilioProvider()
    with pytest.raises(RuntimeError, match="TWILIO_AUTH_TOKEN"):
        TwilioProvider(account_sid=SID)
    with pytest.raises(RuntimeError, match="TWILIO_FROM_NUMBER"):
        TwilioProvider(account_sid=SID, auth_token=TOKEN)


def test_twilio_provider_rejects_test_credentials():
    with pytest.raises(RuntimeError, match="Test credentials"):
        TwilioProvider(account_sid="ACtest123", auth_token=TOKEN, from_number=FROM)
    with pytest.raises(RuntimeError, match="Test credentials"):
        TwilioProvider(account_sid="SKtest123", auth_token=TOKEN, from_number=FROM)


def test_twilio_provider_rejects_bad_sid_format():
    # A token pasted into the SID field is caught here, not at send time.
    with pytest.raises(RuntimeError, match="starts with 'AC'"):
        TwilioProvider(account_sid="not-a-sid", auth_token=TOKEN, from_number=FROM)


def test_twilio_provider_rejects_bad_from_number():
    with pytest.raises(ValueError, match="E.164"):
        TwilioProvider(account_sid=SID, auth_token=TOKEN, from_number="9876543210")
    with pytest.raises(ValueError, match="E.164"):
        TwilioProvider(account_sid=SID, auth_token=TOKEN, from_number="+91 98765 43210")


def test_twilio_provider_accepts_valid_dummy_creds():
    prov = TwilioProvider(account_sid=SID, auth_token=TOKEN, from_number=FROM)
    assert prov.name == "twilio"
    assert prov.account_sid == SID
    assert prov.from_number == FROM


# ---------------------------------------------------------------------------
# Test mode is the default and is honoured
# ---------------------------------------------------------------------------

def test_is_test_mode_true_stays_test_even_with_creds(monkeypatch):
    _twilio_env(monkeypatch, test_mode="true")
    assert is_test_mode() is True


def test_is_test_mode_twilio_requires_from_number(monkeypatch):
    _twilio_env(monkeypatch, test_mode="0")
    assert is_test_mode() is False
    monkeypatch.delenv("TWILIO_FROM_NUMBER")
    assert is_test_mode() is True  # missing from-number -> back to test mode


def test_send_sms_test_mode_twilio_logs_and_never_calls_provider(monkeypatch):
    _twilio_env(monkeypatch, test_mode="true")
    outbox = InMemoryOutbox()
    provider = FakeProvider()
    rec = send_sms(TO, "ALERT_WARNING", "EPIDEM", _body(), params=_params(),
                   is_test=True, outbox=outbox, provider=provider)
    assert rec["status"] == "test-logged"
    assert provider.calls == []  # Twilio adapter never called
    assert "TEST" in rec["body"]


# ---------------------------------------------------------------------------
# Provider selection: mock / msg91 / twilio
# ---------------------------------------------------------------------------

def test_get_provider_selection(monkeypatch):
    assert isinstance(get_provider("mock"), MockProvider)
    monkeypatch.setenv("MSG91_AUTH_KEY", "dummy-key")
    monkeypatch.setenv("SMS_SENDER_ID", "EPIDEM")
    assert isinstance(get_provider("msg91"), Msg91Provider)
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", SID)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("TWILIO_FROM_NUMBER", FROM)
    assert isinstance(get_provider("twilio"), TwilioProvider)
    with pytest.raises(ValueError, match="Unknown SMS_PROVIDER"):
        get_provider("smoke-signal")


def test_get_provider_from_env(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", SID)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.setenv("TWILIO_FROM_NUMBER", FROM)
    monkeypatch.setenv("SMS_PROVIDER", "twilio")
    assert isinstance(get_provider(), TwilioProvider)
    monkeypatch.setenv("SMS_PROVIDER", "mock")
    assert isinstance(get_provider(), MockProvider)


def test_mock_provider_never_touches_network():
    prov = MockProvider()
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "sent"
    assert rec["provider"] == "mock"
    assert rec["provider_msg_id"].startswith("mock-")


# ---------------------------------------------------------------------------
# Live-mode sends via a fake provider (no network)
# ---------------------------------------------------------------------------

def test_send_sms_live_twilio_via_fake_provider_sends(monkeypatch):
    _twilio_env(monkeypatch, test_mode="0")
    outbox = InMemoryOutbox()
    provider = FakeProvider()
    rec = send_sms(TO, "ALERT_WARNING", "EPIDEM", _body(), params=_params(),
                   is_test=False, outbox=outbox, provider=provider,
                   sleep=lambda s: None)
    assert rec["status"] == "sent"
    assert rec["attempts"] == 1
    assert len(provider.calls) == 1


def test_twilio_failure_retries_3_then_email_fallback(monkeypatch):
    _twilio_env(monkeypatch, test_mode="0")
    outbox = InMemoryOutbox()
    provider = FakeProvider(fail=True)
    emailed = []
    rec = send_sms(TO, "ALERT_WARNING", "EPIDEM", _body(), params=_params(),
                   is_test=False, outbox=outbox, provider=provider,
                   email_fallback=lambda **kw: emailed.append(kw),
                   sleep=lambda s: None)
    assert rec["status"] == "failed"
    assert rec["attempts"] == 3
    assert len(provider.calls) == 3
    assert len(emailed) == 1  # fell back to email after 3 attempts


def test_twilio_21608_unverified_recipient_surfaced(monkeypatch):
    _twilio_env(monkeypatch, test_mode="0")
    outbox = InMemoryOutbox()
    provider = FakeProvider(
        fail=True,
        error="21608: The number +919876543210 is unverified. "
              "Trial accounts cannot send messages to unverified numbers.")
    rec = send_sms(TO, "ALERT_WARNING", "EPIDEM", _body(), params=_params(),
                   is_test=False, outbox=outbox, provider=provider,
                   email_fallback=lambda **kw: None,
                   sleep=lambda s: None)
    assert rec["status"] == "failed"
    assert "21608" in rec["note"]
    assert "not verified" in rec["note"]
    assert len(provider.calls) == 3


# ---------------------------------------------------------------------------
# Twilio library path (stubbed Client — no network)
# ---------------------------------------------------------------------------

class _FakeMessages:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def create(self, body, from_, to):
        self.calls.append((body, from_, to))
        if self.fail:
            raise Exception("21608: The number +919876543210 is unverified. "
                            "Trial accounts cannot send messages to unverified numbers.")
        return SimpleNamespace(sid="SM" + "0" * 32)


class _FakeClient:
    last = None

    def __init__(self, sid, token, fail=False):
        self.sid = sid
        self.token = token
        self.messages = _FakeMessages(fail=fail)
        _FakeClient.last = self


def _stub_twilio_client(monkeypatch, client_cls):
    """Point twilio.rest.Client at a fake, installing a stub module
    first when the twilio library is not installed (the slim Render
    requirements deliberately omit it). The provider code imports
    Client lazily, so a stub module exercises the same path."""
    import types
    try:
        import twilio.rest  # noqa: F401
    except ImportError:
        twilio_mod = types.ModuleType("twilio")
        rest_mod = types.ModuleType("twilio.rest")
        twilio_mod.rest = rest_mod
        monkeypatch.setitem(sys.modules, "twilio", twilio_mod)
        monkeypatch.setitem(sys.modules, "twilio.rest", rest_mod)
    monkeypatch.setattr("twilio.rest.Client", client_cls, raising=False)


def test_twilio_lib_path_sends(monkeypatch):
    prov = TwilioProvider(account_sid=SID, auth_token=TOKEN, from_number=FROM)
    _stub_twilio_client(monkeypatch, _FakeClient)
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "sent"
    assert rec["provider_msg_id"] == "SM" + "0" * 32
    assert rec["via"] == "twilio-lib"
    assert _FakeClient.last.messages.calls[0][1] == FROM
    assert _FakeClient.last.messages.calls[0][2] == TO


def test_twilio_lib_path_21608_annotated(monkeypatch):
    prov = TwilioProvider(account_sid=SID, auth_token=TOKEN, from_number=FROM)

    class _FailingClient(_FakeClient):
        def __init__(self, sid, token):
            super().__init__(sid, token, fail=True)

    _stub_twilio_client(monkeypatch, _FailingClient)
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "failed"
    assert "21608" in rec["error"]
    assert "not verified" in rec["error"]


# ---------------------------------------------------------------------------
# Stdlib-urllib HTTP fallback (stubbed urlopen — no network)
# ---------------------------------------------------------------------------

class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_twilio_http_fallback_sends(monkeypatch):
    import urllib.request
    prov = TwilioProvider(account_sid=SID, auth_token=TOKEN, from_number=FROM)
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: _FakeResponse(b'{"sid": "SM123"}'))
    rec = prov._send_via_http(TO, _body())
    assert rec["status"] == "sent"
    assert rec["provider_msg_id"] == "SM123"
    assert rec["via"] == "twilio-http"


def test_twilio_http_fallback_21608_failed_not_raised(monkeypatch):
    import urllib.request
    prov = TwilioProvider(account_sid=SID, auth_token=TOKEN, from_number=FROM)

    def _raise(req, timeout=30):
        raise urllib.error.HTTPError(
            req.full_url, 400, "Bad Request", {},
            io.BytesIO(b'{"code": 21608, "message": "unverified"}'))

    monkeypatch.setattr(urllib.request, "urlopen", _raise)
    rec = prov._send_via_http(TO, _body())
    assert rec["status"] == "failed"
    assert "21608" in rec["error"]


def test_twilio_http_fallback_network_error_returns_failed(monkeypatch):
    import urllib.request
    prov = TwilioProvider(account_sid=SID, auth_token=TOKEN, from_number=FROM)
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: (_ for _ in ()).throw(
            urllib.error.URLError("no route to host")))
    rec = prov._send_via_http(TO, _body())
    assert rec["status"] == "failed"
    assert "Network error" in rec["error"]


# ---------------------------------------------------------------------------
# Pune TEST alert end-to-end in test mode (no network call at all)
# ---------------------------------------------------------------------------

def test_pune_test_alert_via_twilio_adapter_test_mode_no_network(monkeypatch):
    import urllib.request
    _twilio_env(monkeypatch, test_mode="true")
    # If any code path tries the network, the test fails loudly.
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("network called")))
    _stub_twilio_client(
        monkeypatch,
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Twilio Client called")))
    alert = {"id": 1, "district_id": 422, "district_name": "Pune",
             "state_ut": "Maharashtra", "disease": "Dengue",
             "period_start": date(2026, 12, 14),
             "period_end": date(2026, 12, 20), "level": "Urgent",
             "plain_reason": "60 cases today vs 10.0 average.",
             "counts_json": {"cases_today": 60, "baseline_4w_avg": 10.0,
                             "threshold": 50},
             "data_dates": "2026-12-14..2026-12-20", "source": "clinic",
             "is_test": True}
    recipient = {"phone": TO, "email": "officer@example.in",
                 "consent": True, "opted_out": False, "verified": True,
                 "name": "District Officer"}
    outbox = InMemoryOutbox()
    provider = TwilioProvider(account_sid=SID, auth_token=TOKEN, from_number=FROM)
    recs = send_alert_sms(alert, [recipient], "ALERT_URGENT",
                          outbox=outbox, provider=provider)
    assert len(recs) == 1
    assert recs[0]["status"] == "test-logged"
    assert recs[0]["provider_msg_id"] is None
    assert "TEST ALERT URGENT" in recs[0]["body"]
    assert "60 cases" in recs[0]["body"]


# ---------------------------------------------------------------------------
# Legacy sms.py Twilio provider (mock/twilio interface)
# ---------------------------------------------------------------------------

def test_sms_py_twilio_missing_credentials_raises():
    import sms as sms_module
    with pytest.raises(RuntimeError, match="not configured"):
        sms_module.TwilioSmsProvider(account_sid="", auth_token="", from_number="")


def test_sms_py_twilio_rejects_test_credentials():
    import sms as sms_module
    with pytest.raises(RuntimeError, match="Test credentials"):
        sms_module.TwilioSmsProvider(account_sid="ACtest123",
                                     auth_token=TOKEN, from_number=FROM)


def test_sms_py_twilio_lib_21608_annotated(monkeypatch):
    import sms as sms_module
    prov = sms_module.TwilioSmsProvider(account_sid=SID, auth_token=TOKEN,
                                        from_number=FROM)

    class _FailingClient:
        def __init__(self, sid, token):
            self.messages = self

        def create(self, body, from_, to):
            raise Exception("21608: unverified recipient")

    _stub_twilio_client(monkeypatch, _FailingClient)
    rec = prov.send(TO, _body())
    assert rec["status"] == "failed"
    assert "21608" in rec["error"]
    assert "not verified" in rec["error"]


def test_sms_py_twilio_http_network_error_returns_failed(monkeypatch):
    import urllib.request
    import sms as sms_module
    prov = sms_module.TwilioSmsProvider(account_sid=SID, auth_token=TOKEN,
                                        from_number=FROM)
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: (_ for _ in ()).throw(
            urllib.error.URLError("no route to host")))
    rec = prov._send_via_http(TO, _body())
    assert rec["status"] == "failed"
    assert "Network error" in rec["error"]
