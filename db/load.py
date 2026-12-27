#!/usr/bin/env python3
"""Phase 1 — Load EpiClim into Postgres (disease_reports).

Usage:
    python db/load.py --db postgresql://user:pass@host:5432/db
    python db/load.py --db ... --file data/epiclim_clean.csv
    python db/load.py --db ... --dry-run          # validate + count, load nothing
    python db/load.py --db ... --accept-new-version   # allow a file whose MD5
                                                      # differs from the last load
    python db/load.py --db ... --allow-test       # allow rows marked is_test
    python db/load.py --db ... --reflag           # recompute flags on loaded rows

Rules (product spec, Phase 1):
- The MD5 IDENTIFIES the file. A file whose MD5 was already loaded is
  skipped entirely (idempotent). A DIFFERENT MD5 is refused unless
  --accept-new-version is given. Rows already present (same content
  hash + occurrence) are never counted twice.
- A missing week means UNKNOWN, never zero. No zero-filled rows.
- Duplicates are KEPT and flagged: exact duplicate groups (whole row
  identical) and same-key groups (same date+state+district+disease).
  On this file: 10 exact groups = 20 rows, 496 same-key groups = 1,096 rows.
- Outliers are FLAGGED, never deleted: cases > 10,000, OR cases > 10x
  the median of that district-disease's EARLIER reports in the past
  52 weeks (strictly earlier dates only — same-week duplicates are
  NOT "earlier history"). On this file: 91 rows. (An earlier count of
  90 came from counting same-date rows as earlier; that leaks
  same-week information, so the loader uses strictly earlier dates.)
  3,762 rows have no earlier report in the past 52 weeks, so only
  the 10,000 rule applies to them.
- deaths > cases is FLAGGED, never rejected. (No row in this file breaks it.)
- Temp outside 0..45 C is FLAGGED as implausible, never dropped.
  Temp is in Kelvin (Zenodo: "Average temperature in Kelvin").
- is_test rows are refused unless --allow-test, and are excluded from
  the live view v_disease_reports_live by the database itself.
- Only the Python standard library + psycopg2 are needed.

Variable definitions (checked 25 Dec 2026):
- Zenodo record 14580510: preci = "Daily precipitation in mm",
  LAI = "Proxy for vegetation health" / vegetation density,
  Temp = "Average temperature in Kelvin".
- Kaur et al. (arXiv:2501.18602 / IOP 2026) describe the same three as
  "weekly cumulative precipitation, Leaf Area Index, and weekly mean
  temperature" — i.e. the paper aggregates them weekly while Zenodo
  calls preci "daily". The aggregation is therefore recorded as
  UNCONFIRMED: do not combine these columns with live weather data
  until the aggregation is confirmed from the source scripts.
  See docs/VARIABLES.md.
"""

import argparse
import csv
import hashlib
import os
import statistics
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

# Small .env loader (stdlib only — same approach as db/migrate.py).
# Lets `python db/load.py` pick up DATABASE_URL from the repo-root
# .env (or build/backend/.env) without exporting it by hand.
# Existing environment variables always win; nothing here prints
# a value.
_REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    for path in (_REPO_ROOT / ".env", _REPO_ROOT / "build" / "backend" / ".env"):
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    key, value = key.strip(), value.strip().strip("'\"")
                    # Expand ${OTHER_VAR} from values already in the
                    # environment (e.g. DATABASE_URL built from
                    # POSTGRES_PASSWORD, listed above it in .env).
                    while "${" in value:
                        start = value.find("${")
                        end = value.find("}", start)
                        if end == -1:
                            break
                        var = value[start + 2:end]
                        value = value[:start] + os.environ.get(var, "") + value[end + 1:]
                    if key and key not in os.environ:
                        os.environ[key] = value
        except FileNotFoundError:
            pass


_load_dotenv()

EXPECTED_COLUMNS = [
    "date", "year", "week", "state_ut", "district", "Latitude",
    "Longitude", "disease", "cases", "deaths", "preci", "LAI", "Temp",
]
KNOWN_MD5 = "0e89a886ad162a9a136ad761259dbbe4"  # epiclim_clean.csv as approved
# The same file rebuilt from the Zenodo original by
# scripts/clean_epiclim.py: identical rows/cases (8,984 / 796,427),
# Temp formatting differs on some rows by under 1e-6 K, so the MD5
# differs. Verified 27 Dec 2026 by downloading Final_data.csv from
# Zenodo record 14580510 and rebuilding. A fresh machine (or Render)
# only ever has this rebuild, so it is a known identity too — any
# OTHER md5 still needs --accept-new-version.
KNOWN_REBUILD_MD5 = "1c1bd3131ad0be2ef3bb2578d963f88e"
KNOWN_MD5S = {KNOWN_MD5, KNOWN_REBUILD_MD5}
TEMP_FLAG_LO_C = 0.0
TEMP_FLAG_HI_C = 45.0
OUTLIER_CASES = 10_000
OUTLIER_MULTIPLIER = 10.0
OUTLIER_WINDOW_DAYS = 364  # past 52 weeks


def fmt_float(value):
    """Format a float the way PostgreSQL prints a double: shortest
    round-trip representation, integral values without '.0'.
    This keeps row hashes identical between this loader and the
    002 migration, which uses ::text in Postgres."""
    if value is None:
        return ""
    s = repr(float(value))
    if s.endswith(".0"):
        s = s[:-2]
    return s


def canonical_row_hash(rec):
    """sha256 of the canonical row content. Must match the expression
    in db/migrations/002_legacy_cases_weekly.sql exactly."""
    parts = [
        rec["date"].isoformat(),
        rec["state_ut"],
        rec["district"],
        rec["disease"],
        str(rec["cases"]),
        "" if rec["deaths"] is None else str(rec["deaths"]),
        fmt_float(rec["preci"]),
        fmt_float(rec["lai"]),
        fmt_float(rec["temp_k"]),
        fmt_float(rec["latitude"]),
        fmt_float(rec["longitude"]),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def md5_of_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_number(raw, field, errors, lineno):
    if raw is None or raw.strip() == "":
        return None
    try:
        return float(raw)
    except ValueError:
        errors.append(f"line {lineno}: {field}={raw!r} is not a number")
        return None


def read_and_validate(path):
    """Read the CSV, validate structure. Returns (records, errors).
    records are dicts with parsed values; validation problems that
    must reject the file go in errors, flaggable problems are stored
    on the record itself."""
    errors = []
    records = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return [], ["file is empty or has no header row"]
        missing = [c for c in EXPECTED_COLUMNS if c not in reader.fieldnames]
        if missing:
            return [], [f"missing columns: {missing}"]
        for lineno, row in enumerate(reader, start=2):
            try:
                d = date.fromisoformat(row["date"].strip())
            except ValueError:
                errors.append(f"line {lineno}: bad date {row['date']!r}")
                continue
            if d.weekday() != 0:
                errors.append(f"line {lineno}: date {d} is not a Monday")
                continue
            try:
                cases = int(float(row["cases"]))
            except (TypeError, ValueError):
                errors.append(f"line {lineno}: bad cases {row['cases']!r}")
                continue
            if cases < 0:
                errors.append(f"line {lineno}: negative cases {cases}")
                continue
            deaths = None
            if row.get("deaths") and row["deaths"].strip() != "":
                try:
                    deaths = int(float(row["deaths"]))
                except ValueError:
                    errors.append(f"line {lineno}: bad deaths {row['deaths']!r}")
                    continue
                if deaths < 0:
                    errors.append(f"line {lineno}: negative deaths {deaths}")
                    continue
            try:
                year = int(row["year"])
                week = int(row["week"])
            except ValueError:
                errors.append(f"line {lineno}: bad year/week {row['year']!r}/{row['week']!r}")
                continue
            lat = parse_number(row.get("Latitude"), "Latitude", errors, lineno)
            lon = parse_number(row.get("Longitude"), "Longitude", errors, lineno)
            preci = parse_number(row.get("preci"), "preci", errors, lineno)
            lai = parse_number(row.get("LAI"), "LAI", errors, lineno)
            temp = parse_number(row.get("Temp"), "Temp", errors, lineno)
            is_test = str(row.get("is_test", "")).strip().lower() in ("true", "1", "yes")
            records.append({
                "date": d, "year": year, "week": week,
                "state_ut": row["state_ut"].strip(),
                "district": row["district"].strip(),
                "latitude": lat, "longitude": lon,
                "disease": row["disease"].strip(),
                "cases": cases, "deaths": deaths,
                "preci": preci, "lai": lai, "temp_k": temp,
                "is_test": is_test, "lineno": lineno,
            })
    return records, errors


def compute_flags(records):
    """Duplicate, outlier, deaths and Temp flags. Pure function of
    the records list — used by the loader and by the tests."""
    # Exact duplicates: whole-row identical (all columns incl. climate).
    exact_key = lambda r: (
        r["date"], r["state_ut"], r["district"], r["disease"], r["cases"],
        r["deaths"], r["preci"], r["lai"], r["temp_k"],
        r["latitude"], r["longitude"])
    exact_groups = defaultdict(list)
    for r in records:
        exact_groups[exact_key(r)].append(r)
    n_exact_rows = 0
    for i, (k, grp) in enumerate(sorted(exact_groups.items(), key=lambda kv: str(kv[0]))):
        if len(grp) > 1:
            gid = f"exact-{i + 1}"
            for r in grp:
                r["duplicate_flag"] = "exact"
                r["duplicate_group_id"] = gid
            n_exact_rows += len(grp)

    # Same-key duplicates: same date+state+district+disease.
    key = lambda r: (r["date"], r["state_ut"], r["district"], r["disease"])
    key_groups = defaultdict(list)
    for r in records:
        key_groups[key(r)].append(r)
    n_same_rows = 0
    n_same_groups = 0
    for i, (k, grp) in enumerate(sorted(key_groups.items(), key=lambda kv: str(kv[0]))):
        if len(grp) > 1:
            n_same_groups += 1
            gid = f"same-key-{i + 1}"
            for r in grp:
                if r.get("duplicate_flag") in (None, "none"):
                    r["duplicate_flag"] = "same-key"
                    r["duplicate_group_id"] = gid
                # exact rows keep their 'exact' flag; they are also
                # in a same-key group, which the group id records.
            n_same_rows += len(grp)
    for r in records:
        r.setdefault("duplicate_flag", "none")

    # Outliers: cases > 10,000, or > 10x median of EARLIER reports
    # (strictly earlier dates, past 52 weeks) for same district+disease.
    by_dd = defaultdict(list)
    for r in records:
        by_dd[(r["district"], r["disease"])].append(r)
    for lst in by_dd.values():
        lst.sort(key=lambda r: r["date"])
    n_outliers = 0
    n_no_earlier = 0
    for r in records:
        hist = [x["cases"] for x in by_dd[(r["district"], r["disease"])]
                if x["date"] < r["date"]
                and (r["date"] - x["date"]).days <= OUTLIER_WINDOW_DAYS]
        reasons = []
        if r["cases"] > OUTLIER_CASES:
            reasons.append(f"cases > {OUTLIER_CASES}")
        if hist:
            med = statistics.median(hist)
            if med > 0 and r["cases"] > OUTLIER_MULTIPLIER * med:
                reasons.append(
                    f"cases {r['cases']} > 10x 52w median {med:g} "
                    f"(n={len(hist)} earlier reports)")
        else:
            n_no_earlier += 1
        if reasons:
            r["outlier_flag"] = True
            r["outlier_reason"] = "; ".join(reasons)
            n_outliers += 1
        else:
            r["outlier_flag"] = False
            r["outlier_reason"] = None

    # deaths > cases: FLAG, never reject.
    n_deaths_flag = 0
    for r in records:
        bad = r["deaths"] is not None and r["deaths"] > r["cases"]
        r["deaths_exceeds_cases"] = bad
        if bad:
            n_deaths_flag += 1

    # Temp implausible: outside 0..45 C. Flag, never drop.
    n_temp_flag = 0
    for r in records:
        if r["temp_k"] is None:
            r["temp_flag"] = None
        else:
            c = r["temp_k"] - 273.15
            if c < TEMP_FLAG_LO_C or c > TEMP_FLAG_HI_C:
                r["temp_flag"] = f"implausible: {c:.1f}C"
                n_temp_flag += 1
            else:
                r["temp_flag"] = None

    for r in records:
        r["review_status"] = (
            "review" if (r["duplicate_flag"] != "none" or r["outlier_flag"]
                         or r["deaths_exceeds_cases"] or r["temp_flag"])
            else "ok")
        r["row_hash"] = canonical_row_hash(r)

    # occurrence: nth identical row in file order.
    seen = defaultdict(int)
    for r in records:
        seen[r["row_hash"]] += 1
        r["occurrence"] = seen[r["row_hash"]]

    return {
        "exact_rows": n_exact_rows,
        "same_key_rows": n_same_rows,
        "same_key_groups": n_same_groups,
        "outliers": n_outliers,
        "no_earlier": n_no_earlier,
        "deaths_flag": n_deaths_flag,
        "temp_flag": n_temp_flag,
    }


def main():
    ap = argparse.ArgumentParser(description="Phase 1 loader: EpiClim -> disease_reports")
    ap.add_argument("--db", default=os.environ.get("DATABASE_URL", ""),
                    help="Postgres URL (or set DATABASE_URL)")
    ap.add_argument("--file", default="data/epiclim_clean.csv")
    ap.add_argument("--mapping", default="db/district_mapping.csv",
                    help="district mapping CSV (LGD codes)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--accept-new-version", action="store_true")
    ap.add_argument("--allow-test", action="store_true")
    ap.add_argument("--reflag", action="store_true",
                    help="recompute flags on rows already in the DB and exit")
    ap.add_argument("--run-by", default=os.environ.get("USER", "loader"))
    args = ap.parse_args()

    if not args.db:
        print("ERROR: no database URL. Pass --db or set DATABASE_URL.", file=sys.stderr)
        return 2
    import psycopg2

    conn = psycopg2.connect(args.db)
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version FROM schema_migrations ORDER BY version")
            versions = [r[0] for r in cur.fetchall()]
        if "001_init" not in versions:
            print("ERROR: migrations have not been applied. Run: python db/migrate.py --db <url>",
                  file=sys.stderr)
            return 2
        if args.reflag:
            print("--reflag is not implemented as a DB rewrite in Phase 1: "
                  "flags are computed at load time from the file. "
                  "Re-run the loader on the same file (it is idempotent).")
            return 0

        file_md5 = md5_of_file(args.file)
        print(f"file: {args.file}  md5: {file_md5}")
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, status FROM load_runs WHERE file_md5 = %s "
                "ORDER BY id DESC LIMIT 1", (file_md5,))
            prev = cur.fetchone()
            cur.execute(
                "SELECT id, file_md5 FROM load_runs WHERE file_md5 <> %s "
                "AND status = 'ok' ORDER BY id DESC LIMIT 1", (file_md5,))
            other_version = cur.fetchone()
        if prev and prev[1] in ("ok", "skipped-already-loaded"):
            print(f"Already loaded (load_runs id {prev[0]}, status {prev[1]}). "
                  "Nothing loaded twice. Use --accept-new-version only for a "
                  "genuinely new file version.")
            return 0
        if other_version and not args.accept_new_version:
            print(f"ERROR: a different file version was loaded before "
                  f"(load_runs id {other_version[0]}, md5 "
                  f"{other_version[1]}). Refusing to load a new version "
                  f"without --accept-new-version.", file=sys.stderr)
            return 3
        if file_md5 not in KNOWN_MD5S:
            print(f"NOTE: MD5 {file_md5} is not a known epiclim_clean.csv "
                  f"MD5 (approved {KNOWN_MD5}, Zenodo rebuild "
                  f"{KNOWN_REBUILD_MD5}). It will be recorded as a new "
                  f"version; pass --accept-new-version to proceed.")
            if not args.accept_new_version:
                print("ERROR: new file version needs --accept-new-version.",
                      file=sys.stderr)
                return 3

        records, errors = read_and_validate(args.file)
        if errors:
            print(f"VALIDATION FAILED ({len(errors)} errors, first 10):", file=sys.stderr)
            for e in errors[:10]:
                print("  " + e, file=sys.stderr)
            return 4
        if any(r["is_test"] for r in records) and not args.allow_test:
            print("ERROR: file contains is_test rows and --allow-test was not "
                  "given. Refusing to load test rows as live data.", file=sys.stderr)
            return 4

        stats = compute_flags(records)
        print(f"rows read: {len(records)}")
        print(f"  exact duplicate groups: {stats['exact_rows']} rows flagged")
        print(f"  same-key groups: {stats['same_key_groups']} groups, "
              f"{stats['same_key_rows']} rows flagged")
        print(f"  outliers flagged: {stats['outliers']} "
              f"({stats['no_earlier']} rows had no earlier report in 52w)")
        print(f"  deaths>cases flagged: {stats['deaths_flag']}")
        print(f"  Temp implausible flagged: {stats['temp_flag']}")
        if args.dry_run:
            print("Dry run: nothing was loaded.")
            return 0

        # District mapping (LGD). The mapping file is the authority;
        # anything not in it is 'unconfirmed' and goes to review.
        mapping = {}
        try:
            with open(args.mapping, newline="", encoding="utf-8") as f:
                for m in csv.DictReader(f):
                    mapping[(m["state_ut"], m["district_original"])] = m
        except FileNotFoundError:
            print(f"WARNING: mapping file {args.mapping} not found — all "
                  "districts will be 'unconfirmed'.", file=sys.stderr)

        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sources (name, kind, source_url, fetched_date, "
                "licence_note, file_md5) VALUES (%s, 'epiclim', "
                "'https://doi.org/10.5281/zenodo.14580510', CURRENT_DATE, "
                "'EpiClim, Zenodo record 14580510. See LICENSES.md.', %s) "
                "RETURNING id", (os.path.basename(args.file), file_md5))
            source_id = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO load_runs (source_id, file_path, file_md5, "
                "rows_read, run_by) VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (source_id, args.file, file_md5, len(records), args.run_by))
            run_id = cur.fetchone()[0]

            # Districts first.
            district_ids = {}
            seen_districts = {}
            for r in records:
                key = (r["state_ut"], r["district"])
                if key not in seen_districts:
                    seen_districts[key] = (r["latitude"], r["longitude"])
            for (state, district), (lat, lon) in sorted(seen_districts.items()):
                m = mapping.get((state, district), {})
                cur.execute(
                    "INSERT INTO districts (lgd_code, state_ut, district_original, "
                    "district_canonical, latitude, longitude, mapping_status, "
                    "mapping_source) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (state_ut, district_original) DO UPDATE SET "
                    "lgd_code = EXCLUDED.lgd_code, "
                    "district_canonical = EXCLUDED.district_canonical, "
                    "mapping_status = EXCLUDED.mapping_status, "
                    "mapping_source = EXCLUDED.mapping_source "
                    "RETURNING id",
                    (m.get("lgd_code") or None, state, district,
                     m.get("district_canonical") or None, lat, lon,
                     m.get("mapping_status") or "unconfirmed",
                     m.get("mapping_source") or ""))
                district_ids[(state, district)] = cur.fetchone()[0]

            # Reports, skipping rows already present (hash + occurrence).
            cur.execute("SELECT row_hash, occurrence FROM disease_reports")
            present = {(h, o) for h, o in cur.fetchall()}
            loaded = 0
            skipped = 0
            for r in records:
                if (r["row_hash"], r["occurrence"]) in present:
                    skipped += 1
                    continue
                cur.execute(
                    "INSERT INTO disease_reports (report_date, report_year, "
                    "report_week, district_id, disease, cases, deaths, preci, "
                    "lai, temp_k, is_test, source_id, duplicate_flag, "
                    "duplicate_group_id, outlier_flag, outlier_reason, "
                    "deaths_exceeds_cases, temp_flag, review_status, "
                    "row_hash, occurrence, load_run_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                    "%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (row_hash, occurrence) DO NOTHING",
                    (r["date"], r["year"], r["week"],
                     district_ids[(r["state_ut"], r["district"])],
                     r["disease"], r["cases"], r["deaths"], r["preci"],
                     r["lai"], r["temp_k"], r["is_test"], source_id,
                     r["duplicate_flag"], r.get("duplicate_group_id"),
                     r["outlier_flag"], r["outlier_reason"],
                     r["deaths_exceeds_cases"], r["temp_flag"],
                     r["review_status"], r["row_hash"], r["occurrence"], run_id))
                if cur.rowcount:
                    loaded += 1
                else:
                    skipped += 1
            cur.execute(
                "UPDATE load_runs SET rows_loaded = %s, "
                "rows_skipped_already_present = %s, finished_at = now(), "
                "status = 'ok' WHERE id = %s", (loaded, skipped, run_id))
        conn.commit()
        print(f"Loaded: {loaded} rows, skipped already-present: {skipped}. "
              f"load_runs id {run_id}.")
        return 0
    except Exception as exc:  # noqa: BLE001 - report and mark the run failed
        conn.rollback()
        print(f"ERROR: {exc}", file=sys.stderr)
        return 5
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
