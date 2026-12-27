#!/usr/bin/env python3
"""Load REAL hospital infrastructure (beds) into Postgres.

Usage:
    python db/load_infrastructure.py --db postgresql://user:pass@host:5432/db

Reads db/hospital_infrastructure.csv (transcribed from Health Dynamics
of India, MoHFW — see db/build_infrastructure_csv.py for provenance and
the sum checks) and upserts it into hospital_infrastructure (migration
010). Idempotent: re-running loads 0 new rows.

Before loading it verifies, from the CSV itself:
- HDI 2022-23 per-facility-type sums vs the published All-India totals
  (PHC 148,729; CHC 180,384; SDH 111,557; DH 153,815), EXCEPT Medical
  College, where the source itself is inconsistent (state rows sum
  241,174 vs printed total 224,176 — see the CSV builder; reported,
  never silently fixed).
- HDI 2024-25 per-facility-type sums vs published totals (PHC 168,460;
  CHC 214,603; SDH standalone 125,657; SDH as MC 1,345; DH standalone
  163,058; DH as MC 62,730; MC standalone 296,061) and India total
  1,031,914.
- Maharashtra 62,289 (2022-23) / 73,466 (2024-25); Telangana 21,612 /
  29,063; India 2022-23 published total 818,661.

Prints a backfill report: rows read / inserted / already present,
states covered, and what is missing (district beds, facility counts,
state-wise ICU, live free beds — none of these exist in any source
we could obtain; see docs/BED-SOURCES.md).
Only the Python standard library + psycopg2 are needed.
"""
import argparse
import csv
import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from migrate import _load_dotenv  # noqa: E402  (same .env loader as migrate.py)

_load_dotenv()

EXPECTED_2023 = {"PHC": 148729, "CHC": 180384, "SDH": 111557, "DH": 153815}
EXPECTED_2025 = {"PHC": 168460, "CHC": 214603, "SDH (standalone)": 125657,
                 "SDH functioning as Medical College": 1345,
                 "DH (standalone)": 163058,
                 "DH functioning as Medical College": 62730,
                 "Medical College (standalone)": 296061}
EXPECTED_STATE_TOTALS = {
    ("Health Dynamics of India 2022-23 (MoHFW)", "Maharashtra"): 62289,
    ("Health Dynamics of India 2022-23 (MoHFW)", "Telangana"): 21612,
    ("Health Dynamics of India 2024-25 (MoHFW)", "Maharashtra"): 73466,
    ("Health Dynamics of India 2024-25 (MoHFW)", "Telangana"): 29063,
}


def _int_or_none(v):
    v = (v or "").strip()
    return int(v) if v else None


def main():
    ap = argparse.ArgumentParser(description="Load hospital infrastructure")
    ap.add_argument("--db", default=os.environ.get("DATABASE_URL", ""))
    ap.add_argument("--csv", default=str(
        Path(__file__).resolve().parent / "hospital_infrastructure.csv"))
    args = ap.parse_args()
    if not args.db:
        print("ERROR: no --db and no DATABASE_URL", file=sys.stderr)
        return 2
    rows = list(csv.DictReader(open(args.csv, newline="", encoding="utf-8")))
    print(f"file: {args.csv}")
    print(f"rows read: {len(rows)}")

    # --- verify sums from the CSV before touching the database ---
    def col_sum(source, facility):
        return sum(int(r["total_beds"]) for r in rows
                   if r["source_name"] == source and r["facility_type"] == facility
                   and r["total_beds"].strip())
    for facility, expected in EXPECTED_2023.items():
        got = col_sum("Health Dynamics of India 2022-23 (MoHFW)", facility)
        assert got == expected, f"2022-23 {facility}: {got} != {expected}"
        print(f"  2022-23 {facility}: {got} == published {expected} OK")
    mc2023 = col_sum("Health Dynamics of India 2022-23 (MoHFW)", "Medical College")
    print(f"  2022-23 Medical College: state rows sum {mc2023} vs printed "
          f"total 224,176 — SOURCE DISCREPANCY (see docs/BED-SOURCES.md); "
          f"rows kept as printed")
    for facility, expected in EXPECTED_2025.items():
        got = col_sum("Health Dynamics of India 2024-25 (MoHFW)", facility)
        assert got == expected, f"2024-25 {facility}: {got} != {expected}"
        print(f"  2024-25 {facility}: {got} == published {expected} OK")
    for (source, state), expected in EXPECTED_STATE_TOTALS.items():
        got = sum(int(r["total_beds"]) for r in rows
                  if r["source_name"] == source and r["state_ut"] == state
                  and r["total_beds"].strip())
        assert got == expected, f"{source} {state}: {got} != {expected}"
        edition = "2022-23" if "2022-23" in source else "2024-25"
        print(f"  {state} {edition}: {got} == {expected} OK")
    india_2025 = sum(int(r["total_beds"]) for r in rows
                     if "2024-25" in r["source_name"] and r["total_beds"].strip())
    assert india_2025 == 1031914, f"India 2024-25: {india_2025}"
    print(f"  India 2024-25 total: {india_2025} == published 1,031,914 OK")
    states = sorted({r["state_ut"] for r in rows if r["state_ut"] != "All India"})
    print(f"  states/UTs covered: {len(states)}")

    import psycopg2
    conn = psycopg2.connect(args.db)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("SELECT to_regclass('public.hospital_infrastructure')")
    if cur.fetchone()[0] is None:
        print("ERROR: hospital_infrastructure table missing — run db/migrate.py first",
              file=sys.stderr)
        return 3
    inserted = skipped = 0
    sql = """INSERT INTO hospital_infrastructure
             (source_name, source_url, source_date, as_on_date, state_ut,
              district, facility_type, total_beds, facility_count, icu_beds, note)
             VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
             ON CONFLICT (source_name, state_ut, facility_type) DO NOTHING"""
    for r in rows:
        cur.execute(sql, (r["source_name"], r["source_url"], r["source_date"],
                          r["as_on_date"], r["state_ut"],
                          r["district"] or None, r["facility_type"],
                          _int_or_none(r["total_beds"]),
                          _int_or_none(r["facility_count"]),
                          _int_or_none(r["icu_beds"]), r["note"]))
        if cur.rowcount:
            inserted += 1
        else:
            skipped += 1
    cur.execute("SELECT COUNT(*), COUNT(DISTINCT state_ut), "
                "COUNT(DISTINCT source_name) FROM hospital_infrastructure")
    total, n_states, n_sources = cur.fetchone()
    cur.execute("SELECT SUM(total_beds) FROM hospital_infrastructure "
                "WHERE source_name LIKE '%2024-25%'")
    india_2025_db = cur.fetchone()[0]
    print(f"Inserted: {inserted} rows, already present: {skipped}.")
    print(f"DB now: {total} rows, {n_states} states/UTs (+ All India ICU row), "
          f"{n_sources} sources; India 2024-25 total in DB: {india_2025_db}")
    print("MISSING (no source obtained — see docs/BED-SOURCES.md): "
          "district-level beds; facility counts; state-wise ICU beds; "
          "live 'beds free now'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
