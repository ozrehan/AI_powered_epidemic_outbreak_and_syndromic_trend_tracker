"""Title-task continuation of scripts/e2e_test.py steps 8-11 plus the
new title endpoints, against a server already started on a fresh DB.

Why a separate script: the shared e2e stops at step 8 on this sandbox
because the shared test-only legacy user `e2e-admin` in
build/backend/users.json was created by an earlier agent's run with a
different E2E_ADMIN_PASSWORD, so the script's default password 401s
at /auth/login and the /ingest call then crashes on an empty Bearer
token. That is pre-existing shared state, not a title change. This
script creates an ADDITIVE test-only legacy user `title-e2e` (it never
touches `e2e-admin`) and runs the remaining checks verbatim plus the
new title endpoints. Passwords come from the e2e module's env-driven
default; nothing is printed.
"""

import os
import sys

for _k in ("no_proxy", "NO_PROXY", "http_proxy", "https_proxy",
           "HTTP_PROXY", "HTTPS_PROXY"):
    os.environ.pop(_k, None)

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "workspace",
                                "iomp-project", "scripts"))
sys.path.insert(0, "/home/hatch/workspace/iomp-project/build/backend")

import httpx  # noqa: E402
import psycopg2  # noqa: E402

BASE = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:8002")
DB_URL = os.environ["DATABASE_URL"]

import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location(
    "e2e", "/home/hatch/workspace/iomp-project/scripts/e2e_test.py")
e2e = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e2e)
ADMIN_PASSWORD = e2e.ADMIN_PASSWORD
V2_ADMIN_EMAIL = e2e.V2_ADMIN_EMAIL

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("PASS  " if ok else "FAIL  ") + name + "  " + str(detail)[:160])


def main():
    from auth import UserStore
    legacy = UserStore()
    if "title-e2e" not in legacy.users:
        legacy.add_user("title-e2e", ADMIN_PASSWORD, "admin",
                        full_name="Title E2E Test Admin")
    c = httpx.Client(base_url=BASE, timeout=300.0, trust_env=False)

    r = c.post("/auth/login", json={"username": "title-e2e",
                                    "password": ADMIN_PASSWORD})
    check("legacy login (title-e2e)", r.status_code == 200, r.status_code)
    legacy_token = r.json().get("access_token", "") if r.status_code == 200 else ""
    legacyh = {"Authorization": f"Bearer {legacy_token}"}
    r = c.post("/auth/v2/login", json={"email": V2_ADMIN_EMAIL,
                                       "password": ADMIN_PASSWORD})
    check("v2 login", r.status_code == 200, r.status_code)
    v2_token = r.json().get("access_token", "") if r.status_code == 200 else ""
    v2h = {"Authorization": f"Bearer {v2_token}"}

    # Step 8 (verbatim): TEST ingest stays out of live views.
    csv_text = ("date,year,week,state_ut,district,Latitude,Longitude,disease,"
                "cases,deaths,preci,LAI,Temp\n"
                "2026-12-14,2026,51,Maharashtra,Mumbai,19.07,72.87,Dengue,180,0,0.01,20.0,300.0\n"
                "2026-12-14,2026,51,Maharashtra,Pune,18.52,73.85,Dengue,5,0,0.01,20.0,300.0\n")
    r = c.post("/ingest?is_test=true", files={"file": ("test_week.csv", csv_text)},
               headers=legacyh)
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

    # Step 9 (verbatim): forecast2 + risk map + beds + SSE + legacy reads.
    r = c.get("/forecast2", params={"top": 5})
    check("forecast2 200 with as_of",
          r.status_code == 200 and r.json().get("as_of_date") == "2022-06-13",
          f"{r.status_code} {r.text[:200]}")
    if r.status_code == 200:
        top1 = r.json()["forecasts"][0]
        print(f"  top forecast: {top1['district']} {top1['disease']} "
              f"p={top1['probability']}")
        check("forecast2 rows carry plain-language reasons",
              isinstance(top1.get("reasons"), list) and len(top1["reasons"]) >= 4,
              str(top1.get("reasons"))[:160])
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

    # Step 10 (verbatim from scripts/e2e_test.py): bed reporting +
    # bed surge alerts (migration 009, TEST data).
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

    # Step 11 (verbatim): forecast-surge check (admin).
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

    # Title endpoints (new, 26 Dec 2026).
    r = c.get("/api/v2/syndromes")
    check("syndromes: 3 syndromes, totals add to 8984 rows",
          r.status_code == 200 and len(r.json().get("syndromes", [])) == 3
          and sum(s.get("report_rows", 0) for s in r.json()["syndromes"]) == 8984
          and any(m.get("name") == "Respiratory"
                  for m in r.json().get("missing_syndromes", [])),
          f"{r.status_code} {r.text[:160]}")
    r = c.get("/api/v2/syndromic-trends",
              params={"syndrome": "Febrile (vector-borne fever)"})
    check("syndromic trends: febrile series + trend label",
          r.status_code == 200 and len(r.json().get("epiclim", [])) > 0
          and r.json().get("trend") in
          ("rising", "falling", "stable", "too little data"),
          f"{r.status_code} trend={r.json().get('trend') if r.status_code == 200 else '?'}")
    r = c.get("/api/v2/outbreaks")
    _o = r.json().get("outbreaks", []) if r.status_code == 200 else []
    check("outbreaks: 44 AES clusters + real alerts, none invented",
          r.status_code == 200
          and sum(1 for o in _o if o.get("kind") == "aes-cluster") == 44
          and all(o.get("kind") in ("alert", "aes-cluster") for o in _o),
          f"{r.status_code} count={r.json().get('count') if r.status_code == 200 else '?'}")
    r = c.get("/api/v2/outbreaks", params={"state": "Bihar"})
    check("outbreaks filter by state (Bihar has Muzaffarpur cluster)",
          r.status_code == 200 and r.json().get("count", 0) >= 1
          and all(o.get("state") == "Bihar" for o in r.json()["outbreaks"]),
          f"{r.status_code} count={r.json().get('count') if r.status_code == 200 else '?'}")
    r = c.get("/api/v2/forecast-reasons",
              params={"state": "Maharashtra", "district": "Pune",
                      "disease": "Dengue"})
    check("forecast reasons: Pune Dengue, 5+ reasons, no SHAP claim",
          r.status_code == 200 and len(r.json().get("reasons", [])) >= 5
          and "not SHAP" in " ".join(r.json()["reasons"]),
          f"{r.status_code} {r.text[:160]}")
    r = c.get("/trend", params={"state": "MAHARASHTRA", "disease": "Dengue",
                                "weeks": 12, "district": "Pune"})
    check("trend: uppercase state MAHARASHTRA now 200 (was 404)",
          r.status_code == 200 and r.json().get("total_cases") == 596,
          f"{r.status_code} {r.text[:160]}")
    r = c.get("/trend", params={"state": "Maharashtra", "disease": "Dengue",
                                "weeks": 12, "district": "Ahmadnagar"})
    check("trend: Ahmadnagar still honestly 404 (name mismatch, not data)",
          r.status_code == 404, f"{r.status_code}")

    print(f"\n{len(PASS)} passed, {len(FAIL)} failed: {FAIL}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
