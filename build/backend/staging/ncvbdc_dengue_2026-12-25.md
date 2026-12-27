# Live-source staging notes — fetched 25 December 2026

## 1. NCDC weekly outbreak report, week 37 2026 — PARTIAL transcription

- **Source URL:** https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/2026/week37_1794379575.pdf
- **Date fetched:** 2026-12-25 (page crawled 2026-12-16 by the search index; PDF itself is week 37, 7–13 Sep 2026)
- **Report header:** "Disease Alerts-Outbreaks reported and responded to by States-UTs through Integrated Disease Surveillance Program (IDSP) (7th September 2026 to 13th September 2026)", 37th week 2026.
- **Reporting status in the report:** 16 States/UTs submitted an outbreak report (including NIL); 0 submitted a NIL report.
- **Rows in the full PDF:** outbreak IDs 1492–1535 (44 current-week events) + 1536–1537 (2 late-reported events) = **46 events in total**.
- **Rows transcribed here:** **10 of 46**, in `live_source_2026-12-25.csv` — every row in that file was copied verbatim from the PDF text and is marked PARTIAL TRANSCRIPTION in its notes column. The other 36 events were NOT transcribed and are NOT data in this project. Do not treat the 10 rows as the week's total.
- **Why only 10:** hand transcription from PDF text; transcribing all 46 by hand risks copy errors, and — more importantly — these rows are outbreak EVENTS, not weekly case counts, so a complete transcription would still not feed the forecast.
- **What the 10 rows show:** mostly suspected food poisoning / acute diarrhoeal disease in Assam and Gujarat (largest: Anand, Gujarat, 256 cases, 0 deaths, ID GJ/ANA/2026/37/1499); one measles event with 1 IgM-positive sample (Kurukshetra, 5 cases); two late-reported events, including the week's only transcribed dengue event — Cooch Behar, West Bengal, 51 cases, 0 deaths, 5 of 11 sera Dengue NS1 ELISA positive (ID WB/COO/2026/37/1537).
- **Use:** human review / alert cross-check ONLY. Never upload to POST /ingest — an outbreak event's cases are not that district-week's total cases.

## 2. NCVBDC dengue table — state-level ANNUAL totals only

- **Source URL:** https://ncvbdc.mohfw.gov.in/index4.php?lang=1&level=0&linkid=431&lid=3715
- **Date fetched:** 2026-12-25 (page crawled 2026-12-05)
- **What it is:** "Dengue Cases and Deaths in the Country", state/UT × year, 2021–2026. No districts, no weeks, no months.
- **Staleness (honest):** on 2026-12-25 the table still read "*Provisional till 28th Feb. 2026". India 2026: **6,927 cases / 10 deaths**. Maharashtra 2026: 786 / 0. Telangana 2026: 230 / 0. Tamil Nadu 2026: 2,873 / 1. West Bengal 2026: not reported ("- - -" in the table; its 2024 cell also looks anomalous at 441 vs 67,271 in 2022 — the table itself is the source, do not "fix" it).
- **Full-year totals on the same page:** 2021: 193,245 / 346; 2022: 233,251 / 303; 2023: 289,235 / 485; 2024: 233,519 / 297; 2025: 121,824 / 131.
- **More current national figure (different source, monthly):** WHO South-East Asia Epidemiological Bulletin, 17 Dec 2026 (25th edition, covering 30 Nov–13 Dec 2026): India 33,864 dengue cases in October 2026 (+44% vs 23,470 in September), cumulative 1,04,004 to October 2026 vs 91,015 in the same period of 2025; November figures "not made publicly available yet" as of 15 Dec 2026. The NCVBDC page (Feb 2026) and the WHO bulletin (Oct 2026) disagree because the NCVBDC page is months out of date — that lag is itself a finding, not a typo to reconcile by inventing a number.
- **Use:** context / sanity-check for state totals only. Cannot feed a weekly district forecast.
