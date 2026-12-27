"""Stage 3 tests — Live data (IDSP parser, clinic reports, SSE).

Run:  python -m pytest build/backend/test_stage3_live_data.py -v
       (from the project root, in the sandbox venv)

What is tested here, and what is NOT:
* TESTED (pure Python, no database): the IDSP PDF-text parser
  against verbatim rows from the real week 36, 2026 NCDC PDF;
  the import dedupe logic; the clinic flagging rules and the
  FastAPI endpoints (in-memory store); the SSE bus + endpoint.
* NOT TESTED LIVE: anything that needs Postgres. There is no
  Postgres in this sandbox (no `psql`, no server), so migration
  005, PostgresClinicStore and insert_rows were NOT run against a
  real database. They must be run on the user's laptop / server
  with `python db/migrate.py` + `python scripts/fetch_idsp.py`
  before Stage 3 is called done. The SQL is written to match the
  001_init.sql conventions exactly (same CHECK vocabularies,
  same schema_migrations recording).
"""

import asyncio
import sys
import uuid
from datetime import date
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))

from clinic import MemoryClinicStore, make_clinic_router, submit_report  # noqa: E402
from clinic import ClinicReportIn  # noqa: E402
import idsp  # noqa: E402
from idsp import find_pdf_links, import_parsed, parse_text  # noqa: E402
import sse  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "test_fixtures_week36.txt"
SOURCE_URL = ("https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/"
              "2026/week36_1793856221.pdf")


# ------------------------------------------------------------------
# IDSP parser — real week 36, 2026 text
# ------------------------------------------------------------------
def test_parse_week36_fixture():
    parsed = parse_text(FIXTURE.read_text(), SOURCE_URL)
    assert parsed.week_start == date(2026, 8, 31)
    assert parsed.report_year == 2026
    assert parsed.report_week == 36
    # 7 rows parse cleanly; 4 go to the review queue (see fixture header).
    assert len(parsed.rows) == 7, [r.unique_id for r in parsed.rows]
    assert len(parsed.bad) == 4, [(b.unique_id, b.reason) for b in parsed.bad]

    by_id = {r.unique_id: r for r in parsed.rows}
    r = by_id["AS/KOK/2026/36/1448"]
    assert (r.state_ut, r.district, r.disease, r.cases, r.deaths) == (
        "Assam", "Kokrajhar", "Measles", 11, 0)
    assert r.outbreak_start == date(2026, 9, 3)
    assert r.reported_date == date(2026, 9, 4)
    assert r.source_url == SOURCE_URL

    # "Suspected ... Food Poisoning" split by the numbers still joins up.
    r = by_id["AS/LAK/2026/36/1449"]
    assert (r.district, r.disease, r.cases, r.deaths) == (
        "Lakhimpur", "Suspected Food Poisoning", 30, 0)
    # Split disease word: "Chickenpo x" -> Chickenpox.
    assert by_id["AS/LAK/2026/36/1450"].disease == "Chickenpox"
    assert by_id["AS/LAK/2026/36/1450"].cases == 6
    assert by_id["AS/MAR/2026/36/1451"].cases == 20
    assert by_id["AS/MAR/2026/36/1452"].disease == "Shigellosis"
    # Scrambled numeric blocks (stage 2 of the parser).
    assert by_id["KL/MAL/2026/36/1460"].cases == 38
    assert by_id["KL/THR/2026/36/1461"].cases == 126
    assert by_id["KL/THR/2026/36/1461"].disease == "Mumps"

    bad_ids = {b.unique_id for b in parsed.bad}
    assert bad_ids == {"AS/NAL/2026/36/1453", "BR/GOP/2026/36/1454",
                       "MH/MUM/2026/36/147", "ZZ/XXX/2026/36/9999"}
    # Every bad parse keeps its raw text and a reason — nothing is dropped.
    assert all(b.raw_text and b.reason for b in parsed.bad)


def test_row_hash_is_stable_and_content_based():
    parsed = parse_text(FIXTURE.read_text(), SOURCE_URL)
    row = parsed.rows[0]
    assert row.row_hash == row.compute_hash()
    assert len(row.row_hash) == 64  # sha256 hex
    # Changing the case count changes the hash (dedupe key).
    altered = parse_text(FIXTURE.read_text(), SOURCE_URL).rows[0]
    altered.cases = 12
    assert altered.compute_hash() != row.row_hash


def test_reimport_dedupes_to_zero_new_rows():
    parsed = parse_text(FIXTURE.read_text(), SOURCE_URL)
    existing: set = set()
    first = import_parsed(parsed.rows, parsed.bad, existing)
    assert len(first["new"]) == 7
    assert len(first["skipped_already_present"]) == 0
    second = import_parsed(parsed.rows, parsed.bad, existing)
    assert len(second["new"]) == 0
    assert len(second["skipped_already_present"]) == 7
    # The review-queue items survive both passes (they are not dropped).
    assert len(second["review_queue"]) == 4


def test_listing_link_extraction():
    html = """
    <a href="uploads/weekly_outbreaks/2026/week36_1793856221.pdf">Week 36</a>
    <a href="uploads/weekly_outbreaks/2025/week4_1788950209.pdf">Week 4</a>
    <a href="index.php">not a pdf</a>
    """
    links = find_pdf_links(html)
    assert links[(2026, 36)] == (
        "https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/"
        "2026/week36_1793856221.pdf")
    assert links[(2025, 4)].endswith("week4_1788950209.pdf")
    assert len(links) == 2


# ------------------------------------------------------------------
# Clinic reports — rules + endpoints (in-memory store)
# ------------------------------------------------------------------
def _report(facility=1, disease="Dengue", day="2026-12-20", cases=5,
            deaths=0, uid=None):
    return ClinicReportIn(
        facility_id=facility, reported_by="ANM Asha", report_date=date.fromisoformat(day),
        disease=disease, cases=cases, deaths=deaths,
        client_uuid=uid or uuid.uuid4())


def _app(store, events=None):
    app = FastAPI()
    app.include_router(make_clinic_router(store, publish=events))
    return TestClient(app)


def test_same_client_uuid_twice_is_one_row():
    store = MemoryClinicStore()
    uid = uuid.uuid4()
    out1, status1 = submit_report(store, _report(uid=uid))
    out2, status2 = submit_report(store, _report(uid=uid, cases=99))
    assert status1 == 201 and status2 == 200
    assert out2.duplicate is True
    assert out2.cases == 5  # the ORIGINAL row, not the replayed 99
    assert len(store.list()) == 1


def test_same_key_different_uuid_is_flagged_not_dropped():
    store = MemoryClinicStore()
    submit_report(store, _report(uid=uuid.uuid4()))
    out, status = submit_report(store, _report(uid=uuid.uuid4(), cases=7))
    assert status == 201
    assert out.duplicate_flag == "same-key"
    assert out.review_status == "review"
    assert len(store.list()) == 2  # both rows kept


def test_implausible_jump_flags_but_stores():
    store = MemoryClinicStore()
    for i, c in enumerate([8, 10, 12, 9, 11]):
        submit_report(store, _report(day=f"2026-11-{10 + i:02d}", cases=c,
                                     uid=uuid.uuid4()))
    out, _ = submit_report(store, _report(day="2026-12-20", cases=150,
                                          uid=uuid.uuid4()))
    assert out.implausible_flag is True
    assert out.review_status == "review"
    assert "10x recent median" in (out.implausible_reason or "")
    assert len(store.list()) == 6  # flagged, still stored


def test_absolute_implausible_limit():
    store = MemoryClinicStore()
    out, _ = submit_report(store, _report(cases=1500, uid=uuid.uuid4()))
    assert out.implausible_flag is True
    assert "absolute limit" in (out.implausible_reason or "")


def test_zero_report_accepted():
    store = MemoryClinicStore()
    out, status = submit_report(store, _report(cases=0, uid=uuid.uuid4()))
    assert status == 201
    assert out.is_zero_report is True
    assert out.review_status == "ok"


def test_deaths_above_cases_rejected():
    store = MemoryClinicStore()
    with pytest.raises(Exception) as exc:
        submit_report(store, _report(cases=2, deaths=5, uid=uuid.uuid4()))
    assert "deaths cannot exceed cases" in str(exc.value)


def test_clinic_endpoints_end_to_end():
    published = []
    client = _app(MemoryClinicStore(), events=lambda t, p: published.append((t, p)))
    uid = str(uuid.uuid4())
    body = {"facility_id": 3, "reported_by": "ANM Asha",
            "report_date": "2026-12-20", "disease": "Dengue",
            "cases": 12, "deaths": 0, "client_uuid": uid}
    r1 = client.post("/clinic/reports", json=body,
                     headers={"X-Facility-Id": "3"})
    assert r1.status_code == 201, r1.text
    # Replay with the same client_uuid: 200 + duplicate, one row.
    r2 = client.post("/clinic/reports", json={**body, "cases": 50},
                     headers={"X-Facility-Id": "3"})
    assert r2.status_code == 200 and r2.json()["duplicate"] is True
    assert r2.json()["cases"] == 12
    # Header / body facility mismatch is refused.
    r3 = client.post("/clinic/reports", json=body,
                     headers={"X-Facility-Id": "99"})
    assert r3.status_code == 403
    # List + filter.
    r4 = client.get("/clinic/reports", params={"facility": 3})
    assert r4.json()["count"] == 1
    # The submit published an SSE event.
    assert published and published[0][0] == "clinic.report"


# ------------------------------------------------------------------
# SSE bus + endpoint
# ------------------------------------------------------------------
def test_sse_bus_publish_subscribe():
    async def run():
        bus = sse.EventBus()
        q = bus.subscribe()
        bus.publish("clinic.report", {"cases": 12})
        event = await asyncio.wait_for(q.get(), timeout=2)
        assert event["type"] == "clinic.report"
        assert event["payload"]["cases"] == 12
        bus.unsubscribe(q)

    asyncio.run(run())


def test_sse_format_and_heartbeat(monkeypatch):
    monkeypatch.setattr(sse, "HEARTBEAT_SECONDS", 0.05)
    event = {"type": "idsp.import", "payload": {"rows": 44}, "ts": 0.0}
    assert sse.format_sse(event) == (
        'event: idsp.import\ndata: {"rows": 44}\n\n')

    async def run():
        bus = sse.EventBus()
        lines = []
        async for line in sse.event_stream(bus):
            lines.append(line)
            if len(lines) >= 2:
                break
        assert lines[0] == ": heartbeat\n\n"
        assert lines[1] == ": heartbeat\n\n"

    asyncio.run(run())


def test_events_endpoint_streams(monkeypatch):
    monkeypatch.setattr(sse, "HEARTBEAT_SECONDS", 0.05)
    app = FastAPI()
    app.include_router(sse.make_events_router(sse.EventBus()))
    client = TestClient(app)
    with client.stream("GET", "/events") as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        line = next(resp.iter_lines())
        assert line == ": heartbeat"
    r = client.get("/events/recent")
    assert r.status_code == 200 and r.json()["events"] == []


def test_offline_queue_js_parses():
    import shutil
    import subprocess
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed in this sandbox")
    js = Path(__file__).resolve().parent / "clinic_offline_queue.js"
    proc = subprocess.run([node, "--check", str(js)],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


# ------------------------------------------------------------------
# Migration 005 — static checks only (no Postgres in the sandbox)
# ------------------------------------------------------------------
def test_migration_005_mentions_required_tables():
    sql = (Path(__file__).resolve().parent.parent.parent
           / "db" / "migrations" / "005_live_data.sql").read_text()
    for table in ("idsp_imports", "idsp_rows", "idsp_fetch_checks",
                  "facilities", "clinic_reports"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql
    assert "client_uuid" in sql and "UNIQUE" in sql
    assert "005_live_data" in sql
    # Exactly 5 tables, and none of them is disease_reports: the
    # live-data stream must never touch the EpiClim series.
    assert sql.count("CREATE TABLE IF NOT EXISTS") == 5
    assert "CREATE TABLE IF NOT EXISTS disease_reports" not in sql
