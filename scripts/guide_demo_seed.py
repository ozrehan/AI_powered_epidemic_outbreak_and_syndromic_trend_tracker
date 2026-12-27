#!/usr/bin/env python3
"""Guide-demo seed: one TEST clinic report + one TEST Urgent alert.

Run before showing the project to the guide, against the native stack
already started with ./start_native.sh:

    set -a; . ./.env; set +a
    E2E_ADMIN_PASSWORD=<redacted> \
    GUIDE_DEMO_PASSWORD=<your-demo-sign-in-password> \
    python3 scripts/guide_demo_seed.py

What it does (TEST data only, never live data):
  1. Creates the sandbox v2 admin (e2e-admin@example.test) if missing.
  2. Creates a facility "Guide Demo PHC" in Pune, Maharashtra, if missing.
  3. Submits a TEST clinic report: Pune, Dengue, 60 cases, today,
     is_test=true, with a fixed client_uuid (re-running replays it,
     never creates a second report).
  4. Creates (or updates) ONE open TEST alert: Pune Dengue, Urgent,
     "60 cases vs fixed threshold 50". A repeat run joins the open
     alert, never duplicates it.

Nothing here sends a real SMS or email (test mode is the default).
Live rows are untouched: v_disease_reports_live stays at 8,984.
The alert is closed from the Alerts screen during the demo
(Acknowledge -> Close); re-run this script to re-seed it.

Passwords come from env vars only (E2E_ADMIN_PASSWORD).
"""
import os
import sys
import uuid

import httpx

BASE = os.environ.get("GUIDE_DEMO_BASE_URL", "http://127.0.0.1:8000")
DB_URL = os.environ["DATABASE_URL"]
ADMIN_PASSWORD = os.environ.get("E2E_ADMIN_PASSWORD", "e2e-admin-password")
V2_ADMIN_EMAIL = "e2e-admin@example.test"
REPORT_DATE = "2026-12-26"


def main():
    for _k in ("no_proxy", "NO_PROXY", "http_proxy", "https_proxy",
               "HTTP_PROXY", "HTTPS_PROXY"):
        os.environ.pop(_k, None)
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                    "build", "backend"))
    import psycopg2
    from auth_users import PostgresUserStore, User, hash_password
    from auth import UserStore as LegacyUserStore

    # Demo-only UI login (legacy store, sandbox only — never a real
    # account). Password from GUIDE_DEMO_PASSWORD; the script refuses
    # to invent one.
    demo_password = os.environ.get("GUIDE_DEMO_PASSWORD")
    if not demo_password:
        print("ERROR: set GUIDE_DEMO_PASSWORD (the demo sign-in password, "
              "8+ characters) and re-run.")
        sys.exit(2)
    legacy = LegacyUserStore()
    if legacy.get_user("guide-demo") is None:
        legacy.add_user("guide-demo", demo_password, "admin",
                        full_name="Guide Demo Admin")
        print("legacy demo login created: guide-demo")
    else:
        print("legacy demo login already exists: guide-demo")

    v2store = PostgresUserStore(DB_URL)
    if v2store.get_by_email(V2_ADMIN_EMAIL) is None:
        v2store.create(User(email=V2_ADMIN_EMAIL, name="Guide Demo Admin",
                            password_hash=hash_password(ADMIN_PASSWORD),
                            role="admin"))
        print("v2 admin created:", V2_ADMIN_EMAIL)
    else:
        print("v2 admin already exists:", V2_ADMIN_EMAIL)

    conn = psycopg2.connect(DB_URL)
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM districts WHERE state_ut='Maharashtra' "
                    "AND district_original='Pune'")
        pune_id = cur.fetchone()[0]
        cur.execute("SELECT id FROM facilities WHERE name='Guide Demo PHC'")
        row = cur.fetchone()
        if row:
            facility_id = row[0]
        else:
            cur.execute("INSERT INTO facilities (name, facility_type, "
                        "district_id, state_ut) VALUES "
                        "('Guide Demo PHC', 'PHC', %s, 'Maharashtra') "
                        "RETURNING id", (pune_id,))
            facility_id = cur.fetchone()[0]
        conn.commit()
    conn.close()
    print(f"facility_id={facility_id} pune_district_id={pune_id}")

    c = httpx.Client(base_url=BASE, timeout=60.0, trust_env=False)
    client_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, "guide-demo-2026-12-26"))
    body = {"facility_id": facility_id, "reported_by": "Guide demo",
            "report_date": REPORT_DATE, "disease": "Dengue", "cases": 60,
            "deaths": 0, "is_test": True, "client_uuid": client_uuid}
    r = c.post("/clinic/reports", json=body,
               headers={"X-Facility-Id": str(facility_id)})
    assert r.status_code in (200, 201), f"clinic report failed: {r.status_code} {r.text[:200]}"
    report_id = r.json().get("id")
    print(f"clinic report: {r.status_code} id={report_id} (TEST, Pune Dengue 60 cases, {REPORT_DATE})")

    from alerts_engine import PostgresAlertStore, upsert_alert
    conn = psycopg2.connect(DB_URL)
    store = PostgresAlertStore(conn)
    alert, created = upsert_alert(
        store, pune_id, "Pune", "Maharashtra", "Dengue",
        REPORT_DATE, REPORT_DATE, "Urgent",
        "TEST: clinic reported 60 Dengue cases on 2026-12-26, above the "
        "fixed threshold of 50 (no facility history yet). TEST data only.",
        {"clinic_cases": 60, "threshold": 50, "clinic_report_id": report_id},
        REPORT_DATE, "clinic", is_test=True, actor="guide-demo")
    conn.commit()
    conn.close()
    print(f"alert: id={alert['id']} level={alert['level']} status={alert['status']} "
          f"created={created} is_test={alert['is_test']}")

    conn = psycopg2.connect(DB_URL)
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM v_disease_reports_live")
        live = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM disease_reports WHERE is_test")
        test_rows = cur.fetchone()[0]
    conn.close()
    print(f"live view rows: {live} (must stay 8984) | test rows: {test_rows}")
    assert live == 8984, f"live view changed: {live}"
    print(f"OK — demo TEST alert ready. Open {BASE} > Alerts.")


if __name__ == "__main__":
    main()
