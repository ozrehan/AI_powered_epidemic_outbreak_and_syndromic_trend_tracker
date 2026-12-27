"""
Day 3 — Load the two CSV files into the database.

What it loads:
  1. epiclim_clean.csv  -> cases_weekly   (8,984 rows)
  2. HMIS 2010-11 CSV   -> hospitals      (133,464 rows: one row per
                                            state / parameter / type / month
                                            that actually has a number)

How to run it (from this folder, on your laptop):
  set DATABASE_URL=postgresql://epidemic:YOUR_PASSWORD@localhost:5432/epidemic_tracker
  python load_data.py

  Or dry-run first (loads nothing, just prints the counts):
  python load_data.py --dry-run

No password is written in this file. The database address comes
from the DATABASE_URL environment variable. If it is missing,
the script stops and tells you.

Why TRUNCATE and not ON CONFLICT?
  The EpiClim file has 1,096 rows that share the same
  date + state + district + disease (separate outbreak reports
  from the same week). A "skip if already there" rule would
  silently throw away 600 rows. So loading empties the two
  tables first and loads everything again. Re-running the script
  always ends with the same 8,984 + 133,464 rows — no duplicates.
"""

import argparse
import os
import sys

import pandas as pd

# --- File locations (change with --cases / --hmis if yours are elsewhere) ---
# These defaults match the folders in this project.
DEFAULT_CASES = "../../data/epiclim_clean.csv"
DEFAULT_HMIS = "../../../user/files/hmis-item-rpt-ind-for-2010-11.csv"

# HMIS months, in order. The file is the financial year 2010-11,
# so April 2010 comes first and March 2011 comes last.
HMIS_MONTHS = [
    ("April", "2010-04-01"),
    ("May", "2010-05-01"),
    ("June", "2010-06-01"),
    ("July", "2010-07-01"),
    ("August", "2010-08-01"),
    ("September", "2010-09-01"),
    ("October", "2010-10-01"),
    ("November", "2010-11-01"),
    ("December", "2010-12-01"),
    ("January", "2011-01-01"),
    ("February", "2011-02-01"),
    ("March", "2011-03-01"),
]


def _num(value):
    """Turn a pandas empty cell (NaN) into None, so the database stores NULL."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    return value


def prepare_cases(path):
    """Read the cleaned EpiClim file. Returns a list of rows for cases_weekly."""
    df = pd.read_csv(path, parse_dates=["date"])
    needed = ["date", "year", "week", "state_ut", "district", "Latitude",
              "Longitude", "disease", "cases", "deaths", "preci", "LAI", "Temp"]
    missing = [c for c in needed if c not in df.columns]
    if missing:
        sys.exit(f"ERROR: {path} is missing columns: {missing}")
    rows = []
    for r in df.itertuples(index=False):
        rows.append((
            r.date.date(), int(r.year), int(r.week),
            str(r.state_ut), str(r.district),
            _num(r.Latitude), _num(r.Longitude),
            str(r.disease), int(r.cases), _num(r.deaths),
            _num(r.preci), _num(r.LAI), _num(r.Temp),
        ))
    return rows


def prepare_hospitals(path):
    """Read the HMIS file and unfold it: one row per month with a number.

    The file is wide (one column per month). The table is long
    (one row per month). Empty cells are skipped, not loaded as zero.
    """
    df = pd.read_csv(path)
    needed = ["State", "Parameters", "Type"] + [m for m, _ in HMIS_MONTHS]
    missing = [c for c in needed if c not in df.columns]
    if missing:
        sys.exit(f"ERROR: {path} is missing columns: {missing}")
    rows = []
    for r in df.itertuples(index=False):
        state = str(r.State)
        parameter = str(r.Parameters)
        kind = str(r.Type)
        for month_col, month_date in HMIS_MONTHS:
            value = _num(getattr(r, month_col))
            if value is None:
                continue  # empty cell: no number was reported that month
            try:
                num_value = float(value)
            except (TypeError, ValueError):
                # One cell in the file holds a note instead of a number:
                # Madhya Pradesh, "Stock position of JE vaccines",
                # November 2010: "Data for this item can not be cumulated".
                # Skip it rather than guessing a number.
                continue
            # district: the HMIS file has no district column, so it stays NULL.
            rows.append((state, None, parameter, kind, month_date, num_value))
    return rows


def main():
    parser = argparse.ArgumentParser(description="Load EpiClim + HMIS into the database.")
    parser.add_argument("--cases", default=DEFAULT_CASES,
                        help="path to epiclim_clean.csv")
    parser.add_argument("--hmis", default=DEFAULT_HMIS,
                        help="path to hmis-item-rpt-ind-for-2010-11.csv")
    parser.add_argument("--dry-run", action="store_true",
                        help="only print what would be loaded, load nothing")
    args = parser.parse_args()

    cases_rows = prepare_cases(args.cases)
    hospital_rows = prepare_hospitals(args.hmis)

    maha = [r for r in cases_rows if r[3] == "Maharashtra" and r[7] == "Dengue"]
    maha_cases = sum(r[8] for r in maha)

    print(f"cases file:    {len(cases_rows):,} rows ready to load")
    print(f"  of which Maharashtra dengue: {len(maha):,} rows, {maha_cases:,} cases")
    print(f"hospitals file: {len(hospital_rows):,} rows ready to load "
          f"(months with a number; empty cells skipped)")
    print(f"  HMIS has no district column and no bed counts — "
          f"see the comment in schema.sql")

    if args.dry_run:
        print("Dry run: nothing was loaded.")
        return

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit("ERROR: set DATABASE_URL first, e.g.\n"
                 "  set DATABASE_URL=postgresql://epidemic:YOUR_PASSWORD"
                 "@localhost:5432/epidemic_tracker")

    # psycopg2 is only needed for a real load, not for --dry-run.
    import psycopg2
    from psycopg2.extras import execute_values

    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            # Empty both tables first (see the note at the top of this file).
            cur.execute("TRUNCATE cases_weekly, hospitals RESTART IDENTITY CASCADE;")
            execute_values(cur,
                "INSERT INTO cases_weekly "
                "(date, year, week, state_ut, district, latitude, longitude, "
                " disease, cases, deaths, preci, lai, temp) VALUES %s",
                cases_rows, page_size=1000)
            execute_values(cur,
                "INSERT INTO hospitals "
                "(state, district, parameter, type, month_date, value) VALUES %s",
                hospital_rows, page_size=1000)
        conn.commit()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*), SUM(cases) FROM cases_weekly;")
            n_cases, sum_cases = cur.fetchone()
            cur.execute("SELECT COUNT(*) FROM cases_weekly "
                        "WHERE state_ut = 'Maharashtra' AND disease = 'Dengue';")
            (n_maha,) = cur.fetchone()
            cur.execute("SELECT COUNT(*) FROM hospitals;")
            (n_hosp,) = cur.fetchone()
        print(f"Loaded into database: cases_weekly {n_cases:,} rows, "
              f"{sum_cases:,} total cases")
        print(f"  Maharashtra dengue rows in database: {n_maha:,}")
        print(f"  hospitals rows in database: {n_hosp:,}")
        if n_cases != len(cases_rows) or n_hosp != len(hospital_rows):
            print("WARNING: loaded counts do not match the file counts. "
                  "Check the output above.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
