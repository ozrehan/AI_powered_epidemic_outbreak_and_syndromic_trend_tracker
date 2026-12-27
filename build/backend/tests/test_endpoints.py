"""Endpoint regression tests against a real loaded Postgres.

Run from build/backend with the database migrated + loaded
(db/migrate.py, db/load.py, db/load_infrastructure.py):

    DATABASE_URL=postgresql://... JWT_SECRET=... \
        python -m pytest tests/test_endpoints.py -v

Skipped (reported as skipped, never silently passed) when
DATABASE_URL is unset, because the backend is Postgres-only by
design — there is no CSV fallback to test against.

Numbers asserted here are the verified EpiClim totals:
8,984 rows / 796,427 cases; Maharashtra dengue 378 reports /
10,548 cases, last week 2022-05-16 (33 cases); Delhi dengue
80,452; Nagpur 879; 44 Nipah/AES clusters; bed totals India
818,661 / Maharashtra 62,289 / Telangana 21,612 (Health Dynamics
of India 2022-23).
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"),
    reason="DATABASE_URL not set (backend is Postgres-only)",
)


@pytest.fixture(scope="module")
def client():
    os.environ.setdefault("JWT_SECRET", "test-secret-for-endpoint-tests")
    os.environ.setdefault("SMS_TEST_MODE", "true")
    os.environ.setdefault("EMAIL_TEST_MODE", "true")
    os.environ.setdefault("SMS_PROVIDER", "mock")
    from fastapi.testclient import TestClient

    import main

    with TestClient(main.app) as c:
        yield c


def test_health(client):
    r = client.get("/")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database_mode"] == "postgres"


def test_trend_maharashtra_dengue(client):
    r = client.get("/trend", params={"state": "Maharashtra",
                                      "disease": "Dengue", "weeks": 1})
    assert r.status_code == 200
    body = r.json()
    assert body["total_cases"] == 10548
    assert body["weeks"][-1] == {"date": "2022-05-16", "cases": 33}


def test_models_four_verified_rows(client):
    r = client.get("/models")
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 4
    scores = {(row["model"], row["test_year"]): row["mae"] for row in rows}
    assert scores[("prophet", 2021)] == 14.1
    assert scores[("prophet", 2022)] == 5.9
    assert scores[("xgboost", 2021)] == 14.6
    assert scores[("xgboost", 2022)] == 17.4


def test_states_and_districts(client):
    r = client.get("/states", params={"disease": "Dengue"})
    assert r.status_code == 200
    states = r.json()
    assert states[0]["state"] == "Delhi"
    assert states[0]["total_cases"] == 80452

    r = client.get("/districts", params={"state": "Maharashtra",
                                          "disease": "Dengue"})
    assert r.status_code == 200
    districts = r.json()
    assert districts[0]["district"] == "Nagpur"
    assert districts[0]["total_cases"] == 879


def test_beds_india_total_not_404(client):
    """Regression: /beds?state=India used to 404 even though the
    India total (818,661) is in BED_TOTALS — forecasts are per
    state, so beds-needed is null, but the total must be served."""
    r = client.get("/beds", params={"state": "India"})
    assert r.status_code == 200
    body = r.json()
    assert body["total_beds"] == 818661
    assert body["beds_needed"] is None
    assert "per state" in body["note"]


def test_beds_known_states_and_unknown_404(client):
    for state, total in [("Maharashtra", 62289), ("Telangana", 21612)]:
        r = client.get("/beds", params={"state": state})
        assert r.status_code == 200
        assert r.json()["total_beds"] == total
    r = client.get("/beds", params={"state": "Narnia"})
    assert r.status_code == 404


def test_nipah_clusters_44(client):
    r = client.get("/nipah/clusters")
    assert r.status_code == 200
    assert len(r.json()) == 44


def test_alerts_starts_empty(client):
    r = client.get("/alerts")
    assert r.status_code == 200
    assert r.json() == []


def test_data_status(client):
    r = client.get("/data-status")
    assert r.status_code == 200
    body = r.json()
    assert body["data_ends"] == "2022-05-16"
    assert body["live_feed"]["status"] == "not_available"


def test_forecast2_precomputed(client):
    r = client.get("/forecast2")
    assert r.status_code == 200
    body = r.json()
    assert body["as_of_date"] == "2022-06-13"
    assert len(body["forecasts"]) > 0


def test_risk_map_ok(client):
    r = client.get("/api/v2/risk-map")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert len(body["districts"]) > 0
