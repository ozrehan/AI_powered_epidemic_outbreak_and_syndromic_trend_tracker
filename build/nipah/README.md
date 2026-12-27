# Day 6 — Nipah AES Early-Warning Track

## What this is

Nipah virus is rare and sudden, so this track does **not** forecast it.
Instead it watches for the warning sign: a sudden cluster of
**Acute Encephalitis Syndrome (AES, "brain fever")** cases in one
district. Nipah often first appears as AES, so a spike in AES cases is
the smoke that says "go and look at this district now".

The script `nipah_aes_detection.py` scans the weekly AES reports in
`data/epiclim_clean.csv` (IDSP data, 2009–2022) and flags district-weeks
where AES cases suddenly jump above that district's recent level.

## What this is NOT (and why)

- **Not a Nipah forecast.** Only **113 Nipah cases** were reported in
  India in 25 years (11 outbreaks, 2001–2026). A forecaster like Prophet
  needs hundreds of regular data points; 113 rare, sudden cases cannot
  train one. That is why Days 1–2 forecast dengue (a common, weekly
  disease) and this track watches Nipah as events instead.
- **Not a Nipah diagnosis.** A flagged week does **not** mean Nipah.
  Most AES is caused by other viruses (Japanese encephalitis is the
  commonest). A flag means *investigate*: check IDSP reports and send
  samples for lab testing. Only a lab test confirms Nipah.
- **Not live surveillance.** The AES data ends in January 2022. It
  cannot see the Telangana outbreak of December 2026 — that outbreak is
  listed separately in the script under "Known Nipah outbreaks", from
  the history file, not from detection.

## How to run it (Windows)

```
cd iomp-project\build\nipah
python nipah_aes_detection.py
```

That is all. It needs only `pandas` (already used in Days 1–2). No
internet, no model, no database. It finds the data files by itself,
so you can run it from any folder.

## The cluster rule (one plain sentence)

**Flag a district-week if its AES cases are more than the previous
8 weeks' average + 2, or if the district had almost no AES in the last
8 weeks (average under 1) and has 3 or more cases this week.**

Why the second part: in a quiet district, even 3 cases in one week is
unusual. 1 or 2 cases never flag on their own — a single case can be a
reporting blip, not a cluster. A district's first AES week in the file
has no history to compare against, so it is never flagged. Weeks with
no AES row in the file count as 0 cases.

## What output to expect (real run, 24 Dec 2026)

```
AES rows in the file: 111
AES date range: 2009-12-07 to 2022-01-31
AES districts: 52  |  AES states: 12
AES cases in total: 3848  |  AES deaths in total: 1090
District-weeks checked: 4858
Weeks with AES cases reported: 110
Flagged clusters: 44
Districts with at least one flagged week: 17
```

Then a table of the 44 flagged clusters (district, state, week, cases
that week, 8-week baseline, reason). The biggest is Muzaffarpur, Bihar,
week of 2012-06-11: **341 cases** against a baseline of 19.1. Most flags
fall in June–July, the known AES season in Bihar and Assam.

After that, the script prints the known Nipah history (from
`data/nipah_outbreaks_india.csv`):

```
Outbreaks recorded: 11  (2001-2026)
Total Nipah cases: 113  |  Total deaths: 78
Case fatality rate (CFR): 69.0%  (78/113)
Latest outbreak — Telangana 2026: Jagtial & Karimnagar,
7 cases, 5 deaths, 7–17 Dec 2026, last case 12 Dec 2026.
Source: WHO Disease Outbreak News 2026-DON634, 19 Dec 2026.
WHO global risk: low. Suspected exposure: palm wine / toddy.
```

If no cluster is found in some future data, the script prints
"No AES cluster found in this data." That is a correct, honest result —
most weeks have no cluster — not a failure.

## What happens when a cluster is flagged

1. **Investigate.** Check IDSP reports for that district and send AES
   samples for lab testing.
2. **Risk map.** Plot the flagged district using the latitude and
   longitude already in `epiclim_clean.csv` — for example Muzaffarpur,
   Bihar is at 26.15 N, 85.34 E. No new data is needed.
3. **Contact monitoring.** List every close contact of each AES case
   and follow them for **21 days** (Nipah incubation is up to 21 days).
   The shape of that list is `contact_monitoring_template.csv`:

   | contact_id | district | state | exposure_date | monitoring_until | status |
   |---|---|---|---|---|---|
   | EX-001 | Jagtial | Telangana | 2026-12-10 | 2026-12-31 | Example — not a real person |
   | EX-002 | Karimnagar | Telangana | 2026-12-12 | 2027-01-02 | Example — not a real person |

   `monitoring_until` = `exposure_date` + 21 days. The two rows are
   **examples only — fictional people, never real names**. A real list
   comes from health workers on the ground, not from this project.
   For comparison: in Kozhikode, Kerala (June 2026), 1 case led to
   104 contacts monitored for 21 days, with no secondary cases.
4. **Isolation-bed readiness.** There is no live "beds free now"
   source, so this is planning, not a live count. State bed totals
   (Health Dynamics of India 2022-23, MoHFW, as on 31.03.2023):
   India **8,18,661**; Maharashtra **62,289**; Telangana **21,612**.
   Isolation beds are assumed to be a **share of that total** — that is
   an assumption, labelled as one, not a measured number.

## Honest limits

- **AES data is thin.** Only 111 AES rows in the whole file
  (2009–2022), from 52 districts in 12 states. Telangana has **zero**
  AES rows in this file, so this data could never have caught the
  December 2026 Telangana outbreak.
- **The data ends in January 2022.** Anything after that — including
  all three 2026 Nipah outbreaks — is history from the outbreak file,
  not something this script detected.
- **A flag is not a diagnosis.** Consecutive flagged weeks in one
  district are usually one ongoing seasonal outbreak, not several new
  ones, and most AES is not Nipah.
- **No district-level bed data.** Bed totals exist only at state level,
  and there is no live free-bed feed. The HMIS 2010-11 file has **no
  bed counts and no districts** — it cannot be used for beds.
- **The contact list is a template, not real contacts.** Real contact
  tracing is done by health workers; this file only shows the columns
  and the 21-day rule.
- **Data quirks.** One district-week has two rows in the file (the
  script adds them together), and district spellings vary
  ("Sibsagar" vs "Sivasagar" are the same district in Assam, counted
  separately here). Fixing spellings is a data-cleaning job for later.
- **The rule is simple on purpose.** Baseline + 2 is a plain, explainable
  rule for a student project, not a statistical outbreak-detection
  method. A real system would use more data and a proper method.

## Files in this folder

| File | What it is |
|---|---|
| `nipah_aes_detection.py` | The detection script (pandas only) |
| `contact_monitoring_template.csv` | Contact list shape + 2 labelled example rows |
| `README.md` | This file |
