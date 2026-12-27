#!/usr/bin/env python3
"""End-to-end test: field report -> alert -> SMS/email (TEST MODE) ->
acknowledgement -> closed. Plus TEST ingest, forecast2, risk-map, beds.

Run against a server already started with DATABASE_URL + JWT_SECRET set:
    DATABASE_URL=postgresql://... JWT_SECRET=... python scripts/e2e_test.py
Passwords come from env vars only (E2E_ADMIN_PASSWORD). Nothing here
sends a real SMS or email: the providers default to test mode.
Prints PASS/FAIL per step and exits non-zero on any failure.
"""
import os
import sys
import uuid
from datetime import date

import httpx

BASE = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:8001")
DB_URL = os.environ["DATABASE_URL"]
ADMIN_PASSWORD = os.environ.get("E2E_ADMIN_PASSWORD", "e2e-admin-test-password-1")
V2_ADMIN_EMAIL = "e2e-admin@example.test"

PASS = []
FAIL = []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"{'PASS' if cond else 'FAIL'}  {name}  {detail}")


def main():
    # Sandbox quirk: a malformed no_proxy entry ("[::1]") makes httpx
    # fail with "Invalid port: ':1]'". Ignore proxy env entirely.
    for _k in ("no_proxy", "NO_PROXY", "http_proxy", "https_proxy",
               "HTTP_PROXY", "HTTPS_PROXY"):
        os.environ.pop(_k, None)
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "build", "backend"))
    import psycopg2

    # --- setup: users + facility (direct, test-only accounts) --------
    from auth import UserStore
    from auth_users import PostgresUserStore, User, hash_password

    legacy = UserStore()
    if "e2e-admin" not in legacy.users:
        legacy.add_user("e2e-admin", ADMIN_PASSWORD, "admin",
                        full_name="E2E Test Admin")
    v2store = PostgresUserStore(DB_URL)
    if v2store.get_by_email(V2_ADMIN_EMAIL) is None:
        v2store.create(User(email=V2_ADMIN_EMAIL, name="E2E Test Admin",
                            password_hash=hash_password(ADMIN_PASSWORD),
                            role="admin"))
    conn = psycopg2.connect(DB_URL)
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM districts WHERE state_ut='Maharashtra' "
                    "AND district_original='Pune'")
        pune_id = cur.fetchone()[0]
        # TEST alert recipient for bed alerts (sandbox DB only): the
        # bed-report endpoint notifies consenting, verified recipients
        # for the state/district. Without one, notifications log 0.
        cur.execute("SELECT id FROM alert_recipients WHERE email=%s",
                    (V2_ADMIN_EMAIL,))
        if cur.fetchone() is None:
            cur.execute("INSERT INTO alert_recipients (name, phone_encrypted, email,"
                        " role, state_ut, district_name, consent, opted_out, verified)"
                        " VALUES ('E2E Test Officer', '+919999999999', %s,"
                        " 'state_officer', 'Maharashtra', 'Pune', TRUE, FALSE, TRUE)",
                        (V2_ADMIN_EMAIL,))
        cur.execute("SELECT id FROM facilities WHERE name='E2E Test PHC'")
        row = cur.fetchone()
        if row:
            facility_id = row[0]
        else:
            cur.execute("INSERT INTO facilities (name, facility_type, "
                        "district_id, state_ut) VALUES "
                        "('E2E Test PHC', 'PHC', %s, 'Maharashtra') "
                        "RETURNING id", (pune_id,))
            facility_id = cur.fetchone()[0]
        conn.commit()
    conn.close()
    print(f"setup: facility_id={facility_id} pune_district_id={pune_id}")

    c = httpx.Client(base_url=BASE, timeout=300.0, trust_env=False)

    # 1. health
    r = c.get("/health")
    check("health 200 ok", r.status_code == 200 and r.json().get("status") == "ok",
          str(r.status_code) + " " + r.text[:120])

    # 2. legacy login (for /ingest) + v2 login (for /alerts/v2)
    r = c.post("/auth/login", json={"username": "e2e-admin",
                                    "password": ADMIN_PASSWORD})
    check("legacy login", r.status_code == 200, str(r.status_code))
    legacy_token = r.json().get("access_token") if r.status_code == 200 else ""
    r = c.post("/auth/v2/login", json={"email": V2_ADMIN_EMAIL,
                                       "password": ADMIN_PASSWORD})
    check("v2 login", r.status_code == 200, str(r.status_code))
    v2_token = r.json().get("access_token") if r.status_code == 200 else ""
    v2h = {"Authorization": f"Bearer {v2_token}"}
    legacyh = {"Authorization": f"Bearer {legacy_token}"}

    # 3. clinic report (TEST) + exactly-once replay. The client_uuid is
    # deterministic so a re-run replays the same report instead of
    # creating a second one. A same facility+disease+date with a NEW
    # uuid is stored and flagged same-key (that is the documented
    # behaviour), so the count check is "one more than before", not 1.
    r0 = c.get("/clinic/reports", params={"facility": facility_id})
    count_before = r0.json().get("count", 0) if r0.status_code == 200 else 0
    client_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "e2e-clinic-2026-12-25"))
    body = {"facility_id": facility_id, "reported_by": "E2E tester",
            "report_date": "2026-12-25", "disease": "Dengue", "cases": 60,
            "deaths": 0, "is_test": True, "client_uuid": client_uuid}
    r = c.post("/clinic/reports", json=body,
               headers={"X-Facility-Id": str(facility_id)})
    first_submit = r.status_code == 201
    report_id = r.json().get("id") if r.status_code in (200, 201) else None
    check("clinic report 201 (or 200 replay on re-run)",
          r.status_code in (200, 201), r.text[:200])
    r2 = c.post("/clinic/reports", json=body,
                headers={"X-Facility-Id": str(facility_id)})
    check("clinic replay 200 same id",
          r2.status_code == 200 and r2.json().get("id") == report_id,
          f"{r2.status_code} {r2.text[:120]}")
    r = c.get("/clinic/reports", params={"facility": facility_id})
    expected = count_before + (1 if first_submit else 0)
    check("clinic list grew by exactly 1 (replay adds none)",
          r.status_code == 200 and r.json().get("count") == expected,
          f"before={count_before} now={r.json().get('count')} expected={expected}")

    # 4. alert from the clinic signal (engine, TEST) + dedup
    from alerts_engine import PostgresAlertStore, upsert_alert
    conn = psycopg2.connect(DB_URL)
    store = PostgresAlertStore(conn)
    alert, created = upsert_alert(
        store, pune_id, "Pune", "Maharashtra", "Dengue",
        date(2026, 12, 22), date(2026, 12, 25), "Urgent",
        "TEST: clinic reported 60 Dengue cases on 2026-12-25, above the "
        "fixed threshold of 50 (no facility history yet). TEST data only.",
        {"clinic_cases": 60, "threshold": 50, "clinic_report_id": report_id},
        "2026-12-25", "clinic", is_test=True)
    check("alert created", created and alert["id"] is not None,
          f"id={alert['id']} level={alert['level']}")
    alert2, created2 = upsert_alert(
        store, pune_id, "Pune", "Maharashtra", "Dengue",
        date(2026, 12, 22), date(2026, 12, 25), "Urgent",
        "TEST: repeat trigger, 60 cases again.",
        {"clinic_cases": 60}, "2026-12-25", "clinic", is_test=True)
    check("duplicate trigger joins open alert",
          (not created2) and alert2["id"] == alert["id"],
          f"created={created2} id={alert2['id']}")
    alert_id = alert["id"]
    conn.close()

    # 5. SMS + email in TEST MODE (log only, nothing sent)
    from sms_provider import (send_sms, is_test_mode as sms_test_mode,
                              render_template)
    from email_provider import send_email, is_test_mode as email_test_mode
    check("sms test mode on", sms_test_mode() is True)
    check("email test mode on", email_test_mode() is True)
    sms_body = render_template("ALERT_URGENT", {
        "disease": "Dengue", "district": "Pune", "week": "2026-12-25",
        "cases": 60, "threshold": 50})
    sms_rec = send_sms("+919999999999", "ALERT_URGENT", "EPIDEM", sms_body,
                       params={"disease": "Dengue", "district": "Pune",
                               "week": "2026-12-25", "cases": 60,
                               "threshold": 50},
                       alert_id=alert_id, is_test=True)
    check("sms test-logged, not sent",
          sms_rec.get("status") == "test-logged"
          and sms_rec.get("provider_msg_id") in (None, ""),
          str(sms_rec)[:200])
    email_rec = send_email("e2e-admin@example.test",
                           "TEST ALERT: Dengue in Pune",
                           "TEST: 60 cases reported 2026-12-25. TEST data only.",
                           alert_id=alert_id, is_test=True)
    check("email test-logged, not sent",
          email_rec.get("status") == "test-logged",
          str(email_rec)[:200])

    # 6. acknowledge + close via the API (v2 token, admin)
    r = c.post(f"/alerts/v2/{alert_id}/acknowledge", json={"note": "E2E ack"},
               headers=v2h)
    check("acknowledge via API",
          r.status_code == 200 and r.json().get("status") == "acknowledged",
          f"{r.status_code} {r.text[:160]}")
    r = c.post(f"/alerts/v2/{alert_id}/close", json={"note": "E2E close"},
               headers=v2h)
    check("close via API",
          r.status_code == 200 and r.json().get("status") == "closed",
          f"{r.status_code} {r.text[:160]}")
    r = c.get("/alerts/v2", params={"district": "Pune"}, headers=v2h)
    check("alert listed via API",
          r.status_code == 200 and any(a["id"] == alert_id for a in r.json()),
          f"{r.status_code} {r.text[:160]}")

    # 7. escalation: second Urgent alert, backdated 3h, then check
    conn = psycopg2.connect(DB_URL)
    store = PostgresAlertStore(conn)
    alert3, _ = upsert_alert(
        store, pune_id, "Pune", "Maharashtra", "Dengue",
        date(2026, 12, 15), date(2026, 12, 18), "Urgent",
        "TEST: escalation probe, unacknowledged Urgent. TEST data only.",
        {"clinic_cases": 55}, "2026-12-18", "clinic", is_test=True)
    with conn.cursor() as cur:
        cur.execute("UPDATE alerts_v2 SET created_at = now() - interval '3 hours' "
                    "WHERE id = %s", (alert3["id"],))
        conn.commit()
    conn.close()
    r = c.post("/alerts/v2/escalation-check", headers=v2h)
    check("escalation fires for 3h-old Urgent",
          r.status_code == 200 and any(
              e.get("alert_id") == alert3["id"] for e in r.json().get("escalated", [])),
          f"{r.status_code} {r.text[:200]}")
    r = c.get(f"/alerts/v2/{alert3['id']}/deliveries", headers=v2h)
    check("escalation logged to outbox (TEST)",
          r.status_code == 200 and len(r.json().get("deliveries", [])) >= 1,
          f"{r.status_code} {r.text[:200]}")

    # 8. TEST ingest over HTTP — must stay out of live views/alerts
    csv_text = ("date,year,week,state_ut,district,Latitude,Longitude,disease,"
                "cases,deaths,preci,LAI,Temp\n"
                "2026-12-14,2026,51,Maharashtra,Mumbai,19.07,72.87,Dengue,180,0,0.01,20.0,300.0\n"
                "2026-12-14,2026,51,Maharashtra,Pune,18.52,73.85,Dengue,5,0,0.01,20.0,300.0\n")
    r = c.post("/ingest?is_test=true", files={"file": ("test_week.csv", csv_text)},
               headers=legacyh)
    # rows_added is 2 on the first run, 0 on a re-run (same rows already
    # present are skipped, never double-counted).
    check("TEST ingest 200",
          r.status_code == 200 and r.json().get("rows_added") in (0, 2),
          f"{r.status_code} {r.text[:200]}")
    conn = psycopg2.connect(DB_URL)
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM disease_reports")
        total = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM v_disease_reports_live")
        live = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM disease_reports WHERE is_test")
        ntest = cur.fetchone()[0]
    conn.close()
    check("test rows excluded from live view",
          total == 8986 and live == 8984 and ntest == 2,
          f"total={total} live={live} test={ntest}")

    # 9. forecast2 + risk map + beds + SSE + legacy reads
    r = c.get("/forecast2", params={"top": 5})
    check("forecast2 200 with as_of",
          r.status_code == 200 and r.json().get("as_of_date") == "2022-06-13",
          f"{r.status_code} {r.text[:200]}")
    if r.status_code == 200:
        top1 = r.json()["forecasts"][0]
        print(f"  top forecast: {top1['district']} {top1['disease']} "
              f"p={top1['probability']}")
    r = c.get("/api/v2/risk-map")
    check("risk-map ok with districts",
          r.status_code == 200 and r.json().get("status") == "ok"
          and len(r.json().get("districts", [])) > 100,
          f"{r.status_code} {str(r.json())[:160]}")
    r = c.get("/api/v2/beds")
    check("beds v2 honest empty",
          r.status_code == 200 and r.json().get("hospitals") == []
          and "state" in r.json() and "as_of" in r.json(),
          f"{r.status_code} {r.text[:160]}")
    r = c.get("/events/recent")
    check("SSE recent has clinic.report",
          r.status_code == 200 and any(
              e.get("type") == "clinic.report" for e in r.json().get("events", [])),
          f"{r.status_code} {r.text[:160]}")
    r = c.get("/nipah/clusters")
    check("nipah clusters 44",
          r.status_code == 200 and len(r.json()) == 44,
          f"{r.status_code} n={len(r.json()) if r.status_code == 200 else '?'}")
    r = c.get("/trend", params={"state": "Maharashtra", "disease": "Dengue"})
    check("trend total 10548",
          r.status_code == 200 and r.json().get("total_cases") == 10548,
          f"{r.status_code} {r.text[:160]}")

    # 10. bed reporting + bed surge alerts (migration 009, TEST data)
    r = c.get("/api/v2/bed-settings", headers=v2h)
    check("bed settings defaults 10/50 not paused",
          r.status_code == 200 and r.json().get("bed_free_pct_threshold") == 10.0
          and r.json().get("bed_drop_pct") == 50.0
          and r.json().get("paused") is False,
          f"{r.status_code} {r.text[:160]}")
    r = c.put("/api/v2/bed-settings", json={"bed_free_pct_threshold": 10},
              headers=v2h)
    check("bed settings admin PUT ok",
          r.status_code == 200 and r.json().get("bed_free_pct_threshold") == 10.0,
          f"{r.status_code} {r.text[:160]}")
    bed1_prev = {"hospital_name": "E2E Test Hospital", "district": "Pune",
                 "state": "Maharashtra", "total_beds": 100, "free_beds": 20,
                 "icu_free_beds": 2, "reported_at": "2026-12-25T09:00:00+00:00",
                 "reported_by": "E2E tester", "is_test": True}
    r = c.post("/api/v2/bed-reports", json=bed1_prev, headers=v2h)
    check("bed report prev 20 free, no alert",
          r.status_code == 201 and r.json().get("alert") is None,
          f"{r.status_code} {r.text[:200]}")
    bed1_now = dict(bed1_prev, free_beds=4, icu_free_beds=0,
                    reported_at="2026-12-26T09:00:00+00:00")
    r = c.post("/api/v2/bed-reports", json=bed1_now, headers=v2h)
    bed_ok = (r.status_code == 201 and r.json().get("alert") is not None
              and r.json()["alert"]["level"] == "Urgent"
              and "4 free beds of 100 total beds (4.0%)" in r.json()["alert"]["plain_reason"]
              and r.json()["notifications"]["sms"] == 1
              and r.json()["notifications"]["email"] == 1)
    check("bed urgent alert 4 of 100, sms+email logged",
          bed_ok, f"{r.status_code} {r.text[:300]}")
    bed_alert_id = r.json()["alert"]["id"] if r.status_code == 201 else None
    bed_reason = r.json()["alert"]["plain_reason"] if r.status_code == 201 else ""
    print(f"  bed alert reason: {bed_reason}")
    r = c.get(f"/alerts/v2/{bed_alert_id}/deliveries", headers=v2h)
    deliveries = r.json().get("deliveries", []) if r.status_code == 200 else []
    sms_bodies = [d.get("body", "") for d in deliveries if d.get("channel") == "sms"]
    email_bodies = [d.get("body", "") for d in deliveries if d.get("channel") == "email"]
    check("bed sms+email test-logged with bed numbers",
          r.status_code == 200
          and any(d.get("status") == "test-logged" for d in deliveries)
          and any("Only 4 free beds of 100" in b for b in sms_bodies)
          and any("E2E Test Hospital, Pune" in b for b in sms_bodies)
          and any("4 free beds of 100 total beds (4.0%)" in b for b in email_bodies),
          f"{r.status_code} deliveries={len(deliveries)}")
    if sms_bodies:
        print(f"  bed SMS body: {sms_bodies[0]}")
    if email_bodies:
        print(f"  bed email subject/body head: {email_bodies[0][:160]}")
    r = c.post("/api/v2/bed-reports",
               json=dict(bed1_now, free_beds=6, reported_at="2026-12-26T15:00:00+00:00"),
               headers=v2h)
    check("bed duplicate same hospital+day flagged",
          r.status_code == 201 and r.json()["report"]["duplicate_flag"] is True,
          f"{r.status_code} {r.text[:200]}")
    bed2_prev = {"hospital_name": "E2E Test Hospital 2", "district": "Pune",
                 "state": "Maharashtra", "total_beds": 100, "free_beds": 40,
                 "icu_free_beds": 5, "reported_at": "2026-12-25T09:00:00+00:00",
                 "reported_by": "E2E tester", "is_test": True}
    c.post("/api/v2/bed-reports", json=bed2_prev, headers=v2h)
    r = c.post("/api/v2/bed-reports",
               json=dict(bed2_prev, free_beds=15,
                         reported_at="2026-12-26T09:00:00+00:00"), headers=v2h)
    bed2_ok = (r.status_code == 201 and r.json().get("alert") is not None
               and r.json()["alert"]["level"] == "Warning"
               and "fell from 40 to 15" in r.json()["alert"]["plain_reason"]
               and r.json()["notifications"]["sms"] == 0
               and r.json()["notifications"]["email"] == 1)
    check("bed drop warning 40->15, email only",
          bed2_ok, f"{r.status_code} {r.text[:300]}")
    bed2_alert_id = r.json()["alert"]["id"] if r.status_code == 201 else None
    check("two hospitals get separate bed alerts",
          bed_alert_id is not None and bed2_alert_id is not None
          and bed_alert_id != bed2_alert_id,
          f"bed1={bed_alert_id} bed2={bed2_alert_id}")
    r = c.post("/api/v2/bed-reports", json=dict(bed1_now, free_beds=150), headers=v2h)
    check("bed free>total rejected 422",
          r.status_code == 422, f"{r.status_code} {r.text[:160]}")
    r = c.get("/api/v2/beds", params={"state": "Maharashtra", "district": "Pune"})
    check("live beds exclude TEST reports",
          r.status_code == 200 and r.json().get("hospitals") == [],
          f"{r.status_code} {r.text[:200]}")
    r = c.get("/api/v2/beds", params={"state": "Maharashtra", "district": "Pune",
                                      "include_test": "true"})
    test_beds = r.json().get("hospitals", []) if r.status_code == 200 else []
    check("test beds visible only with include_test",
          r.status_code == 200 and len(test_beds) == 2
          and all(h.get("is_test") for h in test_beds)
          and any(h["hospital"] == "E2E Test Hospital"
                  and h["free_beds"] == 6 for h in test_beds),
          f"{r.status_code} {r.text[:300]}")
    r = c.post(f"/alerts/v2/{bed_alert_id}/acknowledge", json={"note": "E2E bed ack"},
               headers=v2h)
    ack_ok = r.status_code == 200 and r.json().get("status") == "acknowledged"
    r = c.post(f"/alerts/v2/{bed_alert_id}/close", json={"note": "E2E bed close"},
               headers=v2h)
    check("bed alert acknowledge then close",
          ack_ok and r.status_code == 200 and r.json().get("status") == "closed",
          f"{r.status_code} {r.text[:160]}")

    # 11. forecast-surge check (admin): probability >= 0.10 fires
    r = c.post("/alerts/v2/check-forecast", headers=v2h)
    fc = r.json() if r.status_code == 200 else {}
    check("forecast check fires above 0.10",
          r.status_code == 200 and fc.get("threshold") == 0.10
          and fc.get("checked", 0) >= 1
          and any(a.get("district") == "Morena" for a in fc.get("alerts", [])),
          f"{r.status_code} {r.text[:300]}")
    if r.status_code == 200:
        print(f"  forecast check: as_of={fc.get('as_of_date')} "
              f"checked={fc.get('checked')} top={fc.get('alerts', [])[:1]}")

    print(f"\n{PASS.__len__()} passed, {FAIL.__len__()} failed: {FAIL}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
