# Live data / IDSP feed — what exists, what does not, and how weekly data gets in

Date checked: **25 December 2026**. Project data still ends **16 May 2022**
(last week in `data/epiclim_clean.csv`: 33 dengue cases, Maharashtra).
Nothing in this document invents 2023–2026 district cases.

## The short answer

**There is no public, machine-readable, live (weekly, district-level,
all-cases) feed for India that this project can plug into.** The real
live system, IHIP, is login-only. The public sources that do exist are
either outbreak events only (NCDC weekly PDFs), state-level annual
totals only (NCVBDC), or national/monthly only (WHO bulletins).

So the live-data path for this project is honest and manual: **a health
authority with IHIP access exports its weekly data and uploads it
through the existing POST /ingest endpoint.** The code for that workflow
is `build/backend/data_updater.py`. No scraper, no fake live feed.

## What exists (checked 25 Dec 2026)

| Source | What it actually offers | Format / access | Usable for the forecast? |
|---|---|---|---|
| **NCDC / IDSP weekly outbreak reports** — https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/2026/week37_1794379575.pdf (week 37, 7–13 Sep 2026; also https://idsp.mohfw.gov.in) | One row per investigated outbreak event: outbreak ID, state, district, disease, cases, deaths, start/report dates, status, action taken. Week 37: 16 States/UTs reported; IDs 1492–1537 = 44 current-week + 2 late-reported events. | Public PDF, weekly. File names carry an unpredictable numeric suffix, so next week's URL cannot be constructed — find it on the NCDC site each week. | **No.** Events only, not a weekly district case series. Most districts/weeks/cases never appear. Feeding event cases into /ingest would corrupt the forecast. Staged for human review only: `build/backend/staging/live_source_2026-12-25.csv` (10 of the 46 week-37 events, hand-transcribed verbatim, marked PARTIAL) + `staging/ncvbdc_dengue_2026-12-25.md`. |
| **IHIP (Integrated Health Information Platform)** — https://ihip.mohfw.gov.in/idsp | The real live system: near-real-time, case-based IDSP reporting (S/P/L forms) since 2021. This is where live weekly data lives. | **Login only. No self-registration** — user IDs issued via the District Surveillance Officer / State Surveillance Officer. No public CSV export and no public API found (checked 25 Dec 2026). Resources/downloads on the portal needed a login as of 2 Dec 2026 (independent portal guides, Clinemo / ihipportal.com). | **Yes — via a human export.** This is the project's live-data path (steps below). |
| **NCVBDC dengue table (ex-NVBDCP)** — https://ncvbdc.mohfw.gov.in/index4.php?lang=1&level=0&linkid=431&lid=3715 | State/UT × year dengue cases + deaths, 2021–2026. India 2026: 6,927 / 10; Maharashtra 786 / 0; Telangana 230 / 0; Tamil Nadu 2,873 / 1. Full-year totals: 2021: 193,245; 2022: 233,251; 2023: 289,235; 2024: 233,519; 2025: 121,824. | Public web page. | **No.** Annual, state-level only, and stale: on 25 Dec 2026 it still read "Provisional till 28th Feb. 2026". |
| **WHO South-East Asia Epidemiological Bulletin** (fortnightly) | National/monthly dengue: India 33,864 cases in Oct 2026 (+44% vs 23,470 in Sep), cumulative 1,04,004 to Oct 2026 vs 91,015 in the same period of 2025. November figures "not made publicly available yet" as of 15 Dec 2026 (25th edition, 17 Dec 2026). | Public bulletin. | **No** — context only. No districts, no weeks. |
| **WHO Disease Outbreak News** — e.g. https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON634 | Event alerts (e.g. Nipah, Telangana, Dec 2026). | Public page. | **No** — no case series. |
| **State IHIP bulletins** (e.g. Meghalaya monthly IDSP bulletins, nhmmeghalaya.nic.in) | Monthly state bulletins compiled from IHIP: syndromic / presumptive / lab / outbreak reporting status and counts. | Public PDFs, state-level, monthly. | **No** — context only, not weekly district data. |

## What does NOT exist

- No public IHIP CSV export, API, or open-data portal.
- No public weekly district-level case series for any disease for 2023–2026.
- No public live bed-availability feed (see `docs/BED-SOURCES.md`).
- No way to construct next week's NCDC report URL in advance.

## How a health authority supplies a weekly IHIP export (exact steps)

1. **Get IHIP access (one-off).** The District Surveillance Officer
   (DSO) requests a user ID from the State Surveillance Officer. There
   is no self-registration; never share IHIP credentials with this
   project — the export is made inside IHIP by the authorised person.
2. **In IHIP, export one week** of case data (S/P forms) for the
   state(s) and disease(s) needed, as a spreadsheet/CSV.
3. **Reshape it to the project's columns** — exactly the columns of
   `data/epiclim_clean.csv` (see `build/backend/ihp_weekly_template.csv`
   for the shape; its 2 rows are labelled TEST EXAMPLE ONLY):

   `date,year,week,state_ut,district,Latitude,Longitude,disease,cases,deaths,preci,LAI,Temp`

   - `date` = Monday of the week (YYYY-MM-DD), e.g. 2026-12-21.
   - `year`, `week` = ISO year / week number; `Latitude`, `Longitude` =
     district centroid (copy from the existing file for the same
     district where possible; new districts: use the district
     headquarters coordinates and say so in the upload note).
   - `disease` must use the names already in the file (e.g. `Dengue`,
     not "dengue fever").
   - `cases` = total cases reported in that district in that week
     (all cases, not just outbreak events — this is the key difference
     from the NCDC PDF). `deaths` likewise; leave empty if unknown.
   - `preci`, `LAI`, `Temp` (weekly rainfall / leaf-area / temperature)
     may be left empty when the IHIP export does not carry them — the
     forecast uses cases only. The columns must still be present.
   - One row per (district, disease, week). Do NOT add outbreak-event
     rows from the NCDC PDF alongside IHIP rows — that double-counts.
4. **Upload via POST /ingest** — in the dashboard's test-data field,
   or `curl -F "file=@weekly_export.csv" http://127.0.0.1:8000/ingest`,
   or the `/docs` page. The file goes to `data/epiclim_ingested.csv`
   (CSV-fallback mode) or the `cases_weekly` table (Postgres mode).
   `data/epiclim_clean.csv` is NEVER overwritten.
5. **Check the response** before trusting the new week: `rows_added`,
   `rows_rejected` (with a reason per row), `new_latest_date`.

## How POST /ingest validates it (see `build/backend/ingest.py`)

File-level (HTTP 400, nothing loaded): unreadable/empty CSV, no data
rows, a missing required column (`date, state_ut, district, disease,
cases, deaths, preci, LAI, Temp`), or zero valid rows.

Per row (bad rows rejected with a reason, good rows still loaded):
- `date` must parse, must be a **Monday**, and must not be in the future.
- `cases` must be a whole number ≥ 0; `deaths`/`preci`/`LAI`/`Temp`
  numbers ≥ 0 when present (empty deaths allowed).
- `state_ut`, `district`, `disease` must be non-empty.
- Duplicates are **not** removed (the source file itself has
  duplicates) — a duplicate row loads as-is and the response says so.

Verified 25 Dec 2026: the IHIP template passes this validation
(`validate_upload`: 2 valid, 0 rejected). That proves the *format*,
not the data — the template rows are TEST rows and must never be
uploaded as real data.

## What happens without a weekly export

- Forecasts, trends and alerts keep running on data ending 16 May 2022.
  The dashboard must keep saying the data end date plainly; a forecast
  dated 2022 is not a forecast for today.
- The NCDC weekly PDF can still be read each week by a human and
  cross-checked against alerts (e.g. "Cooch Behar reported a dengue
  event this week — did our system flag West Bengal?"), but it cannot
  extend the case series.
- The NCVBDC annual table and WHO bulletin can sanity-check state
  totals once a year/month, nothing more.

## What is still missing for real deployment

1. **An authorised IHIP user** willing to export weekly — the project
   cannot get live data without a person inside the system. No code
   can substitute for that access.
2. **A written data-sharing agreement** with the State/District
   Surveillance Unit (who exports, how often, who checks quality).
3. **A repeatable reshape step** — currently manual (spreadsheet edit
   to the template columns). A small script for the exact IHIP export
   layout can only be written once a real IHIP export file is seen;
   no sample export exists yet, so do not guess its layout.
4. **NCDC PDF parsing is intentionally not automated** — PDF text
   extraction is unreliable and events ≠ weekly cases. If weekly
   automation is ever wanted, it needs a human-verified transcription
   step, not a scraper.
5. **Freshness labelling on the dashboard** — the dashboard does not
   yet show "data ends 16 May 2022" prominently; that is a frontend
   gap, not a data gap.
