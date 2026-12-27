"""Phase 1 tests — data foundation.

Run:  /tmp/phase1-venv/bin/python -m pytest db/tests/ -v
Pure-function tests always run. Database tests need a Postgres URL in
TEST_DATABASE_URL (a scratch database — the tests create and drop
their own tables via the migrations; they never touch production data).
If TEST_DATABASE_URL is unset, DB tests are skipped and reported as such.

Every number below is computed from data/epiclim_clean.csv itself:
- 8,984 rows; 796,427 cases; Maharashtra dengue 378 rows / 10,548 cases
- exact duplicate groups: 10 groups, 20 rows (10 EXTRA rows)
- same-key groups: 496 groups, 1,096 rows (600 EXTRA rows)
- outliers (past-only 52w median, strictly earlier dates): 91 rows
- rows with no earlier report in 52w: 3,762
- deaths > cases: 0 rows (flag rule still tested with a synthetic row)
"""

import csv
import hashlib
import os
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import load as loader  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CSV = REPO / "data" / "epiclim_clean.csv"
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "")

# All migrations in db/migrations/ (no 007 was ever created).
EXPECTED_MIGRATIONS = [
    "001_init", "002_legacy_cases_weekly", "003_model_runs_alerts",
    "004_forecast_results", "005_live_data", "006_alerts_system",
    "008_users_hardening", "009_bed_reports",
    "010_hospital_infrastructure",
]


def load_records():
    records, errors = loader.read_and_validate(str(CSV))
    assert errors == [], f"validation errors: {errors[:5]}"
    return records


@pytest.fixture(scope="module")
def flagged():
    records = load_records()
    stats = loader.compute_flags(records)
    return records, stats


def test_file_shape(flagged):
    records, _ = flagged
    assert len(records) == 8984
    assert sum(r["cases"] for r in records) == 796427
    maha = [r for r in records if r["state_ut"] == "Maharashtra" and r["disease"] == "Dengue"]
    assert len(maha) == 378
    assert sum(r["cases"] for r in maha) == 10548


def test_all_dates_are_mondays(flagged):
    records, _ = flagged
    assert all(r["date"].weekday() == 0 for r in records)
    assert min(r["date"] for r in records) == date(2008, 12, 29)
    assert max(r["date"] for r in records) == date(2022, 6, 13)


def test_exact_duplicate_groups(flagged):
    # 10 EXTRA rows => 10 groups, 20 rows flagged 'exact'.
    _, stats = flagged
    assert stats["exact_rows"] == 20
    records, _ = flagged
    exact = [r for r in records if r["duplicate_flag"] == "exact"]
    assert len(exact) == 20
    assert len({r["duplicate_group_id"] for r in exact}) == 10


def test_same_key_duplicate_groups(flagged):
    # 600 EXTRA rows => 496 groups, 1,096 rows in those groups.
    _, stats = flagged
    assert stats["same_key_groups"] == 496
    assert stats["same_key_rows"] == 1096


def test_outlier_rule_past_only(flagged):
    # 91 rows: 6 by cases > 10,000, 85 by >10x past-52w median.
    # The user's earlier count of 90 counted same-date rows as
    # "earlier"; this loader uses strictly earlier dates only, so
    # same-week duplicates cannot inflate the median. See db/load.py.
    _, stats = flagged
    assert stats["outliers"] == 91
    assert stats["no_earlier"] == 3762
    records, _ = flagged
    big = [r for r in records if r["cases"] > 10000]
    assert len(big) == 6
    assert all(r["outlier_flag"] for r in big)
    assert max(r["cases"] for r in records) == 51225


def test_outlier_uses_no_future_information():
    # A row must not be flagged because of a LATER spike, and a
    # same-date duplicate must not count as "earlier history".
    recs = [
        {"date": date(2020, 1, 6), "year": 2020, "week": 2, "state_ut": "X",
         "district": "D", "latitude": 0.0, "longitude": 0.0, "disease": "Dengue",
         "cases": 5, "deaths": None, "preci": None, "lai": None, "temp_k": 300.0,
         "is_test": False, "lineno": 2},
        {"date": date(2020, 1, 6), "year": 2020, "week": 2, "state_ut": "X",
         "district": "D", "latitude": 0.0, "longitude": 0.0, "disease": "Dengue",
         "cases": 500, "deaths": None, "preci": None, "lai": None, "temp_k": 300.0,
         "is_test": False, "lineno": 3},
        {"date": date(2020, 1, 13), "year": 2020, "week": 3, "state_ut": "X",
         "district": "D", "latitude": 0.0, "longitude": 0.0, "disease": "Dengue",
         "cases": 60, "deaths": None, "preci": None, "lai": None, "temp_k": 300.0,
         "is_test": False, "lineno": 4},
    ]
    # 500 on 6 Jan: same-date earlier row is 5 cases; strictly-earlier
    # history is empty, so only the 10,000 rule could flag it — it must not flag.
    # 60 on 13 Jan: earlier median is median(5, 500) = 252.5; 60 is not > 2,525.
    stats = loader.compute_flags(recs)
    assert stats["outliers"] == 0
    assert stats["no_earlier"] == 2  # both 6 Jan rows have no earlier date


def test_deaths_exceeds_cases_flags_not_rejects(flagged):
    _, stats = flagged
    assert stats["deaths_flag"] == 0  # no row in this file breaks it
    rec = {"date": date(2020, 1, 6), "year": 2020, "week": 2, "state_ut": "X",
           "district": "D", "latitude": 0.0, "longitude": 0.0, "disease": "Dengue",
           "cases": 2, "deaths": 5, "preci": None, "lai": None, "temp_k": 300.0,
           "is_test": False, "lineno": 2}
    loader.compute_flags([rec])
    assert rec["deaths_exceeds_cases"] is True
    assert rec["review_status"] == "review"


def test_temp_flag_never_drops():
    recs = []
    for temp_k, cases in [(259.68, 10), (327.728, 10), (300.0, 10), (None, 10)]:
        recs.append({"date": date(2020, 1, 6), "year": 2020, "week": 2, "state_ut": "X",
                     "district": "D", "latitude": 0.0, "longitude": 0.0, "disease": "Dengue",
                     "cases": cases, "deaths": None, "preci": None, "lai": None,
                     "temp_k": temp_k, "is_test": False, "lineno": 2})
    loader.compute_flags(recs)
    assert recs[0]["temp_flag"] is not None  # -13.5 C
    assert recs[1]["temp_flag"] is not None  # 54.6 C
    assert recs[2]["temp_flag"] is None
    assert recs[3]["temp_flag"] is None


def test_monday_validation_rejects_non_monday():
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
        f.write("date,year,week,state_ut,district,Latitude,Longitude,disease,cases,deaths,preci,LAI,Temp\n")
        f.write("2022-01-04,2022,2,Maharashtra,Pune,18.5,73.8,Dengue,5,,,,,\n")  # Tuesday
        path = f.name
    _, errors = loader.read_and_validate(path)
    assert any("not a Monday" in e for e in errors)


def test_md5_identifies_file():
    # Either the approved file or the deterministic Zenodo rebuild
    # (scripts/clean_epiclim.py) — same 8,984 rows / 796,427 cases,
    # Temp formatting differs by under 1e-6 K. Anything else fails.
    assert loader.md5_of_file(str(CSV)) in loader.KNOWN_MD5S
    assert loader.KNOWN_MD5 == "0e89a886ad162a9a136ad761259dbbe4"
    assert loader.KNOWN_REBUILD_MD5 == "1c1bd3131ad0be2ef3bb2578d963f88e"


def test_row_hash_is_stable():
    records, _ = loader.read_and_validate(str(CSV))
    h1 = loader.canonical_row_hash(records[0])
    h2 = loader.canonical_row_hash(records[0])
    assert h1 == h2 and len(h1) == 64
    assert hashlib.sha256(b"").hexdigest() != h1


# ---- Database tests (need TEST_DATABASE_URL) -------------------------------

def _db_available():
    return bool(TEST_DB_URL)


@pytest.mark.skipif(not _db_available(), reason="TEST_DATABASE_URL not set")
def test_migrations_empty_db():
    import psycopg2
    conn = psycopg2.connect(TEST_DB_URL)
    try:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        conn.commit()
    finally:
        conn.close()
    r = subprocess.run([sys.executable, str(REPO / "db" / "migrate.py"),
                        "--db", TEST_DB_URL], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    import psycopg2
    conn = psycopg2.connect(TEST_DB_URL)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version FROM schema_migrations ORDER BY version")
            assert [x[0] for x in cur.fetchall()] == EXPECTED_MIGRATIONS
    finally:
        conn.close()


@pytest.mark.skipif(not _db_available(), reason="TEST_DATABASE_URL not set")
def test_migrations_with_legacy_table():
    import psycopg2
    conn = psycopg2.connect(TEST_DB_URL)
    try:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
            # Minimal legacy Day 3 table, as build/database/schema.sql made it.
            cur.execute("""CREATE TABLE cases_weekly (
                id SERIAL PRIMARY KEY, date DATE NOT NULL, year INT NOT NULL,
                week INT NOT NULL, state_ut TEXT NOT NULL, district TEXT NOT NULL,
                latitude DOUBLE PRECISION, longitude DOUBLE PRECISION,
                disease TEXT NOT NULL, cases INT NOT NULL, deaths INT,
                preci DOUBLE PRECISION, lai DOUBLE PRECISION, temp DOUBLE PRECISION)""")
            cur.execute("""INSERT INTO cases_weekly
                (date, year, week, state_ut, district, latitude, longitude,
                 disease, cases, deaths, preci, lai, temp)
                VALUES ('2022-05-16', 2022, 20, 'Maharashtra', 'Pune', 18.5, 73.8,
                        'Dengue', 33, NULL, 0.01, 20.0, 300.0)""")
        conn.commit()
    finally:
        conn.close()
    r = subprocess.run([sys.executable, str(REPO / "db" / "migrate.py"),
                        "--db", TEST_DB_URL], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    import psycopg2
    conn = psycopg2.connect(TEST_DB_URL)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version FROM schema_migrations ORDER BY version")
            assert [x[0] for x in cur.fetchall()] == EXPECTED_MIGRATIONS
            cur.execute("SELECT COUNT(*) FROM disease_reports")
            assert cur.fetchone()[0] == 1
            cur.execute("SELECT cases FROM v_disease_reports_live")
            assert cur.fetchone()[0] == 33
    finally:
        conn.close()


@pytest.mark.skipif(not _db_available(), reason="TEST_DATABASE_URL not set")
def test_load_full_file_and_idempotency():
    import psycopg2
    conn = psycopg2.connect(TEST_DB_URL)
    try:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        conn.commit()
    finally:
        conn.close()
    env = dict(os.environ)
    for cmd in (["migrate.py"], ["load.py"]):
        pass
    r = subprocess.run([sys.executable, str(REPO / "db" / "migrate.py"),
                        "--db", TEST_DB_URL], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r1 = subprocess.run([sys.executable, str(REPO / "db" / "load.py"),
                         "--db", TEST_DB_URL, "--file", str(CSV),
                         "--mapping", str(REPO / "db" / "district_mapping.csv")],
                        capture_output=True, text=True, cwd=str(REPO))
    assert r1.returncode == 0, r1.stdout + r1.stderr
    r2 = subprocess.run([sys.executable, str(REPO / "db" / "load.py"),
                         "--db", TEST_DB_URL, "--file", str(CSV),
                         "--mapping", str(REPO / "db" / "district_mapping.csv")],
                        capture_output=True, text=True, cwd=str(REPO))
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert "Already loaded" in r2.stdout
    import psycopg2
    conn = psycopg2.connect(TEST_DB_URL)
    try:
     with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*), COALESCE(SUM(cases),0) FROM disease_reports")
        n, total = cur.fetchone()
        assert (n, total) == (8984, 796427)
        cur.execute("SELECT COUNT(*) FROM disease_reports WHERE is_test")
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT COUNT(*) FROM v_disease_reports_live")
        assert cur.fetchone()[0] == 8984
        cur.execute("SELECT COUNT(*) FROM disease_reports WHERE duplicate_flag='exact'")
        assert cur.fetchone()[0] == 20
        cur.execute("SELECT COUNT(*) FROM disease_reports WHERE duplicate_flag='same-key'")
        assert cur.fetchone()[0] == 1076  # 1,096 same-key rows minus 20 exact rows (flag is 'exact')
        cur.execute("SELECT COUNT(DISTINCT duplicate_group_id) FROM disease_reports WHERE duplicate_flag='same-key'")
        # 487, not 496: 9 same-key groups consist entirely of exact
        # duplicate rows, so no row in them carries a same-key group id.
        assert cur.fetchone()[0] == 487
        cur.execute("SELECT COUNT(*) FROM disease_reports WHERE outlier_flag")
        assert cur.fetchone()[0] == 91
        cur.execute("SELECT COUNT(*) FROM disease_reports WHERE deaths_exceeds_cases")
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT COUNT(*) FROM districts")
        assert cur.fetchone()[0] == 795
        cur.execute("SELECT COUNT(*) FROM districts WHERE mapping_status='matched'")
        assert cur.fetchone()[0] == 582
        cur.execute("SELECT COUNT(*) FROM districts WHERE mapping_status='unmatched'")
        assert cur.fetchone()[0] == 213
        cur.execute("SELECT COUNT(*) FROM load_runs WHERE status='ok'")
        assert cur.fetchone()[0] == 1
        cur.execute("SELECT COUNT(*) FROM disease_reports dr JOIN districts d "
                    "ON dr.district_id=d.id WHERE d.state_ut='Maharashtra' "
                    "AND dr.disease='Dengue'")
        assert cur.fetchone()[0] == 378
    finally:
        conn.close()
