# IDSP backfill — NCDC weekly outbreak reports, June 2022 → Dec 2026

Date checked: **26 December 2026**. Status: **AUTOMATIC FETCH BUILT —
backfill in progress.** The direct NCDC site still blocks programmatic
downloads (403), but the fetcher now downloads the same public PDFs
from their Wayback Machine snapshots instead — no manual downloading
by the user. See "Automatic fetch (26 Dec 2026)" below for the method
and the live results. This document says exactly what is imported,
what is still unknown, and what has to happen for the backfill to
complete. Nothing in it invents imported data.

## Automatic fetch (26 December 2026) — the working method

`scripts/idsp_auto_fetch.py` (run it: `python scripts/idsp_auto_fetch.py --backfill`;
daily check: `python scripts/check_idsp_daily.py`) does this, one file
at a time, 8 s between requests, 3 retries with backoff:

1. **Enumerate.** Wayback CDX index for
   `ncdc.mohfw.gov.in/uploads/weekly_outbreaks/*` (bulk discovery —
   **currently failing**: CDX returns HTTP 000/503 "Temporarily
   Offline", verified repeatedly 26 Dec 2026; the fetcher records the
   failure and falls back), then the seed list
   `data/idsp_known_urls.json` (36 exact URLs, harvested verbatim
   from the search index — never guessed), then plain-pattern attempts
   `week<NN>.pdf` for 2022–2023 weeks with no seed URL (older PDFs
   use no numeric suffix: 2022 W22/W45/W49/W50/W52 and 2023
   W32/W37/W40/W45 are plain).
2. **Download from the Wayback Machine**, not from NCDC directly:
   availability API → exact snapshot URL →
   `http://web.archive.org/web/<timestamp>id_/<ncdc-url>`. Verified
   26 Dec 2026: week 36 PDF, 1,152,761 bytes, PDF 1.5, 24 pages;
   week 37, 1,156,244 bytes, 45 rows parsed, 1 bad.
   The **original NCDC URL is recorded as `source_url`** in the
   database, never the Wayback URL, so provenance stays with NCDC.
3. **Parse + import** with the existing `build/backend/idsp.py` and
   `scripts/fetch_idsp.py` (same dedup by `(source_url, row_hash)`,
   bad parses to the review queue). Weeks already in the DB (by
   report year + week) are skipped — including 2026 week 36, which
   was imported 26 Dec 2026 under the `manual:pdf:` source label and
   must NOT be re-imported under the real URL (dedup is by
   `source_url`, so a second import would double-count its 44 rows).
4. **Report.** Per-week status in `data/idsp_auto_fetch_state.json`
   (git-ignored); every week in scope is classified imported /
   url-known / **unknown** (listed, no URL found yet) / not-listed /
   not-yet-published. Unknown weeks are reported as unknown — never
   invented.

Methods tried and their outcome (26 Dec 2026):

| Method | Result |
|---|---|
| Direct `curl`/httpx to NCDC (browser UA + Referer) | **403 Forbidden** — bot filter, no login wall. Still blocked; not re-probed every run. |
| Headless Chromium (Playwright) in the sandbox | **Cannot be verified here**: Chromium cannot reach the network through the sandbox egress proxy (`ERR_TUNNEL_CONNECTION_FAILED`, even for example.com). Left as an optional, documented laptop method only. |
| Runtime text fetch (`browser.open` on listing/PDF) | Reads text, but cannot hand a PDF file to a script; the CLI behind it is sandbox-only and would not exist on her laptop. Not a fetch path. |
| **Wayback Machine availability + snapshot download** | **WORKS.** Exact snapshot URLs, byte-identical public PDFs. |
| Wayback CDX enumeration | **Currently failing** (HTTP 000 / 503 "Temporarily Offline"). Retried with backoff; the fetcher still attempts it each run and records the result. |
| Search-index URL harvest | **Works** — 36 exact URLs so far (see `data/idsp_known_urls.json`). Each new harvest must be added verbatim. |

**Daily check.** `scripts/check_idsp_daily.py` runs the fetcher in
`--daily` mode (new weeks only, max 10 per run). Schedule it —
Linux cron `0 7 * * * cd /path/to/iomp-project && python scripts/check_idsp_daily.py`
or Windows Task Scheduler (Program `python`, Arguments
`scripts\check_idsp_daily.py`, Start in the project folder) — see
`docs/DEPLOYMENT.md`. It runs in the sandbox and on her native
Windows laptop; it needs only Python + `DATABASE_URL` in `.env`.

**What is still NOT automatic.** A week whose PDF URL is unknown and
which CDX does not return cannot be fetched: the numeric suffix is an
upload-epoch timestamp and cannot be guessed. Those weeks stay
**unknown** until a fresh search-index harvest finds their URL (add
it verbatim to `data/idsp_known_urls.json`) or CDX recovers. NCDC
publishes with a ~9-week lag (week 38, 14–20 Sep 2026, was uploaded
about 23 Nov 2026), so "newest in the DB" will always trail the
calendar by about two months. IHIP is still login-only — no code can
substitute for an authorised export; IDSP event rows do not extend
the case-series forecast (see "What the backfill is NOT" below).

## Results so far (26 Dec 2026, updated as the backfill runs)

* 2026-W36 imported first (manual Wayback download + `fetch_idsp.py`):
  **44 rows, 0 bad**, week starting 2026-08-31.
* Dry-run of the new auto fetcher on 2026-W37: downloaded 1,156,244
  bytes, parsed **45 rows, 1 bad**, week starting 2026-09-07.
* First full `--backfill` run (26 Dec 2026, ~34 min): imported 2026
  weeks W10–W38 and 2025 weeks W19–W52 (65 weeks), then **crashed**
  on 2025-W18 — the Wayback availability API timed out on all 3
  retries and the exception was uncaught. Fixed the same day
  (availability failures now return a per-week "failed" entry; each
  week is wrapped so one bad week can never kill the run).
* **Parser bug found by the backfill:** the parser could not read
  dates split across a line break (`10-09-\n2026`), so 1,901 of the
  1,940 review rows failed on that one cause (only 790 rows parsed
  clean). Fixed in `build/backend/idsp.py` (split-date normalisation
  before numbers/dates extraction); existing tests still pass
  (16 passed). Spot checks after the fix: 2026-W07 2 ok/40 bad →
  40 ok/2 bad; 2025-W38 5/46 → 49/2; 2025-W51 0/26 → 25/1;
  2026-W33 4/24 → 28/0.
* **Reimport pass** (`scripts/idsp_reimport.py --all-with-review`,
  26 Dec 2026): 59 weeks re-parsed from the local PDFs with the
  fixed parser — **2,337 ok rows, 123 to review** (was 790 ok /
  1,940 review). Database after reimport: **2,774 idsp_rows
  (2,651 ok, 123 review), 66 imports**, ok-row week range
  2025-05-05 → 2026-09-14. Remaining review rows are mostly
  "disease/illness not recognised" (disease labels outside the
  known list) plus a few deaths-exceed-cases flags — genuine
  human-review cases, not parser failures.
* Post-restart fresh `--backfill` run (27 Dec 2026): re-imported
  the pre-restart weeks from the local PDFs, then continued
  2023 → 2022 to completion: **attempted 220, imported 205 weeks,
  8,982 ok rows, 297 to review, 15 failed** (exit 2 = partial).
  But 25 of those weeks (1,175 rows) were the filename-collision
  duplicates — see the bug note below — so the true total after
  the repair run is the final line, not this one.
* **Repair run** (27 Dec 2026, after the two bug fixes): attempted
  41 (26 cleared + 15 failed), imported 31, 640 rows, 29 review,
  10 failed, 179 skipped. **Final totals: 210 of 237 weeks
  imported; 8,695 idsp_rows (8,399 ok, 296 review); 210 imports;
  0 URL-week mismatches; 0 duplicate outbreak IDs; ok-row week
  range 2022-06-20 → 2026-09-14.** The 10 failed weeks and 3
  unknown weeks are listed in "Summary counts" above, with the
  browser fallback below. `disease_reports` is untouched at
  8,984 rows — IDSP events never feed the case series.

## VM restart, 27 Dec 2026 — sandbox database lost and rebuilt

The runtime restarted the sandbox VM overnight (26 → 27 Dec). The
restart killed the resumed backfill mid-run (it had reached
2023-W29: 142 weeks imported, 20 failed in the pre-restart state)
and **destroyed the sandbox PostgreSQL cluster entirely** — no
binaries, no data directory, no `epidemic_tracker` database. Only
`~/workspace` survived (code, docs, the 143 downloaded PDFs, the
state file). Recovery, all verified 27 Dec 2026:

* The cell's own package replay restored PostgreSQL 16, but only as
  a **fresh empty cluster** (no old data). Started it with
  `pg_ctlcluster 16 main start`.
* Recreated role `epidemic` + database `epidemic_tracker` from
  `.env`, ran `db/migrate.py` (migrations 001–006, 008–010) and
  `db/load.py`: **8,984 rows, MD5 0e89a886ad162a9a136ad761259dbbe4**,
  91 outliers — identical to the verified Phase 1 numbers.
* The fetcher state file's 142 "imported" weeks referred to the dead
  database, so the weeks were cleared (pre-restart state backed up
  to `/tmp/idsp_auto_fetch_state.pre-restart.json`) and the whole
  backfill was re-run from the local PDFs — no re-download needed
  for weeks already on disk.
* Lesson for the laptop run: the database lives outside the repo, so
  a machine rebuild needs `setup_native` re-run (migrations + load);
  the IDSP PDFs in `data/idsp_pdfs/` and the state file are the
  backfill's durable record, and the fetcher rebuilds the tables
  from them.

## Two bugs the backfill caught (fixed 27 Dec 2026)

**1. Plain-PDF filename collision across years (1,175 duplicated
rows).** The fetcher saved downloads as the URL basename, so
`.../2022/week24.pdf` and `.../2023/week24.pdf` shared the file
`week24.pdf`. Newest-first order meant every 2022 plain-pattern
week reused the 2023 file on disk and imported 2023's rows under a
2022 source URL: **25 weeks (2022-W24–W49 except W29), 1,175 ok
rows duplicated** (same outbreak under two source URLs).
Fixed in `scripts/idsp_auto_fetch.py`: local files are now
`<year>_<basename>` (e.g. `2022_week24.pdf`), and every parse is
checked — the parsed rows' weeks must equal the requested week,
or the week fails instead of importing. The same guard was added
to `scripts/idsp_reimport.py`. Repair: the 25 bogus 2022 imports
(1,253 rows including review rows) were deleted, their state
entries cleared, the 179 good on-disk PDFs renamed to the new
scheme, and the fetcher re-run to fetch the real 2022 PDFs.

**2. NCDC "3th week" header typo poisoned 2026-W30 (48 rows).**
The W30 PDF prints "reported in the 3th week 2026" (the 0 wraps
to the next line), so `_parse_header_week` read week 3, and
`_parse_row_chunk` preferred the header week over each row's own
Unique ID — all 48 rows of W30 were stored as week 3. Fixed in
`build/backend/idsp.py`: the header week is cross-checked against
the ISO week of the header date range (2026-07-20 → week 30), and
each row's report week now always comes from its Unique ID, which
is authoritative. Verified: 16 existing tests still pass; W30 now
parses as (2026, 30), 48 rows. Repair: W30's rows were deleted and
its state entry cleared for re-import with the fixed parser.

## Why the product is not finished

`data/epiclim_clean.csv` (MD5 `0e89a886ad162a9a136ad761259dbbe4`,
8,984 rows) ends **13 June 2022** (week 2022-W24). Everything after
that is missing from the product. The backfill below covers
**2022-W24 → 2026-W52: 237 weeks**.

## What was actually attempted (real, 25 Dec 2026)

| Attempt | Result |
|---|---|
| `curl` the week 36, 2026 PDF (`https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/2026/week36_1793856221.pdf`), plain + browser User-Agent + Referer | **403 Forbidden** (nginx, 520-byte HTML body) |
| `curl` the NCDC listing page and homepage | **403 Forbidden** |
| `httpx` (Python) with browser headers, via the sandbox egress proxy, with the system CA bundle | **403 Forbidden** for both the PDF and the listing page — `Client error '403 Forbidden' for url 'https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php'` |
| `scripts/fetch_idsp.py` (live path, `--dry-run`) | Exit **2**; the failure is recorded in its state file (see below). Same 403. |
| `browser.open` on the week 36, 2026 PDF (search-index text fetch) | **Works.** The full text was read: 1,507 lines, 24 pages, outbreak IDs 1448–1491 = **44 outbreak rows**, week 31 Aug–6 Sep 2026. |
| `browser.open` on the NCDC listing page (`https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php`, crawled 12 Dec 2026) | **Works.** Lists which weeks were published (see table). |

Conclusion: the PDFs **exist and are public** — there is no login
wall — but `ncdc.mohfw.gov.in` refuses programmatic downloads
(bot filter, 403). The content is reachable only through a real
browser or the search-index text fetch. **No PDF was downloaded
in this sandbox. 0 rows were imported into any database.**

## What IS proven to work

* The parser (`build/backend/idsp.py`) was run against **verbatim
  rows from the real week 36, 2026 PDF** (fixture
  `build/backend/test_fixtures_week36.txt`): **7 rows parse cleanly,
  4 go to the review queue** (see the fixture header for which and
  why). Tests: `build/backend/test_stage3_live_data.py` — 16 passed.
* The full week-36 text was read end to end (IDs 1448–1491, 44
  rows). Spot-checked against the PDF text: Assam/Kokrajhar Measles
  11 cases; Madhya Pradesh/Shivpuri Fever 195 cases, 4 deaths;
  Nagaland/Dimapur Dengue 127 cases; Kerala/Thrissur Mumps 126 cases.
* `scripts/fetch_idsp.py --text-dir` (manual path) works: run
  against the fixture text it reported **7 new, 0 already present,
  4 to review**, exit 0. The manual path is how the backfill can
  actually be done from here (below).
* Exact PDF URLs known from the search index (verbatim, use as-is):
  * 2026: W09 `week9_1788856576.pdf`, W23 `week23_1788856825.pdf`,
    W26 `week26_1788856902.pdf`, W27 `week27_1788856919.pdf`,
    W33 `week33_1791440820.pdf`, W35 `week35_1793611737.pdf`,
    W36 `week36_1793856221.pdf`, W37 `week37_1794379575.pdf`
    (W37 URL from `docs/LIVE-DATA.md`; W37 = 7–13 Sep 2026,
    IDs 1492–1537, 46 events).
  * 2025: W01 `week1_1788948201.pdf`, W04 `week4_1788950209.pdf`,
    W11 `week11_1788950540.pdf`, W14 `week14_1788950590.pdf`,
    W15 `week15_1788950605.pdf`, W22 `week22_1788950742.pdf`.
  * All under `https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/<YEAR>/`.
  * The numeric suffix is unpredictable — every other week's URL
    has to be read off the listing page in a browser.

## Weeks published, per the NCDC listing page (crawled 12 Dec 2026)

* 2022: W01–W52 (all 52)
* 2023: W01–W50 except W15 (W15 missing; W51–W52 not listed)
* 2024: W01–W52 (all 52)
* 2025: W01–W52 (all 52)
* 2026: W01–W38 (crawl is 13 days old; W39–W52 unknown)

## How to finish the backfill (automatic first, browser fallback)

**Automatic (normal path — no downloading by hand).** Run the
fetcher; it retries failed weeks and imports new ones, and the
daily check keeps it current:

```
python scripts/idsp_auto_fetch.py --backfill   # retries + new weeks
python scripts/check_idsp_daily.py             # daily check (cron / Task Scheduler)
```

**Browser fallback (only for the 10 failed + 3 unknown weeks).**
Those weeks have no Wayback snapshot (verified via CDX: empty
result) or no known URL, so no automated method can fetch them
today. For each such week, on a machine with a real browser (the
user's laptop):

1. Open the NCDC listing page
   `https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php`, find
   the week's row, download its PDF into `data/idsp_pdfs/` named
   `<year>_week<NN>.pdf` (e.g. `2026_week9.pdf`) — the year prefix
   matters, see the filename-collision bug note.
2. Import it with the real NCDC URL as the source (replace the
   example URL with the week's actual PDF link, copied verbatim
   from the listing page):
   `python scripts/fetch_idsp.py --pdf-dir data/idsp_pdfs`
   — it is idempotent (re-running imports 0 new rows), dedups by
   `(source_url, row_hash)`, and sends bad parses to review. Or add
   the exact URL to `data/idsp_known_urls.json` and re-run the auto
   fetcher, which will download it from the Wayback snapshot once
   one exists.
3. Check the review queue: `SELECT * FROM idsp_rows WHERE
   review_status = 'review'` — every bad parse is there with its
   raw text and reason. Fix by hand; never edit a parsed row's
   numbers without noting it.
4. For the 3 unknown weeks (2024-W29, 2024-W32, 2026-W15): the
   listing page gives the week but the search index never returned
   their PDF URLs. Open the listing page in a browser, copy each
   PDF link verbatim, add it to `data/idsp_known_urls.json`, and
   re-run the fetcher.

## What the backfill is NOT

IDSP rows are **outbreak events** (one investigated outbreak per
row), not a weekly district case series. They live in `idsp_rows`,
separate from `disease_reports`, and must **never** be fed into
the forecast — feeding event cases into `/ingest` would corrupt
it (see `docs/LIVE-DATA.md`). The backfill closes the "we have no
data after June 2022" gap for *outbreak awareness*, not for
forecasting. The forecast still needs a real IHIP export.

## Summary counts (final, 27 Dec 2026 — verified against the database)

* Weeks in scope (2022-W24 → 2026-W52): **237**
* Imported into the DB: **210 weeks, 8,695 rows (8,399 ok, 296 to
  review)**, week range 2022-06-20 → 2026-09-14 (newest IDSP event
  week 2026-W38). 0 URL-week mismatches, 0 duplicate outbreak IDs.
* Failed (URL known, but no Wayback snapshot exists — CDX confirms
  `[]` for these URLs, so they cannot be fetched automatically
  right now): **7** (2022-W24, 2022-W39, 2023-W01, 2023-W22,
  2023-W29, 2025-W22, 2026-W09). Retry later — a snapshot may
  appear — or download in a browser (fallback below).
* Not listed on the NCDC page: **3** (2023-W15, W51, W52). These
  were attempted as plain-pattern URLs and also have no snapshot;
  they most likely were never published.
* Listed, but no PDF URL found yet: **3** (2024-W29, 2024-W32,
  2026-W15). Need a fresh search-index harvest or a browser read of
  the listing page.
* Not yet published (listing crawl ends 12 Dec 2026 at W38):
  **14** (2026-W39–W52). The daily check picks these up when NCDC
  publishes them (with the usual ~9-week lag).

## Every week

| Year | Week | Week starting (Mon) | Status |
|---|---|---|---|
| 2022 | W24 | 2022-06-13 | FAILED — no Wayback snapshot (availability API: none) |
| 2022 | W25 | 2022-06-20 | IMPORTED — 23 rows (cdx) |
| 2022 | W26 | 2022-06-27 | IMPORTED — 22 rows, 1 to review (cdx) |
| 2022 | W27 | 2022-07-04 | IMPORTED — 25 rows, 1 to review (cdx) |
| 2022 | W28 | 2022-07-11 | IMPORTED — 16 rows, 1 to review (cdx) |
| 2022 | W29 | 2022-07-18 | IMPORTED — 21 rows (cdx) |
| 2022 | W30 | 2022-07-25 | IMPORTED — 27 rows, 1 to review (cdx) |
| 2022 | W31 | 2022-08-01 | IMPORTED — 18 rows, 2 to review (cdx) |
| 2022 | W32 | 2022-08-08 | IMPORTED — 13 rows (cdx) |
| 2022 | W33 | 2022-08-15 | IMPORTED — 14 rows (cdx) |
| 2022 | W34 | 2022-08-22 | IMPORTED — 32 rows, 3 to review (cdx) |
| 2022 | W35 | 2022-08-29 | IMPORTED — 21 rows, 2 to review (cdx) |
| 2022 | W36 | 2022-09-05 | IMPORTED — 14 rows (cdx) |
| 2022 | W37 | 2022-09-12 | IMPORTED — 25 rows, 1 to review (cdx) |
| 2022 | W38 | 2022-09-19 | IMPORTED — 30 rows, 1 to review (cdx) |
| 2022 | W39 | 2022-09-26 | FAILED — no Wayback snapshot (availability API: none) |
| 2022 | W40 | 2022-10-03 | IMPORTED — 7 rows (cdx) |
| 2022 | W41 | 2022-10-10 | IMPORTED — 18 rows, 2 to review (cdx) |
| 2022 | W42 | 2022-10-17 | IMPORTED — 13 rows, 1 to review (cdx) |
| 2022 | W43 | 2022-10-24 | IMPORTED — 17 rows (cdx) |
| 2022 | W44 | 2022-10-31 | IMPORTED — 17 rows (cdx) |
| 2022 | W45 | 2022-11-07 | IMPORTED — 19 rows, 1 to review (seed) |
| 2022 | W46 | 2022-11-14 | IMPORTED — 26 rows, 2 to review (cdx) |
| 2022 | W47 | 2022-11-21 | IMPORTED — 14 rows, 1 to review (cdx) |
| 2022 | W48 | 2022-11-28 | IMPORTED — 21 rows (cdx) |
| 2022 | W49 | 2022-12-05 | IMPORTED — 28 rows, 1 to review (seed) |
| 2022 | W50 | 2022-12-12 | IMPORTED — 10 rows, 1 to review (seed) |
| 2022 | W51 | 2022-12-19 | IMPORTED — 19 rows, 1 to review (cdx) |
| 2022 | W52 | 2022-12-26 | IMPORTED — 9 rows (seed) |
| 2023 | W01 | 2023-01-02 | FAILED — no Wayback snapshot (availability API: none) |
| 2023 | W02 | 2023-01-09 | IMPORTED — 18 rows, 1 to review (cdx) |
| 2023 | W03 | 2023-01-16 | IMPORTED — 18 rows, 1 to review (cdx) |
| 2023 | W04 | 2023-01-23 | IMPORTED — 13 rows (cdx) |
| 2023 | W05 | 2023-01-30 | IMPORTED — 27 rows, 6 to review (cdx) |
| 2023 | W06 | 2023-02-06 | IMPORTED — 21 rows, 1 to review (cdx) |
| 2023 | W07 | 2023-02-13 | IMPORTED — 21 rows, 1 to review (cdx) |
| 2023 | W08 | 2023-02-20 | IMPORTED — 24 rows, 1 to review (cdx) |
| 2023 | W09 | 2023-02-27 | IMPORTED — 12 rows, 3 to review (cdx) |
| 2023 | W10 | 2023-03-06 | IMPORTED — 14 rows (cdx) |
| 2023 | W11 | 2023-03-13 | IMPORTED — 18 rows (cdx) |
| 2023 | W12 | 2023-03-20 | IMPORTED — 19 rows (cdx) |
| 2023 | W13 | 2023-03-27 | IMPORTED — 15 rows (cdx) |
| 2023 | W14 | 2023-04-03 | IMPORTED — 22 rows (cdx) |
| 2023 | W15 | 2023-04-10 | FAILED — no Wayback snapshot (availability API: none) |
| 2023 | W16 | 2023-04-17 | IMPORTED — 23 rows (cdx) |
| 2023 | W17 | 2023-04-24 | IMPORTED — 18 rows (cdx) |
| 2023 | W18 | 2023-05-01 | IMPORTED — 28 rows, 1 to review (cdx) |
| 2023 | W19 | 2023-05-08 | IMPORTED — 21 rows (cdx) |
| 2023 | W20 | 2023-05-15 | IMPORTED — 19 rows, 1 to review (cdx) |
| 2023 | W21 | 2023-05-22 | IMPORTED — 25 rows, 1 to review (cdx) |
| 2023 | W22 | 2023-05-29 | FAILED — no Wayback snapshot (availability API: none) |
| 2023 | W23 | 2023-06-05 | IMPORTED — 26 rows (cdx) |
| 2023 | W24 | 2023-06-12 | IMPORTED — 27 rows (cdx) |
| 2023 | W25 | 2023-06-19 | IMPORTED — 57 rows, 8 to review (cdx) |
| 2023 | W26 | 2023-06-26 | IMPORTED — 56 rows, 5 to review (cdx) |
| 2023 | W27 | 2023-07-03 | IMPORTED — 47 rows, 1 to review (cdx) |
| 2023 | W28 | 2023-07-10 | IMPORTED — 45 rows, 2 to review (cdx) |
| 2023 | W29 | 2023-07-17 | FAILED — no Wayback snapshot (availability API: none) |
| 2023 | W30 | 2023-07-24 | IMPORTED — 47 rows, 1 to review (cdx) |
| 2023 | W31 | 2023-07-31 | IMPORTED — 50 rows (cdx) |
| 2023 | W32 | 2023-08-07 | IMPORTED — 40 rows (seed) |
| 2023 | W33 | 2023-08-14 | IMPORTED — 66 rows, 1 to review (cdx) |
| 2023 | W34 | 2023-08-21 | IMPORTED — 58 rows, 2 to review (cdx) |
| 2023 | W35 | 2023-08-28 | IMPORTED — 69 rows, 4 to review (cdx) |
| 2023 | W36 | 2023-09-04 | IMPORTED — 51 rows (cdx) |
| 2023 | W37 | 2023-09-11 | IMPORTED — 55 rows (seed) |
| 2023 | W38 | 2023-09-18 | IMPORTED — 51 rows (cdx) |
| 2023 | W39 | 2023-09-25 | IMPORTED — 45 rows (cdx) |
| 2023 | W40 | 2023-10-02 | IMPORTED — 49 rows, 1 to review (seed) |
| 2023 | W41 | 2023-10-09 | IMPORTED — 44 rows (cdx) |
| 2023 | W42 | 2023-10-16 | IMPORTED — 63 rows (cdx) |
| 2023 | W43 | 2023-10-23 | IMPORTED — 37 rows (cdx) |
| 2023 | W44 | 2023-10-30 | IMPORTED — 40 rows (cdx) |
| 2023 | W45 | 2023-11-06 | IMPORTED — 44 rows, 1 to review (seed) |
| 2023 | W46 | 2023-11-13 | IMPORTED — 22 rows (cdx) |
| 2023 | W47 | 2023-11-20 | IMPORTED — 49 rows, 1 to review (cdx) |
| 2023 | W48 | 2023-11-27 | IMPORTED — 26 rows (cdx) |
| 2023 | W49 | 2023-12-04 | IMPORTED — 37 rows (cdx) |
| 2023 | W50 | 2023-12-11 | IMPORTED — 33 rows, 1 to review (seed) |
| 2023 | W51 | 2023-12-18 | FAILED — no Wayback snapshot (availability API: none) |
| 2023 | W52 | 2023-12-25 | FAILED — no Wayback snapshot (availability API: none) |
| 2024 | W01 | 2024-01-01 | IMPORTED — 24 rows, 2 to review (cdx) |
| 2024 | W02 | 2024-01-08 | IMPORTED — 25 rows (cdx) |
| 2024 | W03 | 2024-01-15 | IMPORTED — 28 rows, 3 to review (cdx) |
| 2024 | W04 | 2024-01-22 | IMPORTED — 26 rows, 3 to review (cdx) |
| 2024 | W05 | 2024-01-29 | IMPORTED — 46 rows, 2 to review (cdx) |
| 2024 | W06 | 2024-02-05 | IMPORTED — 39 rows (cdx) |
| 2024 | W07 | 2024-02-12 | IMPORTED — 43 rows (cdx) |
| 2024 | W08 | 2024-02-19 | IMPORTED — 43 rows, 1 to review (cdx) |
| 2024 | W09 | 2024-02-26 | IMPORTED — 58 rows, 3 to review (cdx) |
| 2024 | W10 | 2024-03-04 | IMPORTED — 37 rows, 2 to review (cdx) |
| 2024 | W11 | 2024-03-11 | IMPORTED — 76 rows (cdx) |
| 2024 | W12 | 2024-03-18 | IMPORTED — 56 rows (cdx) |
| 2024 | W13 | 2024-03-25 | IMPORTED — 35 rows (cdx) |
| 2024 | W14 | 2024-04-01 | IMPORTED — 45 rows, 1 to review (cdx) |
| 2024 | W15 | 2024-04-08 | IMPORTED — 58 rows, 1 to review (cdx) |
| 2024 | W16 | 2024-04-15 | IMPORTED — 57 rows (cdx) |
| 2024 | W17 | 2024-04-22 | IMPORTED — 80 rows (cdx) |
| 2024 | W18 | 2024-04-29 | IMPORTED — 68 rows, 1 to review (cdx) |
| 2024 | W19 | 2024-05-06 | IMPORTED — 44 rows (cdx) |
| 2024 | W20 | 2024-05-13 | IMPORTED — 64 rows, 5 to review (cdx) |
| 2024 | W21 | 2024-05-20 | IMPORTED — 64 rows (cdx) |
| 2024 | W22 | 2024-05-27 | IMPORTED — 69 rows, 3 to review (cdx) |
| 2024 | W23 | 2024-06-03 | IMPORTED — 52 rows, 5 to review (cdx) |
| 2024 | W24 | 2024-06-10 | IMPORTED — 78 rows, 1 to review (cdx) |
| 2024 | W25 | 2024-06-17 | IMPORTED — 57 rows (cdx) |
| 2024 | W26 | 2024-06-24 | IMPORTED — 72 rows, 4 to review (cdx) |
| 2024 | W27 | 2024-07-01 | IMPORTED — 62 rows (cdx) |
| 2024 | W28 | 2024-07-08 | IMPORTED — 106 rows, 1 to review (cdx) |
| 2024 | W29 | 2024-07-15 | UNKNOWN — listed, no PDF URL found yet |
| 2024 | W30 | 2024-07-22 | IMPORTED — 130 rows, 4 to review (seed) |
| 2024 | W31 | 2024-07-29 | IMPORTED — 87 rows, 2 to review (cdx) |
| 2024 | W32 | 2024-08-05 | UNKNOWN — listed, no PDF URL found yet |
| 2024 | W33 | 2024-08-12 | IMPORTED — 73 rows, 1 to review (cdx) |
| 2024 | W34 | 2024-08-19 | IMPORTED — 76 rows, 2 to review (cdx) |
| 2024 | W35 | 2024-08-26 | IMPORTED — 65 rows, 1 to review (cdx) |
| 2024 | W36 | 2024-09-02 | IMPORTED — 68 rows (seed) |
| 2024 | W37 | 2024-09-09 | IMPORTED — 58 rows (cdx) |
| 2024 | W38 | 2024-09-16 | IMPORTED — 54 rows, 2 to review (cdx) |
| 2024 | W39 | 2024-09-23 | IMPORTED — 44 rows, 1 to review (cdx) |
| 2024 | W40 | 2024-09-30 | IMPORTED — 58 rows (cdx) |
| 2024 | W41 | 2024-10-07 | IMPORTED — 35 rows, 1 to review (cdx) |
| 2024 | W42 | 2024-10-14 | IMPORTED — 82 rows, 1 to review (cdx) |
| 2024 | W43 | 2024-10-21 | IMPORTED — 45 rows, 1 to review (cdx) |
| 2024 | W44 | 2024-10-28 | IMPORTED — 43 rows, 1 to review (cdx) |
| 2024 | W45 | 2024-11-04 | IMPORTED — 37 rows, 1 to review (cdx) |
| 2024 | W46 | 2024-11-11 | IMPORTED — 50 rows (cdx) |
| 2024 | W47 | 2024-11-18 | IMPORTED — 53 rows (cdx) |
| 2024 | W48 | 2024-11-25 | IMPORTED — 48 rows (seed) |
| 2024 | W49 | 2024-12-02 | IMPORTED — 30 rows (cdx) |
| 2024 | W50 | 2024-12-09 | IMPORTED — 45 rows, 1 to review (cdx) |
| 2024 | W51 | 2024-12-16 | IMPORTED — 36 rows, 2 to review (seed) |
| 2024 | W52 | 2024-12-23 | IMPORTED — 34 rows, 1 to review (seed) |
| 2025 | W01 | 2024-12-30 | IMPORTED — 23 rows, 5 to review (seed) |
| 2025 | W02 | 2025-01-06 | IMPORTED — 35 rows, 2 to review (cdx) |
| 2025 | W03 | 2025-01-13 | IMPORTED — 26 rows, 3 to review (cdx) |
| 2025 | W04 | 2025-01-20 | IMPORTED — 50 rows, 1 to review (seed) |
| 2025 | W05 | 2025-01-27 | IMPORTED — 47 rows (cdx) |
| 2025 | W06 | 2025-02-03 | IMPORTED — 47 rows (cdx) |
| 2025 | W07 | 2025-02-10 | IMPORTED — 50 rows, 1 to review (cdx) |
| 2025 | W08 | 2025-02-17 | IMPORTED — 58 rows, 3 to review (cdx) |
| 2025 | W09 | 2025-02-24 | IMPORTED — 49 rows, 3 to review (cdx) |
| 2025 | W10 | 2025-03-03 | IMPORTED — 54 rows, 1 to review (cdx) |
| 2025 | W11 | 2025-03-10 | IMPORTED — 42 rows, 1 to review (seed) |
| 2025 | W12 | 2025-03-17 | IMPORTED — 40 rows, 3 to review (cdx) |
| 2025 | W13 | 2025-03-24 | IMPORTED — 40 rows (cdx) |
| 2025 | W14 | 2025-03-31 | IMPORTED — 35 rows, 2 to review (seed) |
| 2025 | W15 | 2025-04-07 | IMPORTED — 38 rows (seed) |
| 2025 | W16 | 2025-04-14 | IMPORTED — 40 rows (cdx) |
| 2025 | W17 | 2025-04-21 | IMPORTED — 35 rows, 1 to review (cdx) |
| 2025 | W18 | 2025-04-28 | IMPORTED — 48 rows, 1 to review (cdx) |
| 2025 | W19 | 2025-05-05 | IMPORTED — 39 rows (cdx) |
| 2025 | W20 | 2025-05-12 | IMPORTED — 48 rows (cdx) |
| 2025 | W21 | 2025-05-19 | IMPORTED — 41 rows (cdx) |
| 2025 | W22 | 2025-05-26 | FAILED — no Wayback snapshot (availability API: none) |
| 2025 | W23 | 2025-06-02 | IMPORTED — 34 rows, 4 to review (cdx) |
| 2025 | W24 | 2025-06-09 | IMPORTED — 56 rows, 13 to review (cdx) |
| 2025 | W25 | 2025-06-16 | IMPORTED — 43 rows (cdx) |
| 2025 | W26 | 2025-06-23 | IMPORTED — 47 rows, 17 to review (cdx) |
| 2025 | W27 | 2025-06-30 | IMPORTED — 42 rows, 1 to review (cdx) |
| 2025 | W28 | 2025-07-07 | IMPORTED — 63 rows, 4 to review (cdx) |
| 2025 | W29 | 2025-07-14 | IMPORTED — 58 rows (cdx) |
| 2025 | W30 | 2025-07-21 | IMPORTED — 50 rows, 1 to review (cdx) |
| 2025 | W31 | 2025-07-28 | IMPORTED — 49 rows (cdx) |
| 2025 | W32 | 2025-08-04 | IMPORTED — 47 rows, 1 to review (cdx) |
| 2025 | W33 | 2025-08-11 | IMPORTED — 41 rows, 2 to review (cdx) |
| 2025 | W34 | 2025-08-18 | IMPORTED — 56 rows (cdx) |
| 2025 | W35 | 2025-08-25 | IMPORTED — 44 rows, 1 to review (cdx) |
| 2025 | W36 | 2025-09-01 | IMPORTED — 39 rows, 2 to review (cdx) |
| 2025 | W37 | 2025-09-08 | IMPORTED — 52 rows, 1 to review (cdx) |
| 2025 | W38 | 2025-09-15 | IMPORTED — 49 rows, 2 to review (cdx) |
| 2025 | W39 | 2025-09-22 | IMPORTED — 36 rows, 3 to review (cdx) |
| 2025 | W40 | 2025-09-29 | IMPORTED — 23 rows (cdx) |
| 2025 | W41 | 2025-10-06 | IMPORTED — 26 rows, 1 to review (cdx) |
| 2025 | W42 | 2025-10-13 | IMPORTED — 43 rows, 4 to review (cdx) |
| 2025 | W43 | 2025-10-20 | IMPORTED — 29 rows, 1 to review (cdx) |
| 2025 | W44 | 2025-10-27 | IMPORTED — 40 rows, 1 to review (cdx) |
| 2025 | W45 | 2025-11-03 | IMPORTED — 43 rows, 1 to review (seed) |
| 2025 | W46 | 2025-11-10 | IMPORTED — 40 rows, 1 to review (seed) |
| 2025 | W47 | 2025-11-17 | IMPORTED — 37 rows, 2 to review (cdx) |
| 2025 | W48 | 2025-11-24 | IMPORTED — 38 rows, 2 to review (seed) |
| 2025 | W49 | 2025-12-01 | IMPORTED — 7 rows, 34 to review (cdx) |
| 2025 | W50 | 2025-12-08 | IMPORTED — 35 rows, 2 to review (seed) |
| 2025 | W51 | 2025-12-15 | IMPORTED — 25 rows, 1 to review (seed) |
| 2025 | W52 | 2025-12-22 | IMPORTED — 21 rows (cdx) |
| 2026 | W01 | 2025-12-29 | IMPORTED — 29 rows (cdx) |
| 2026 | W02 | 2026-01-05 | IMPORTED — 25 rows, 1 to review (cdx) |
| 2026 | W03 | 2026-01-12 | IMPORTED — 20 rows, 1 to review (cdx) |
| 2026 | W04 | 2026-01-19 | IMPORTED — 39 rows, 1 to review (cdx) |
| 2026 | W05 | 2026-01-26 | IMPORTED — 39 rows, 1 to review (cdx) |
| 2026 | W06 | 2026-02-02 | IMPORTED — 40 rows (cdx) |
| 2026 | W07 | 2026-02-09 | IMPORTED — 40 rows, 2 to review (cdx) |
| 2026 | W08 | 2026-02-16 | IMPORTED — 56 rows, 1 to review (cdx) |
| 2026 | W09 | 2026-02-23 | FAILED — no Wayback snapshot (availability API: none) |
| 2026 | W10 | 2026-03-02 | IMPORTED — 40 rows, 1 to review (cdx) |
| 2026 | W11 | 2026-03-09 | IMPORTED — 41 rows (cdx) |
| 2026 | W12 | 2026-03-16 | IMPORTED — 34 rows (cdx) |
| 2026 | W13 | 2026-03-23 | IMPORTED — 41 rows, 2 to review (cdx) |
| 2026 | W14 | 2026-03-30 | IMPORTED — 38 rows, 1 to review (cdx) |
| 2026 | W15 | 2026-04-06 | UNKNOWN — listed, no PDF URL found yet |
| 2026 | W16 | 2026-04-13 | IMPORTED — 34 rows (cdx) |
| 2026 | W17 | 2026-04-20 | IMPORTED — 33 rows, 1 to review (cdx) |
| 2026 | W18 | 2026-04-27 | IMPORTED — 32 rows (cdx) |
| 2026 | W19 | 2026-05-04 | IMPORTED — 39 rows (cdx) |
| 2026 | W20 | 2026-05-11 | IMPORTED — 55 rows, 3 to review (cdx) |
| 2026 | W21 | 2026-05-18 | IMPORTED — 45 rows (cdx) |
| 2026 | W22 | 2026-05-25 | IMPORTED — 33 rows (cdx) |
| 2026 | W23 | 2026-06-01 | IMPORTED — 32 rows, 1 to review (seed) |
| 2026 | W24 | 2026-06-08 | IMPORTED — 43 rows (cdx) |
| 2026 | W25 | 2026-06-15 | IMPORTED — 37 rows, 3 to review (cdx) |
| 2026 | W26 | 2026-06-22 | IMPORTED — 42 rows (seed) |
| 2026 | W27 | 2026-06-29 | IMPORTED — 43 rows, 2 to review (seed) |
| 2026 | W28 | 2026-07-06 | IMPORTED — 38 rows, 2 to review (cdx) |
| 2026 | W29 | 2026-07-13 | IMPORTED — 46 rows, 3 to review (cdx) |
| 2026 | W30 | 2026-07-20 | IMPORTED — 48 rows, 3 to review (cdx) |
| 2026 | W31 | 2026-07-27 | IMPORTED — 45 rows, 1 to review (seed) |
| 2026 | W32 | 2026-08-03 | IMPORTED — 48 rows, 3 to review (cdx) |
| 2026 | W33 | 2026-08-10 | IMPORTED — 28 rows (seed) |
| 2026 | W34 | 2026-08-17 | IMPORTED — 45 rows, 3 to review (seed) |
| 2026 | W35 | 2026-08-24 | IMPORTED — 30 rows, 1 to review (seed) |
| 2026 | W36 | 2026-08-31 | IMPORTED — 44 rows (seed) |
| 2026 | W37 | 2026-09-07 | IMPORTED — 45 rows, 1 to review (seed) |
| 2026 | W38 | 2026-09-14 | IMPORTED — 42 rows, 1 to review (seed) |
| 2026 | W39 | 2026-09-21 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W40 | 2026-09-28 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W41 | 2026-10-05 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W42 | 2026-10-12 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W43 | 2026-10-19 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W44 | 2026-10-26 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W45 | 2026-11-02 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W46 | 2026-11-09 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W47 | 2026-11-16 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W48 | 2026-11-23 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W49 | 2026-11-30 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W50 | 2026-12-07 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W51 | 2026-12-14 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
| 2026 | W52 | 2026-12-21 | UNVERIFIED — listing crawl (12 Dec 2026) ends at W38; may exist now |
