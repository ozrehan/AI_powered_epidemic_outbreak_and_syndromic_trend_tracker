"""Limit 1 — live data / IDSP feed: what exists, and the honest updater.

STATUS (checked 25 December 2026): there is NO public, machine-readable,
live (weekly, district-level, all-cases) feed for India that this project
can plug into. This module does NOT pretend otherwise. It is a documented
"bring your weekly IHIP export" workflow built on the existing
POST /ingest endpoint, plus a fetcher/stager for the one real public
source that can be verified (the NCDC weekly outbreak report PDF).

What actually exists (see docs/LIVE-DATA.md for the full table + URLs):

1. NCDC / IDSP weekly outbreak reports — PUBLIC PDFs, weekly.
   Example (verified 25 Dec 2026):
   https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/2026/week37_1794379575.pdf
   Week 37, 2026 (7-13 Sep 2026): 16 States/UTs submitted a report,
   outbreak IDs 1492-1537 = 44 current-week + 2 late-reported events.
   BUT: these are outbreak EVENTS only (one row per investigated
   outbreak, with cases/deaths for that event). They are NOT a weekly
   district case series — most districts, most weeks and most routine
   cases never appear — so they CANNOT be fed into POST /ingest as
   weekly cases. Feeding them in would invent a case series and
   corrupt the forecast. They are staged here for human review and
   for cross-checking alerts only (see staging/ and
   parse_ncdc_staging_csv()).
   Also: the PDF file names carry an unpredictable numeric suffix
   (week37_1794379575.pdf), so next week's URL CANNOT be constructed
   — a human must find it on the NCDC site each week.

2. IHIP (Integrated Health Information Platform) — the REAL live feed,
   but NOT public. https://ihip.mohfw.gov.in/idsp — login only, no
   self-registration; user IDs are issued through the District
   Surveillance Officer / State Surveillance Officer. No public CSV
   export and no public API were found (checked 25 Dec 2026). A health
   authority with IHIP access exports its weekly data and uploads it
   here through POST /ingest — that is the live-data path for this
   project, and it needs a human with IHIP access, not a scraper.

3. NCVBDC (ex-NVBDCP) dengue table — PUBLIC web page, but state-level
   ANNUAL totals only, and it lags badly:
   https://ncvbdc.mohfw.gov.in/index4.php?lang=1&level=0&linkid=431&lid=3715
   On 25 Dec 2026 it still read "Provisional till 28th Feb. 2026":
   India 6,927 cases / 10 deaths in 2026; Maharashtra 786 / 0;
   Telangana 230 / 0; Tamil Nadu 2,873 / 1. No districts, no weeks,
   no months. It CANNOT feed a weekly district forecast. The WHO
   South-East Asia bulletin is more current (Oct 2026: 33,864 cases in
   October, 1,04,004 cumulative to October vs 91,015 in the same
   period of 2025; November figures not yet public as of the 17 Dec
   2026 bulletin) — but again national + monthly only.

4. WHO Disease Outbreak News — event alerts only (e.g. DON634, Nipah
   in Telangana, Dec 2026). No case series.

What does NOT exist (stated plainly, so nobody builds on a rumour):
  * No public IHIP CSV export, API, or open-data portal.
  * No public weekly district-level dengue (or any disease) case
    series for 2023-2026. The project's data still ends 16 May 2022.
  * No public live bed-availability feed (already recorded in
    docs/BED-SOURCES.md).

IHIP weekly export format
--------------------------
The export a health authority supplies must use EXACTLY the columns
of data/epiclim_clean.csv, so POST /ingest accepts it unchanged:

    date,year,week,state_ut,district,Latitude,Longitude,disease,
    cases,deaths,preci,LAI,Temp

Required by POST /ingest (see ingest.py): date, state_ut, district,
disease, cases, deaths, preci, LAI, Temp. year, week, Latitude and
Longitude are accepted and kept but not required. Rules per row:
date must be a Monday and not in the future; cases a whole number
>= 0; deaths / preci / LAI / Temp numbers >= 0 when present (empty
deaths is allowed); state_ut, district and disease non-empty.
Weather columns (preci, LAI, Temp) may be left empty when the IHIP
export does not carry them — the forecast uses cases only — but
they must be present as columns.

The template is build/backend/ihp_weekly_template.csv (note the
file name keeps the project's existing "ihp" spelling): header +
2 rows labelled TEST EXAMPLE ONLY. Do NOT upload it as real data.

Use (no new dependencies — standard library only):
    python data_updater.py --template
        # write / refresh ihp_weekly_template.csv
    python data_updater.py --fetch <ncdc-weekly-pdf-url>
        # download one NCDC weekly PDF into staging/ and write a
        # metadata sidecar (.md). It does NOT parse the PDF into
        # cases: PDF text extraction is unreliable (see docstring
        # above) and outbreak events are not weekly case counts.
        # A human transcribes verified rows into
        # staging/live_source_YYYY-MM-DD.csv (see
        # parse_ncdc_staging_csv) and reviews them before any
        # alert cross-check.
    python data_updater.py --check
        # print the live-feed status summary (no network needed).

Nothing here invents 2023-2026 district cases. Nothing here sends
email or SMS. Nothing here edits data/epiclim_clean.csv.
"""

import argparse
import csv
import hashlib
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
STAGING_DIR = BACKEND_DIR / "staging"
TEMPLATE_PATH = BACKEND_DIR / "ihp_weekly_template.csv"

# Exact columns of data/epiclim_clean.csv (header order preserved).
# The last column, source_note, is an EXTRA column: ingest.py accepts
# and keeps extra columns, and it is how the template rows are
# labelled TEST. Real IHIP exports do not need it.
IHIP_EXPORT_COLUMNS = [
    "date", "year", "week", "state_ut", "district", "Latitude",
    "Longitude", "disease", "cases", "deaths", "preci", "LAI", "Temp",
    "source_note",
]

# Columns POST /ingest requires (see ingest.py REQUIRED_COLUMNS).
IHIP_REQUIRED_COLUMNS = [
    "date", "state_ut", "district", "disease", "cases", "deaths",
    "preci", "LAI", "Temp",
]

# Staging CSV for manually transcribed NCDC weekly-report rows.
# These are outbreak EVENTS, not weekly case counts — never ingest.
NCDC_STAGING_COLUMNS = [
    "source_url", "fetched_date", "week_number", "year",
    "week_start", "week_end", "outbreak_id", "state_ut", "district",
    "disease", "cases", "deaths", "date_of_outbreak_start",
    "date_reported", "current_status", "notes",
]

LIVE_FEED_STATUS = (
    "LIVE FEED STATUS (checked 2026-12-25): NO public machine-readable "
    "live weekly district-level feed exists for India. IHIP is the real "
    "live system but is login-only with no public export/API. NCDC weekly "
    "outbreak reports are public PDFs of outbreak EVENTS only. NCVBDC "
    "publishes state-level ANNUAL dengue totals only (provisional till "
    "28 Feb 2026 on 2026-12-25). WHO bulletins are national/monthly. "
    "Live data enters this project ONLY as a weekly IHIP export uploaded "
    "through POST /ingest by a health authority with IHIP access. "
    "Project data still ends 16 May 2022 without such an export."
)


def build_ihp_template(path=TEMPLATE_PATH):
    """Write the IHIP weekly template: header + 2 TEST rows.

    Rows are Mondays, use the real column set, and are labelled TEST
    in the district name AND in source_note, so nobody mistakes them
    for real cases. Returns the path written.
    """
    rows = [
        {
            "date": "2026-12-21", "year": "2026", "week": "52",
            "state_ut": "Maharashtra", "district": "TEST-Example-Pune",
            "Latitude": "18.521", "Longitude": "73.854",
            "disease": "Dengue", "cases": "12", "deaths": "0",
            "preci": "0.028", "LAI": "12.0", "Temp": "308.5",
            "source_note": "TEST EXAMPLE ONLY — do not ingest as real data",
        },
        {
            "date": "2026-12-21", "year": "2026", "week": "52",
            "state_ut": "Maharashtra", "district": "TEST-Example-Nagpur",
            "Latitude": "21.15", "Longitude": "79.09",
            "disease": "Dengue", "cases": "7", "deaths": "0",
            "preci": "0.045", "LAI": "15.0", "Temp": "305.2",
            "source_note": "TEST EXAMPLE ONLY — do not ingest as real data",
        },
    ]
    path = Path(path)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=IHIP_EXPORT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def fetch_ncdc_weekly_report(url, dest_dir=STAGING_DIR, today=None):
    """Download one NCDC weekly outbreak PDF; do NOT parse it to cases.

    Saves staging/ncdc_weekly_<YYYY-MM-DD>.pdf plus a metadata .md
    sidecar (source URL, date fetched, SHA-256, byte size, and the
    warning that outbreak events are not weekly case counts).
    Returns (pdf_path, sidecar_path). Raises ValueError on a bad URL
    and URLError on a failed download — the caller reports the failure
    instead of inventing rows.
    """
    if today is None:
        today = date.today()
    if not url.startswith("https://ncdc.mohfw.gov.in/"):
        raise ValueError(
            "Refusing to fetch: expected an ncdc.mohfw.gov.in URL, got: "
            + url
        )
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = dest_dir / f"ncdc_weekly_{today.isoformat()}.pdf"
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read()
    pdf_path.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    sidecar = dest_dir / f"ncdc_weekly_{today.isoformat()}.md"
    sidecar.write_text(
        "# NCDC weekly outbreak report — staged PDF\n\n"
        f"- Source URL: {url}\n"
        f"- Date fetched: {today.isoformat()}\n"
        f"- File: {pdf_path.name} ({len(data):,} bytes, "
        f"SHA-256 {digest})\n"
        "- Format: PDF (NCDC weekly outbreak report, IDSP).\n"
        "- WARNING: this PDF lists outbreak EVENTS only (one row per "
        "investigated outbreak). It is NOT a weekly district case "
        "series and must NOT be fed into POST /ingest as weekly "
        "cases. Verified rows transcribed by a human go in "
        "staging/live_source_YYYY-MM-DD.csv (see "
        "parse_ncdc_staging_csv); untranscribed rows are NOT data.\n",
        encoding="utf-8",
    )
    return pdf_path, sidecar


def parse_ncdc_staging_csv(path):
    """Validate a hand-transcribed NCDC staging CSV.

    Returns (rows, problems): rows is a list of dicts with the
    NCDC_STAGING_COLUMNS, problems a list of human-readable issues
    (empty when the file is clean). A row is a problem, not data,
    when: a required staging column is missing, cases/deaths are
    not whole numbers >= 0, or week_start is not a Monday. The
    function never fills in missing values and never guesses.
    """
    path = Path(path)
    problems = []
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in NCDC_STAGING_COLUMNS
                   if c not in (reader.fieldnames or [])]
        if missing:
            return [], [f"Missing staging column(s): {', '.join(missing)}"]
        rows = list(reader)
    for i, row in enumerate(rows, start=1):
        for col in ("cases", "deaths"):
            text = (row.get(col) or "").strip()
            try:
                value = int(text)
                if value < 0:
                    problems.append(f"row {i}: {col} is negative ({text})")
            except ValueError:
                problems.append(f"row {i}: {col} '{text}' is not a whole number")
        week_start = (row.get("week_start") or "").strip()
        try:
            parsed = date.fromisoformat(week_start)
            if parsed.weekday() != 0:
                problems.append(
                    f"row {i}: week_start {week_start} is a "
                    f"{parsed.strftime('%A')}, not a Monday"
                )
        except ValueError:
            problems.append(f"row {i}: week_start '{week_start}' is not a date")
        if not (row.get("outbreak_id") or "").strip():
            problems.append(f"row {i}: outbreak_id is empty")
        if not (row.get("source_url") or "").strip():
            problems.append(f"row {i}: source_url is empty")
    return rows, problems


def check_status():
    """Print the live-feed status summary. No network access."""
    return LIVE_FEED_STATUS


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Live-data helper: IHIP template + NCDC report stager. "
                    "There is no public live feed — see module docstring.")
    parser.add_argument("--template", action="store_true",
                        help="Write ihp_weekly_template.csv")
    parser.add_argument("--fetch", metavar="URL",
                        help="Download one NCDC weekly PDF into staging/")
    parser.add_argument("--check", action="store_true",
                        help="Print the live-feed status (no network)")
    args = parser.parse_args(argv)
    if args.template:
        path = build_ihp_template()
        print(f"Wrote {path} (header + 2 TEST rows — do not ingest as real data)")
    if args.fetch:
        pdf_path, sidecar = fetch_ncdc_weekly_report(args.fetch)
        print(f"Saved {pdf_path}")
        print(f"Saved {sidecar}")
        print("NOTE: PDF staged only — outbreak events are not weekly "
              "case counts. Transcribe verified rows by hand into "
              "staging/live_source_YYYY-MM-DD.csv.")
    if args.check or not (args.template or args.fetch):
        print(check_status())
    return 0


if __name__ == "__main__":
    sys.exit(main())
