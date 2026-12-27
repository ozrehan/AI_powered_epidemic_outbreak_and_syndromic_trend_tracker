"""Bed reporting + bed surge alerts (migration 009) — pytest.

Run from build/backend:
    python -m pytest tests/test_bed_alerts.py -v

Pure logic + the bed-reports API against the in-memory stores.
No Postgres, no network. Nothing here sends a real SMS or email:
test mode is the default everywhere, and bed alerts raised from
TEST reports are always labelled TEST.
"""

import os
import sys
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alerts_engine import InMemoryAlertStore, evaluate_bed_trigger, upsert_alert  # noqa: E402
from bed_reports import (  # noqa: E402
    InMemoryBedStore,
    create_bed_reports_router,
    validate_bed_report_input,
)
from email_provider import format_alert_email  # noqa: E402
from sms_provider import (  # noqa: E402
    InMemoryOutbox,
    bed_template_id_for,
    render_template,
    send_alert_sms,
    validate_template_body,
)

UTC = timezone.utc
NOW = datetime(2026, 12, 26, 10, 0, tzinfo=UTC)


def _report(**over):
    body = {"hospital_name": "Test General Hospital", "district": "Pune",
            "state": "Maharashtra", "total_beds": 100, "free_beds": 4,
            "icu_free_beds": 1, "reported_at": "2026-12-26T09:00:00+00:00",
            "reported_by": "Duty officer", "is_test": True}
    body.update(over)
    return body


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def test_free_more_than_total_rejected():
    _, errors = validate_bed_report_input(_report(free_beds=120), now=NOW)
    assert any("cannot be more than total_beds" in e for e in errors)


def test_negative_free_rejected():
    _, errors = validate_bed_report_input(_report(free_beds=-1), now=NOW)
    assert any("cannot be negative" in e for e in errors)


def test_zero_total_rejected():
    _, errors = validate_bed_report_input(_report(total_beds=0, free_beds=0), now=NOW)
    assert any("more than 0" in e for e in errors)


def test_future_timestamp_rejected():
    _, errors = validate_bed_report_input(
        _report(reported_at="2026-12-27T10:00:00+00:00"), now=NOW)
    assert any("in the future" in e for e in errors)


def test_icu_free_more_than_total_rejected():
    _, errors = validate_bed_report_input(_report(icu_free_beds=101), now=NOW)
    assert any("icu_free_beds" in e for e in errors)


def test_valid_report_passes_and_defaults_reported_at():
    body = _report(reported_at=None)
    cleaned, errors = validate_bed_report_input(body, now=NOW)
    assert errors == []
    assert cleaned["reported_at"] == NOW
    assert cleaned["total_beds"] == 100 and cleaned["free_beds"] == 4


# ---------------------------------------------------------------------------
# Bed trigger
# ---------------------------------------------------------------------------

def test_low_beds_urgent_with_exact_numbers_in_reason():
    r = evaluate_bed_trigger(100, 4, hospital_name="Test General Hospital",
                             district_name="Pune", state_ut="Maharashtra",
                             reported_at="2026-12-26T09:00")
    assert r["level"] == "Urgent"
    assert "4 free beds of 100 total beds (4.0%)" in r["reason"]
    assert "Test General Hospital, Pune, Maharashtra" in r["reason"]
    assert "below the 10% low-beds threshold" in r["reason"]
    assert r["counts"]["free_pct"] == 4.0


def test_ten_percent_exactly_does_not_fire_low_rule():
    # Rule is strict: free beds BELOW 10% of total. 10 of 100 = 10%.
    r = evaluate_bed_trigger(100, 10, hospital_name="H", district_name="Pune")
    assert r["level"] is None


def test_small_hospital_below_five_free_but_above_10pct_does_not_fire():
    # Deliberate limit of the ONE chosen rule: 3 free of 20 (15%)
    # does not fire. Documented in docs/ALERTS.md.
    r = evaluate_bed_trigger(20, 3, hospital_name="H", district_name="Pune")
    assert r["level"] is None


def test_drop_over_half_warning_with_numbers():
    r = evaluate_bed_trigger(100, 15, prev_free_beds=40,
                             prev_reported_at="2026-12-25T09:00",
                             hospital_name="Test General Hospital",
                             district_name="Pune", state_ut="Maharashtra",
                             reported_at="2026-12-26T09:00")
    assert r["level"] == "Warning"
    assert "fell from 40 to 15" in r["reason"]
    assert "62.5%" in r["reason"]
    assert "50% drop threshold" in r["reason"]


def test_drop_exactly_half_does_not_fire():
    r = evaluate_bed_trigger(100, 20, prev_free_beds=40,
                             hospital_name="H", district_name="Pune")
    assert r["level"] is None


def test_low_and_drop_together_is_urgent():
    r = evaluate_bed_trigger(100, 4, prev_free_beds=40,
                             hospital_name="H", district_name="Pune")
    assert r["level"] == "Urgent"
    assert "fell 90.0%" in r["reason"]


def test_no_previous_report_only_low_rule_can_fire():
    assert evaluate_bed_trigger(100, 40, hospital_name="H",
                                district_name="Pune")["level"] is None
    assert evaluate_bed_trigger(100, 4, hospital_name="H",
                                district_name="Pune")["level"] == "Urgent"


# ---------------------------------------------------------------------------
# Per-hospital dedup: one open bed alert per hospital + district + day
# ---------------------------------------------------------------------------

def test_two_hospitals_same_district_day_get_separate_alerts():
    store = InMemoryAlertStore()
    a1, c1 = upsert_alert(store, 422, "Pune", "Maharashtra", "Beds",
                         "2026-12-26", "2026-12-26", "Urgent", "r1",
                         {"free_beds": 4}, "2026-12-26", "bed_report",
                         is_test=True, hospital_name="Hospital A")
    a2, c2 = upsert_alert(store, 422, "Pune", "Maharashtra", "Beds",
                         "2026-12-26", "2026-12-26", "Urgent", "r2",
                         {"free_beds": 2}, "2026-12-26", "bed_report",
                         is_test=True, hospital_name="Hospital B")
    assert c1 and c2 and a1["id"] != a2["id"]


def test_repeat_report_same_hospital_joins_open_alert():
    store = InMemoryAlertStore()
    a1, c1 = upsert_alert(store, 422, "Pune", "Maharashtra", "Beds",
                         "2026-12-26", "2026-12-26", "Warning", "r1",
                         {"free_beds": 15}, "2026-12-26", "bed_report",
                         is_test=True, hospital_name="Hospital A")
    a2, c2 = upsert_alert(store, 422, "Pune", "Maharashtra", "Beds",
                         "2026-12-26", "2026-12-26", "Urgent", "r2",
                         {"free_beds": 4}, "2026-12-26", "bed_report",
                         is_test=True, hospital_name="Hospital A")
    assert c1 and not c2 and a2["id"] == a1["id"] and a2["level"] == "Urgent"


# ---------------------------------------------------------------------------
# SMS / email carry the bed numbers (test mode: logged only)
# ---------------------------------------------------------------------------

def test_bed_sms_template_renders_exact_numbers():
    params = {"hospital": "Test General Hospital", "district": "Pune",
              "free_beds": 4, "total_beds": 100, "free_pct": 4.0,
              "threshold_pct": 10.0, "reported_at": "2026-12-26T09:00"}
    body = render_template("ALERT_BED_URGENT", params)
    assert body == ("TEST ALERT URGENT: Only 4 free beds of 100 at "
                    "Test General Hospital, Pune, reported 2026-12-26T09:00. "
                    "Free beds 4.0% — below the 10.0% low-beds threshold. "
                    "This is TEST data, not a real shortage. "
                    "Check the tracker dashboard immediately.")
    assert validate_template_body("ALERT_BED_URGENT", body, params) is True


def test_bed_sms_test_logged_never_sent():
    alert = {"id": 1, "disease": "Beds", "district_name": "Pune",
             "state_ut": "Maharashtra", "level": "Urgent",
             "period_start": "2026-12-26",
             "plain_reason": "Only 4 free beds of 100 total beds (4.0%) at Test General Hospital, Pune.",
             "counts_json": {"hospital_name": "Test General Hospital",
                             "free_beds": 4, "total_beds": 100, "free_pct": 4.0,
                             "threshold_pct": 10.0, "reported_at": "2026-12-26T09:00"},
             "is_test": True}
    outbox = InMemoryOutbox()
    recs = send_alert_sms(
        alert, [{"phone": "+919999999999", "email": "officer@example.in",
                 "consent": True, "opted_out": False, "verified": True}],
        bed_template_id_for("Urgent"), outbox=outbox)
    assert len(recs) == 1
    assert recs[0]["status"] == "test-logged"
    assert recs[0]["provider_msg_id"] is None
    assert "Only 4 free beds of 100" in recs[0]["body"]
    assert "Test General Hospital, Pune" in recs[0]["body"]


def test_bed_email_subject_and_body_carry_numbers():
    alert = {"id": 1, "disease": "Beds", "district_name": "Pune",
             "state_ut": "Maharashtra", "level": "Urgent",
             "period_start": "2026-12-26",
             "plain_reason": "Only 4 free beds of 100 total beds (4.0%) at Test General Hospital, Pune.",
             "counts_json": {"hospital_name": "Test General Hospital",
                             "free_beds": 4, "total_beds": 100, "free_pct": 4.0},
             "source": "bed_report", "is_test": True}
    subject, body = format_alert_email(alert, is_test=True)
    assert subject.startswith("TEST ALERT — Urgent: Beds at Test General Hospital, Pune")
    assert "4 free of 100" in subject
    assert "Only 4 free beds of 100 total beds (4.0%)" in body


# ---------------------------------------------------------------------------
# API (in-memory stores, fake admin caller)
# ---------------------------------------------------------------------------

def _admin_caller():
    return {"role": "admin", "district": None, "state": None,
            "username": "admin@test.local"}


def _client(store=None, alert_store=None, outbox=None):
    from fastapi import FastAPI
    store = store or InMemoryBedStore({("maharashtra", "pune"): 422})
    alert_store = alert_store or InMemoryAlertStore()
    outbox = outbox or InMemoryOutbox()
    app = FastAPI()
    app.include_router(create_bed_reports_router(
        store, alert_store=alert_store, outbox=outbox,
        caller_dep=_admin_caller))
    return TestClient(app), store, alert_store, outbox


def test_api_bed_report_creates_urgent_test_alert():
    client, store, alerts, outbox = _client()
    store.recipients.append(
        {"name": "Test Officer", "phone": "+919999999999",
         "email": "officer@example.in", "consent": True,
         "opted_out": False, "verified": True,
         "state_ut": "Maharashtra", "district_name": "Pune"})
    r = client.post("/api/v2/bed-reports", json=_report())
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["report"]["free_beds"] == 4
    assert data["report"]["is_test"] is True
    assert data["alert"]["level"] == "Urgent"
    assert data["alert"]["disease"] == "Beds"
    assert data["alert"]["hospital_name"] == "Test General Hospital"
    assert "4 free beds of 100 total beds (4.0%)" in data["alert"]["plain_reason"]
    assert data["alert"]["plain_reason"].startswith("TEST:")
    # Urgent bed alert: SMS + email test-logged to the shared outbox.
    assert data["notifications"]["sms"] == 1
    assert data["notifications"]["email"] == 1
    assert outbox.list(alert_id=data["alert"]["id"], status="test-logged") != []
    assert all(rec["status"] == "test-logged" for rec in outbox.list())


def test_api_duplicate_same_day_flagged_not_overwritten():
    client, store, alerts, outbox = _client()
    r1 = client.post("/api/v2/bed-reports", json=_report())
    assert r1.status_code == 201
    r2 = client.post("/api/v2/bed-reports",
                     json=_report(free_beds=6, reported_at="2026-12-26T15:00:00+00:00"))
    assert r2.status_code == 201, r2.text
    assert r2.json()["report"]["duplicate_flag"] is True
    assert r2.json()["report"]["id"] != r1.json()["report"]["id"]
    # Both rows still exist.
    assert len(store.list_reports(include_test=True)) == 2


def test_api_live_list_excludes_test_reports():
    client, store, alerts, outbox = _client()
    client.post("/api/v2/bed-reports", json=_report())
    live = client.get("/api/v2/bed-reports?state=Maharashtra&district=Pune")
    assert live.status_code == 200
    assert live.json()["count"] == 0
    with_test = client.get(
        "/api/v2/bed-reports?state=Maharashtra&district=Pune&include_test=true")
    assert with_test.json()["count"] == 1
    assert with_test.json()["reports"][0]["is_test"] is True


def test_api_unknown_district_never_guessed():
    client, store, alerts, outbox = _client()
    r = client.post("/api/v2/bed-reports", json=_report(district="Nowhere"))
    assert r.status_code == 400
    assert "never guessed" in r.text


def test_api_free_over_total_is_422():
    client, store, alerts, outbox = _client()
    r = client.post("/api/v2/bed-reports", json=_report(free_beds=150))
    assert r.status_code == 422


def test_api_bed_settings_admin_only():
    client, store, alerts, outbox = _client()
    got = client.get("/api/v2/bed-settings")
    assert got.status_code == 200
    assert got.json()["bed_free_pct_threshold"] == 10.0
    assert got.json()["bed_drop_pct"] == 50.0
    assert got.json()["paused"] is False
    put = client.put("/api/v2/bed-settings",
                     json={"bed_free_pct_threshold": 15})
    assert put.status_code == 200
    assert put.json()["bed_free_pct_threshold"] == 15.0
    bad = client.put("/api/v2/bed-settings",
                     json={"bed_free_pct_threshold": 150})
    assert bad.status_code == 400


def test_api_warning_drop_alert_email_only():
    client, store, alerts, outbox = _client()
    store.recipients.append(
        {"name": "Test Officer", "phone": "+919999999999",
         "email": "officer@example.in", "consent": True,
         "opted_out": False, "verified": True,
         "state_ut": "Maharashtra", "district_name": "Pune"})
    r1 = client.post("/api/v2/bed-reports",
                     json=_report(free_beds=40, reported_at="2026-12-25T09:00:00+00:00"))
    assert r1.status_code == 201
    assert r1.json()["alert"] is None  # 40% free, no drop yet: no alert
    r2 = client.post("/api/v2/bed-reports",
                     json=_report(free_beds=15, reported_at="2026-12-26T09:00:00+00:00"))
    assert r2.status_code == 201, r2.text
    assert r2.json()["alert"]["level"] == "Warning"
    assert "fell from 40 to 15" in r2.json()["alert"]["plain_reason"]
    # Warning: email only, no SMS.
    assert r2.json()["notifications"]["sms"] == 0
    assert r2.json()["notifications"]["email"] == 1
