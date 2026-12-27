# Bed-count sources — what actually exists (checked 24 Dec 2026, loaded 26 Dec 2026)

## LOADED — 26 December 2026: real hospital infrastructure is now in the app

- **What:** total beds by facility type, **state level only**, from **Health
  Dynamics of India (MoHFW)** — two editions loaded into
  `hospital_infrastructure` (migration 010, `db/load_infrastructure.py`):
  - **2022-23** (as on 31.03.2023), Annexure I via Lok Sabha Unstarred
    Q.1000 (25 Jul 2025): 36 States/UTs × 5 facility types = 180 rows.
    India total **8,18,661** beds (published column totals).
    Maharashtra **62,289**; Telangana **21,612**.
  - **2024-25** (as on 31.03.2025), Tables 6 & 7 of the HDI 2024-25 PDF:
    36 × 7 facility types = 252 rows. India total **10,31,914** beds.
    Maharashtra **73,466**; Telangana **29,063**. This is the **newest**
    edition and the one the app shows by default.
  - Plus **one national ICU row: 37,834 ICU beds (All India)** — there is
    no state-wise ICU split in the source, so it is never apportioned.
  - Total **433 rows**, 36 States/UTs + All India. Every column was
    verified to sum to the published All-India total before loading
    (see `db/build_infrastructure_csv.py`).
  - **Proofs in repo:** `proofs/health-dynamics-2022-23-annexure-lok-sabha-q1000.pdf`
    (md5 `428d249880c4213620044034b11ada3b`, 373,676 bytes) and
    `proofs/health-dynamics-2024-25.pdf` (md5
    `35e2895f131b2eb1d5ebea8a80ff08a3`, 4,558,268 bytes, 331 pages).
- **Shown in the app:** `GET /api/v2/infrastructure?state=` and the
  `infrastructure` block of `GET /api/v2/beds`; the district panel shows
  the state total with its source + as-on date, labelled **state total
  only — not the district's beds**, and **total beds, not free beds**.
  Free beds stay hospital-reported only (`bed_reports`, migration 009).
- **What is still NOT loaded:** district-level beds (no public dataset
  exists — see §2 and the Dataful result below), facility counts (the
  HDI bed tables give beds only), state-wise ICU beds, and live
  "beds free now" (no public source exists).

## The gap (before 26 Dec 2026)
"How many beds are there?" has no measured answer in the project yet.
The HMIS file we have (2010-11) has no bed counts and no districts.
So "beds needed" is still estimated from forecast cases, never measured.
This note records the real sources that can fix that — and their limits.

## Bottom line
- **No public, downloadable, district-level bed-count dataset for India exists** that could be verified.
- **No public live bed-availability source exists** either (no "beds free now").
  The correct framing stays: **beds needed vs total beds (capacity)**.
- State-level totals are now loaded (see above) from Health Dynamics of
  India. District beds are **not** apportioned and are **not** shown as
  real — the earlier idea of splitting state totals by facility counts
  was **not** done: an apportioned number is an estimate, and the
  product never presents estimates as measured beds.

## 1. Best source — Dataful, HMIS beds (state level)
- Link: https://dataful.in/datasets/24764/
- What it is: "Year, State and Facility-wise Hospital Beds in Public Health
  Facilities in India", 1,036 rows, 2016-17 to 2024-25, last updated 10 Dec 2026.
- Columns: fiscal_year, state, area_type, facility_type, value, unit, note.
  Facility types: PHCs, CHCs, Sub-Divisional Hospitals, District Hospitals,
  Medical Colleges. Example: 2024-25 All India — CHCs 2,14,603 beds,
  PHCs 1,68,460 beds, Standalone Medical Colleges 2,96,061 beds.
- Origin: Health Management Information System (HMIS) — the same HMIS system
  as our 2010-11 file, but a newer extract that does contain beds.
- Format: CSV / XLSX / Parquet. A free Dataful account is needed to download.
- **Download attempt, 26 Dec 2026 — BLOCKED, not downloaded.** The dataset
  page loads and the preview numbers match the HDI 2024-25 publication
  exactly (same All-India figures), but there is no direct download URL:
  `/datasets/24764/download`, `/api/datasets/24764/download`, `.download.csv`
  and `/api/v1/...` all return **404**; the download button needs a logged-in
  account. **Not faked, not loaded.** The HDI 2024-25 PDF (source 3 below)
  gives the same numbers from the primary publication, so nothing was lost.
- Limits: state level only, no district, no ICU/general split, public
  facilities only (no private hospitals).

## 2. District companion — Dataful, facility counts (not beds)
- Link: https://dataful.in/datasets/24760/
- What it is: "Year, State, District, Area Type and Facility-wise Functioning
  Public Health Facilities", 46,498 rows, 2016-17 to 2024-25.
- Columns include state, district, facility_type, value — but `value` is a
  **count of facilities, not beds** (e.g. Nicobars 2024-25: Standalone
  District Hospitals = 1).
- **Not downloaded** (same login gate as source 1) and **not used for
  apportionment**: the product does not split state bed totals across
  districts. A district panel shows the state total, labelled as such.
- Same free-account caveat as source 1.

## 3. Authoritative government source — Health Dynamics of India (MoHFW)
- **LOADED 26 Dec 2026 — two editions** (see the top section for the
  load report; transcription script `db/build_infrastructure_csv.py`,
  CSV `db/hospital_infrastructure.csv`, loader
  `db/load_infrastructure.py`, table `hospital_infrastructure`).
- **2022-23 edition:** PDF link in the 24 Dec entry below; the annexure
  table was transcribed from **Lok Sabha Unstarred Q.1000, answered
  25 Jul 2025** (same HDI 2022-23 table, reproduced as Annexure I;
  proof in repo, md5 above), because the MoHFW direct PDF URL returned
  404. State-wise beds as on 31.03.2023 (PHC + CHC + SDH + DH + Medical
  College): India total **8,18,661** beds; **Maharashtra 62,289**
  (PHC 18,276 + CHC 15,004 + SDH 7,903 + DH 4,108 + Medical College 16,998);
  **Telangana 21,612** (4,662 + 3,320 + 5,400 + 2,270 + 5,960).
  It also reports 37,834 ICU beds nationally (incl. 20,953 adult ICU,
  9,873 paediatric ICU, 7,008 paediatric HDU).
- **2024-25 edition (newest):** PDF
  https://www.mohfw-dohfw.gov.in/static/uploads/2026/10/ad371537b4765ba9d19b44c338e099d6.pdf
  (downloaded complete 26 Dec 2026: 4,558,268 bytes, 331 pages, md5 above;
  preface: data as on 31 Mar 2025). Tables 6 & 7: All India PHC 168,460;
  CHC 214,603; SDH standalone 125,657; SDH functioning as Medical College
  1,345; DH standalone 163,058; DH functioning as Medical College 62,730;
  Medical College standalone 296,061 — **India total 10,31,914 beds**.
  Maharashtra 73,466 (PHC 17,888 + CHC 14,978 + SDH 7,494 + SDH-as-MC 0 +
  DH 8,798 + DH-as-MC 1,891 + MC 22,417); Telangana 29,063. These figures
  match the Dataful 2024-25 preview exactly — two independent reads of
  the same HMIS numbers agree.
- **Known source discrepancy — kept as printed, not fixed.** In the
  2022-23 Annexure I the Medical College column adds to **241,174**
  across the 36 state rows, but the printed All-India total is
  **224,176** — short by exactly 16,998, which is Maharashtra's Medical
  College figure. The printed India total 8,18,661 follows the printed
  column totals, not the state rows (state rows sum to 8,35,659).
  Verified twice from the source PDF itself. No number was "fixed":
  state rows are stored exactly as printed, and the loader prints this
  discrepancy on every load. Maharashtra's own total (62,289) is the
  sum of its five printed values and is unaffected.
- **2023-24 edition exists but was NOT loaded:** HDI 2023-24 PDF
  (https://www.mohfw-dohfw.gov.in/static/uploads/2026/05/57202cf30629539e4d0fb0a2f700ac62.pdf,
  50,622,052 bytes, last-modified 12 May 2026) — the download truncated
  at 46,535,443 bytes with no end-of-file marker and the resume failed,
  so its table was not extracted. It can be downloaded in a browser
  later and added as a third edition; it is not needed for the app,
  which already shows the newest (2024-25) edition.
- **"N App" (Not Applicable) in the 2022-23 table is stored as NULL,
  never as zero** (e.g. several states have no SDH or no Medical
  College beds). "The Dadra and Nagar Haveli and Daman and Diu" is one
  merged HDI row; EpiClim splits the two UTs, so the API returns the
  combined row with that note, never a split.
- Limits: PDF only, no CSV/API — transcribed by hand and verified by
  column sums (see above). Public facilities only (no private
  hospitals). No facility counts in the bed tables; no state-wise ICU.
- Use this one in the PPT references — it is the citable government source.

### 3a. Original 24 Dec 2026 entry (kept for the record)
- PDF: https://mohfw.gov.in/sites/default/files/Health%20Dynamics%20of%20India%20%28Infrastructure%20%26%20Human%20Resources%29%202022-23_RE%20%281%29.pdf
- Released 9 Sep 2024 (PIB: https://www.pib.gov.in/newsite/erelcontent.aspx?lang=2&reg=48&relid=259459).
- State-wise beds as on 31.03.2023 (PHC + CHC + SDH + DH + Medical College):
  India total **8,18,661** beds; **Maharashtra 62,289**
  (PHC 18,276 + CHC 15,004 + SDH 7,903 + DH 4,108 + Medical College 16,998);
  **Telangana 21,612** (4,662 + 3,320 + 5,400 + 2,270 + 5,960).
  It also reports 37,834 ICU beds nationally (incl. 20,953 adult ICU).
- Limits: PDF only, no CSV/API — transcribe the annexure table by hand
  (one table, ~36 rows). Whether its district-wise tables include beds
  per district could not be verified (PDF text extraction failed).
  Treat as: state-level beds confirmed, district-level beds unconfirmed.

## 4. Cross-check — National Health Profile 2023 (CBHI)
- Government hospitals: India **8,40,455 beds** as on 31 Dec 2022;
  Maharashtra 27,337; Telangana 34,308. State level only, government
  hospitals only.
- Totals differ from source 3 because the two publications count different
  facility universes — cite one consistently, never mix both in one table.

## Sources that do NOT work (checked, so we stop looking)
- **PM-JAY / NHA hospital finder** (https://hospitals.pmjay.gov.in/Search):
  ~39,728 empanelled hospitals, searchable by district, but no bed-count
  column and no bulk download. Hospital directory only.
- **ABDM Health Facility Registry**: national facility registry, but no public
  bulk download or open API for bed counts.
- **Healthsites.io / OpenStreetMap**: hospital locations only; bed attributes
  were excluded from the India import.
- **Kaggle "Hospitals and beds in India"**: real CSVs, but only up to July 2018.
  Cross-check only, too old as the main source.
- **World Bank beds indicator**: national level only for India.
- **Live availability**: COVID-era city dashboards are defunct. BMC's planned
  real-time bed dashboard is Mumbai civic hospitals only, announced April 2026,
  still under testing, no public URL or API. HospitalDoor states plainly:
  "Bed counts are what a hospital reported, not beds free today."

## Recommended design for the project — UPDATED 26 Dec 2026 (what was actually built)
1. State bed totals from Health Dynamics of India are stored in
   `hospital_infrastructure` (migration 010) with source + as-on date
   on every row; the district panel shows the state total, labelled
   as a state total, with source and date. **District beds are never
   apportioned and never shown** — an apportioned number is an estimate,
   and the product never presents an estimate as a measured bed count.
   The earlier plan to split state beds by district facility counts
   was deliberately **not** done.
2. "Beds needed" = forecast cases × hospitalisation rate — state the assumed
   rate openly (e.g. 5–10% for dengue) as an explicit assumption. (The
   product's bed alerts do not use this; they use hospital-reported
   free beds — see docs/ALERTS.md.)
3. Free beds come only from hospital reports (`bed_reports`, migration
   009) with a timestamp; when no hospital has reported, the panel
   says so and shows no free-bed number.
4. Show the honest limits with the numbers: public beds only, no private
   beds, no district beds, no state-wise ICU, no live availability.
5. Fallback the jury will accept: IPHS norms (PHC 6 beds, CHC 30,
   SDH 31–100, DH 101–500) to estimate beds from facility counts where
   bed data is missing. (An estimate — label it as one if ever used.)

## Still to check
- HDI 2023-24 edition: download the PDF in a browser (the sandbox
  download truncated) and add it as a third edition if wanted; not
  needed — 2024-25 is already the newest shown.
- District-level beds: no public bulk dataset found. HMIS monthly
  district data exists only as per-district click-through downloads
  on hmis.mohfw.gov.in (not bulk, not attempted); data.gov.in has a
  government-hospitals/beds catalogue (rural/urban, partial API) and
  the NHP/RBI table (8,40,455 beds, a different facility universe —
  never mix with HDI). None of these was loaded.
- Whether the two Dataful datasets are free or paid (needs a free
  sign-up). Only matters if Dataful is wanted as a source later;
  the HDI PDFs already give the same numbers.
