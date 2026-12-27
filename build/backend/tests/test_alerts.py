"""Stage 4 — alert system tests (pytest).

Run from build/backend:
    python -m pytest tests/test_alerts.py -v

No Postgres is available in the sandbox, so the engine logic,
providers and API are tested against the in-memory stores and
fakes. The Postgres store (PostgresAlertStore) and migration 006
were NOT run live — see docs/ALERTS.md. Nothing in this file
sends a real SMS or email: live-mode paths use fake providers,
and test mode is the default everywhere.
"""

import os
import sys
from datetime import date, datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alerts_engine import (  # noqa: E402
    InMemoryAlertStore, apply_age_rule, apply_role_scope,
    escalate_alert, evaluate_clinic_trigger, evaluate_forecast_trigger,
    evaluate_idsp_trigger, find_unacknowledged_urgent, transition_alert,
    upsert_alert,
)
from sms_provider import (  # noqa: E402
    InMemoryOutbox, SendingConfig, check_recipient, render_template,
    send_alert_sms, send_sms, validate_template_body,
)
from email_provider import format_alert_email, send_email  # noqa: E402

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

UTC = timezone.utc


def _alert(**over):
    a = {"district_id": 1, "district_name": "Pune", "state_ut": "Maharashtra",
         "disease": "Dengue", "period_start": date(2026, 12, 14),
         "period_end": date(2026, 12, 20), "level": "Warning",
         "plain_reason": "12 cases today vs 4.0 average.",
         "counts_json": {"cases_today": 12, "baseline_4w_avg": 4.0},
         "data_dates": "2026-12-14..2026-12-20", "source": "clinic",
         "is_test": True}
    a.update(over)
    return a


def _recipient(**over):
    r = {"phone": "+919876543210", "email": "officer@example.in",
         "consent": True, "opted_out": False, "verified": True,
         "name": "District Officer"}
    r.update(over)
    return r


class FakeProvider:
    """Counts calls; succeeds or fails on demand. Never touches a network."""
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def send(self, to, template_id, sender_id, body):
        self.calls.append((to, template_id, sender_id, body))
        if self.fail:
            return {"status": "failed", "provider": "fake", "error": "simulated provider failure"}
        return {"status": "sent", "provider": "fake", "provider_msg_id": "fake-123"}


@pytest.fixture
def live_env(monkeypatch):
    """Live-mode env for provider tests: SMS_TEST_MODE=0 + dummy creds."""
    monkeypatch.setenv("SMS_TEST_MODE", "0")
    # Pin the provider too: with SMS_PROVIDER=mock (the Render
    # setting) is_test_mode() is always True, so caps/paused/retry
    # paths below would never run and these tests fail.
    monkeypatch.setenv("SMS_PROVIDER", "msg91")
    monkeypatch.setenv("MSG91_AUTH_KEY", "dummy-key-for-tests")
    monkeypatch.setenv("SMS_SENDER_ID", "EPIDEM")
    monkeypatch.setenv("EMAIL_TEST_MODE", "0")
    monkeypatch.setenv("SMTP_HOST", "smtp.invalid")
    monkeypatch.setenv("SMTP_USER", "user")
    monkeypatch.setenv("SMTP_PASSWORD", "pass")


# ---------------------------------------------------------------------------
# Triggers
# ---------------------------------------------------------------------------

def test_clinic_trigger_warning_above_baseline():
    r = evaluate_clinic_trigger(12, [4, 3, 5, 4] * 7)
    assert r["level"] == "Warning"
    assert r["baseline_trusted"] is True
    assert "12 cases" in r["reason"]


def test_clinic_trigger_urgent():
    r = evaluate_clinic_trigger(60, [4, 3, 5, 4] * 7)
    assert r["level"] == "Urgent"


def test_clinic_trigger_no_alert_below_threshold():
    assert evaluate_clinic_trigger(3, [4, 3, 5, 4] * 7)["level"] is None


def test_clinic_trigger_fixed_thresholds_without_history():
    # Only 3 days of history: baseline not trusted, fixed counts apply.
    r = evaluate_clinic_trigger(10, [2, 3, 1])
    assert r["level"] == "Warning"
    assert r["baseline_trusted"] is False


def test_forecast_trigger_threshold_is_risk_map_higher_cut():
    # Default 0.10 = the risk-map "higher" cut (migration 009): the
    # old 0.5 placeholder could never fire — the model never outputs
    # above ~0.20. Urgent at 0.20. 0.10 is a default, NOT a
    # backtest-optimised threshold.
    assert evaluate_forecast_trigger(0.12)["level"] == "Warning"
    assert evaluate_forecast_trigger(0.25)["level"] == "Urgent"
    assert evaluate_forecast_trigger(0.05)["level"] is None
    assert evaluate_forecast_trigger(0.12, threshold=0.7)["level"] is None


def test_idsp_old_report_never_urgent():
    old = date(2026, 11, 1)
    r = evaluate_idsp_trigger(5, old, today=date(2026, 12, 25))
    assert r["level"] == "Watch"  # 54 days old: Watch at most
    assert "older than 14 days" in r["reason"]
    level, _ = apply_age_rule("Urgent", old, today=date(2026, 12, 25))
    assert level == "Watch"


def test_idsp_recent_report_keeps_level():
    r = evaluate_idsp_trigger(5, date(2026, 12, 20), today=date(2026, 12, 25))
    assert r["level"] == "Warning"


# ---------------------------------------------------------------------------
# Deduplication + lifecycle
# ---------------------------------------------------------------------------

def test_duplicate_trigger_creates_one_open_alert():
    store = InMemoryAlertStore()
    a1, created1 = upsert_alert(store, **_alert())
    a2, created2 = upsert_alert(store, **_alert(counts_json={"cases_today": 15}))
    assert created1 is True and created2 is False
    assert a1["id"] == a2["id"]
    assert len(store.list_open()) == 1
    assert store.list_open()[0]["counts_json"]["cases_today"] == 15


def test_repeat_trigger_only_raises_level():
    store = InMemoryAlertStore()
    a1, _ = upsert_alert(store, **_alert(level="Warning"))
    a2, _ = upsert_alert(store, **_alert(level="Watch"))
    assert a2["level"] == "Warning"  # never lowered by a repeat trigger
    a3, _ = upsert_alert(store, **_alert(level="Urgent"))
    assert a3["level"] == "Urgent"


def test_lifecycle_and_audit_log():
    store = InMemoryAlertStore()
    alert, _ = upsert_alert(store, **_alert())
    updated = transition_alert(store, alert["id"], "acknowledge", "officer1")
    assert updated["status"] == "acknowledged"
    assert updated["acknowledged_by"] == "officer1"
    transition_alert(store, alert["id"], "investigate", "officer1")
    closed = transition_alert(store, alert["id"], "close", "officer1", note="contained")
    assert closed["status"] == "closed" and closed["closed_at"] is not None
    actions = [row["action"] for row in store.audit_log]
    assert actions == ["created", "acknowledge", "investigate", "close"]


def test_illegal_transition_rejected():
    store = InMemoryAlertStore()
    alert, _ = upsert_alert(store, **_alert())
    transition_alert(store, alert["id"], "close", "officer1")
    with pytest.raises(ValueError, match="Cannot acknowledge"):
        transition_alert(store, alert["id"], "acknowledge", "officer1")


def test_false_alarm_closes_and_allows_new_alert():
    store = InMemoryAlertStore()
    a1, _ = upsert_alert(store, **_alert())
    transition_alert(store, a1["id"], "false_alarm", "officer1")
    a2, created = upsert_alert(store, **_alert())
    assert created is True and a2["id"] != a1["id"]


# ---------------------------------------------------------------------------
# Escalation
# ---------------------------------------------------------------------------

def test_escalation_urgent_unacknowledged_past_2h():
    store = InMemoryAlertStore()
    alert, _ = upsert_alert(store, **_alert(level="Urgent"))
    store.alerts[alert["id"]]["created_at"] = datetime.now(UTC) - timedelta(hours=3)
    due = find_unacknowledged_urgent(store, escalation_hours=2)
    assert [a["id"] for a in due] == [alert["id"]]
    rec = escalate_alert(store, alert, escalated_to="state_officer:Maharashtra")
    assert rec["escalated_to"] == "state_officer:Maharashtra"
    assert store.audit_log[-1]["action"] == "escalated"


def test_no_escalation_when_acknowledged_or_recent():
    store = InMemoryAlertStore()
    recent, _ = upsert_alert(store, **_alert(level="Urgent"))
    assert find_unacknowledged_urgent(store, escalation_hours=2) == []
    transition_alert(store, recent["id"], "acknowledge", "officer1")
    store.alerts[recent["id"]]["created_at"] = datetime.now(UTC) - timedelta(hours=5)
    assert find_unacknowledged_urgent(store, escalation_hours=2) == []


# ---------------------------------------------------------------------------
# Role scope
# ---------------------------------------------------------------------------

def test_role_scope_district_officer():
    alerts = [_alert(district_name="Pune"), _alert(district_name="Nagpur")]
    scoped = apply_role_scope(alerts, "district_officer", district="Pune")
    assert [a["district_name"] for a in scoped] == ["Pune"]
    assert len(apply_role_scope(alerts, "admin")) == 2
    scoped_state = apply_role_scope(alerts, "state_officer", state="Maharashtra")
    assert len(scoped_state) == 2
    assert apply_role_scope(alerts, "state_officer", state="Karnataka") == []


# ---------------------------------------------------------------------------
# SMS provider: test mode, templates, opt-out, caps, failure fallback
# ---------------------------------------------------------------------------

def test_test_mode_sends_nothing_and_logs():
    outbox = InMemoryOutbox()
    provider = FakeProvider()
    rec = send_sms("+919876543210", "ALERT_WARNING", "EPIDEM",
                   render_template("ALERT_WARNING", {
                       "disease": "Dengue", "district": "Pune",
                       "week": "2026-12-14", "cases": "12", "threshold": "10"}),
                   params={"disease": "Dengue", "district": "Pune",
                           "week": "2026-12-14", "cases": "12", "threshold": "10"},
                   is_test=True, outbox=outbox, provider=provider)
    assert rec["status"] == "test-logged"
    assert provider.calls == []  # provider never called
    assert "TEST" in rec["body"]


def test_template_mismatch_refused():
    outbox = InMemoryOutbox()
    provider = FakeProvider()
    rec = send_sms("+919876543210", "ALERT_WARNING", "EPIDEM",
                   "Free-text message that does not match the template.",
                   is_test=True, outbox=outbox, provider=provider)
    assert rec["status"] == "failed"
    assert "does not match" in rec.get("error", "")
    assert provider.calls == []


def test_opt_out_no_send_logged():
    outbox = InMemoryOutbox()
    recs = send_alert_sms(_alert(), [_recipient(opted_out=True)],
                          "ALERT_WARNING", outbox=outbox)
    assert len(recs) == 1
    assert recs[0]["status"] == "failed"
    assert "opted out" in recs[0]["note"]
    assert check_recipient(_recipient(opted_out=True))[0] is False
    assert check_recipient(_recipient(consent=False))[0] is False
    assert check_recipient(_recipient(verified=False))[0] is False


def test_daily_cap_blocks_further_sends(live_env):
    outbox = InMemoryOutbox()
    config = SendingConfig(daily_cap=0.30)  # Rs 0.20/msg: 1 fits, 2nd exceeds
    provider = FakeProvider()
    alert = _alert(is_test=False)
    r1 = send_alert_sms(alert, [_recipient()], "ALERT_WARNING",
                        outbox=outbox, config=config, provider=provider,
                        sleep=lambda s: None)
    r2 = send_alert_sms(alert, [_recipient()], "ALERT_WARNING",
                        outbox=outbox, config=config, provider=provider,
                        sleep=lambda s: None)
    assert r1[0]["status"] == "sent"
    assert r2[0]["status"] == "queued"
    assert "cap" in r2[0]["note"]
    assert len(provider.calls) == 1


def test_per_recipient_limit_blocks_further_sends(live_env):
    outbox = InMemoryOutbox()
    config = SendingConfig(per_recipient_rate_limit=2)
    provider = FakeProvider()
    alert = _alert(is_test=False)
    statuses = []
    for _ in range(3):
        recs = send_alert_sms(alert, [_recipient()], "ALERT_WARNING",
                              outbox=outbox, config=config, provider=provider,
                              sleep=lambda s: None)
        statuses.append(recs[0]["status"])
    assert statuses == ["sent", "sent", "queued"]
    assert len(provider.calls) == 2


def test_failed_delivery_retries_then_email_fallback(live_env):
    outbox = InMemoryOutbox()
    provider = FakeProvider(fail=True)
    emailed = []
    alert = _alert(is_test=False)
    recs = send_alert_sms(alert, [_recipient()], "ALERT_WARNING",
                          outbox=outbox, provider=provider,
                          email_fallback=lambda **kw: emailed.append(kw),
                          sleep=lambda s: None)
    assert recs[0]["status"] == "failed"
    assert recs[0]["attempts"] == 3
    assert len(provider.calls) == 3  # max 3 attempts
    assert len(emailed) == 1  # fell back to email


def test_paused_sending_queues_only(live_env):
    outbox = InMemoryOutbox()
    config = SendingConfig(paused=True)
    provider = FakeProvider()
    recs = send_alert_sms(_alert(is_test=False), [_recipient()],
                          "ALERT_WARNING", outbox=outbox, config=config,
                          provider=provider)
    assert recs[0]["status"] == "queued"
    assert "paused" in recs[0]["note"]
    assert provider.calls == []


def test_email_test_mode_logs_only():
    from email_provider import InMemoryEmailOutbox
    box = InMemoryEmailOutbox()
    subject, body = format_alert_email(_alert(), is_test=True)
    assert subject.startswith("TEST ALERT")
    rec = send_email("officer@example.in", subject, body,
                     alert_id=1, is_test=True, outbox=box)
    assert rec["status"] == "test-logged"


# ---------------------------------------------------------------------------
# API router
# ---------------------------------------------------------------------------

def _make_client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from alerts_api import create_alerts_router
    store = InMemoryAlertStore()
    store.rules = [{"id": 1, "trigger_type": "clinic_baseline",
                    "threshold": 10, "min_count": 10, "level": "Warning",
                    "enabled": True}]
    outbox = InMemoryOutbox()
    upsert_alert(store, **_alert())
    upsert_alert(store, **_alert(district_id=2, district_name="Nagpur"))
    app = FastAPI()
    app.include_router(create_alerts_router(store, outbox))
    return TestClient(app), store, outbox


def test_api_list_and_role_scope():
    client, store, _ = _make_client()
    r = client.get("/alerts/v2?role=admin")
    assert r.status_code == 200 and len(r.json()) == 2
    r = client.get("/alerts/v2?role=district_officer&district=Pune")
    assert [a["district_name"] for a in r.json()] == ["Pune"]
    r = client.get("/alerts/v2?role=district_officer&district=Pune&disease=Dengue&level=Warning")
    assert len(r.json()) == 1


def test_api_lifecycle_endpoints():
    client, store, _ = _make_client()
    alert_id = [a for a in store.list_all()
                if a["district_name"] == "Pune"][0]["id"]
    r = client.post(f"/alerts/v2/{alert_id}/acknowledge",
                    params={"role": "district_officer", "district": "Pune"},
                    json={"note": "seen"})
    assert r.status_code == 200 and r.json()["status"] == "acknowledged"
    # Acknowledge again is illegal now.
    r = client.post(f"/alerts/v2/{alert_id}/acknowledge",
                    params={"role": "district_officer", "district": "Pune"},
                    json={})
    assert r.status_code == 409
    r = client.post(f"/alerts/v2/{alert_id}/close",
                    params={"role": "district_officer", "district": "Pune"},
                    json={"note": "contained"})
    assert r.status_code == 200 and r.json()["status"] == "closed"


def test_api_district_officer_cannot_touch_other_district():
    client, store, _ = _make_client()
    nagpur = [a for a in store.list_all() if a["district_name"] == "Nagpur"][0]
    r = client.post(f"/alerts/v2/{nagpur['id']}/acknowledge",
                    params={"role": "district_officer", "district": "Pune"},
                    json={})
    assert r.status_code == 403


def test_api_deliveries_and_rules_admin_only():
    client, store, outbox = _make_client()
    alert_id = store.list_all()[0]["id"]
    outbox.add({"alert_id": alert_id, "channel": "sms", "recipient": "******3210",
                "template_id": "ALERT_WARNING", "sender_id": "EPIDEM",
                "body": "TEST ALERT", "status": "test-logged", "attempts": 0,
                "provider_msg_id": None, "next_retry_at": None,
                "cost_estimate": 0.2, "is_test": True})
    r = client.get(f"/alerts/v2/{alert_id}/deliveries?role=admin")
    assert r.status_code == 200 and len(r.json()["deliveries"]) == 1
    assert r.json()["is_test"] is True
    r = client.get("/alerts/v2/rules?role=viewer")
    assert r.status_code == 200 and len(r.json()["rules"]) == 1
    r = client.put("/alerts/v2/rules/1?role=viewer", json={"threshold": 12})
    assert r.status_code == 403
    r = client.put("/alerts/v2/rules/1?role=admin", json={"threshold": 12})
    assert r.status_code == 200 and r.json()["rule"]["threshold"] == 12


def test_api_escalation_check_logs_only():
    client, store, outbox = _make_client()
    alert = [a for a in store.list_all() if a["district_name"] == "Pune"][0]
    store.update(alert["id"], {"level": "Urgent"})
    store.alerts[alert["id"]]["created_at"] = datetime.now(UTC) - timedelta(hours=3)
    r = client.post("/alerts/v2/escalation-check?role=admin")
    assert r.status_code == 200
    assert r.json()["escalated"][0]["alert_id"] == alert["id"]
    assert r.json()["test_mode"] is True
    assert outbox.list(alert_id=alert["id"])[0]["status"] == "test-logged"
