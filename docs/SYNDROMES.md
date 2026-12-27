# Syndromes — symptom patterns before a diagnosis

Date: **26 December 2026**. This is the "Syndromic" word of the title,
made precise. Code: `build/backend/syndromes.py`. Endpoints:
`GET /api/v2/syndromes`, `GET /api/v2/syndromic-trends`. UI: the
**Syndromes** screen. Clinic form: the Report screen's "Disease or
syndrome" field.

## Why syndromes, not just diseases

A clinic sees a symptom first and a diagnosis later. A child with
fever, a village with diarrhoea, a patient with sudden brain fever —
the lab confirmation (dengue? cholera? Nipah?) comes days later, if
at all. Syndromic surveillance watches the *symptom pattern* so a
spike shows up before confirmation. That is what this page tracks.

## The mapping (from the disease label, nothing invented)

EpiClim stores *reported disease labels*, not symptoms. Each of the
10 labels is grouped into the syndrome it presents as, using only
what the label itself says. A label goes in exactly one syndrome.

| Syndrome | Presenting symptom | Disease labels in it | Reports | Cases |
|---|---|---|---|---|
| Diarrhoeal | Diarrhoea / vomiting | Acute Diarrhoeal Disease, Acute Gastroenteritis, Cholera | 5,896 | 383,054 |
| Febrile (vector-borne fever) | Fever | Dengue, Chikungunya, Malaria, Dengue + Chikungunya, Dengue + Malaria, Fever of unknown origin | 2,977 | 409,525 |
| Neurological (AES / brain fever) | Acute brain fever (AES) | Acute Encephalitis Syndrome | 111 | 3,848 |

Totals are live counts from `disease_reports` (`is_test = FALSE`),
as of 2022-06-13, verified 26 Dec 2026 on a fresh load
(5,896 + 2,977 + 111 = 8,984 rows). The Febrile group exists because
a clinic sees "fever" before it knows which mosquito-borne disease
it is; the labels are grouped, not re-diagnosed.

## What is NOT tracked — and why

* **Respiratory syndrome: not tracked.** No disease label in EpiClim
  2009–2022 is a respiratory illness, and COVID is not in the file at
  all (0 rows). A respiratory trend line would be invented, so there
  is none. The API returns it under `missing_syndromes` with this
  reason, and the Syndromes screen shows it as an alert box.
* **No symptom questionnaire exists.** The grouping is by label, not
  by a clinician ticking symptoms. Do not describe it as symptom-level
  data; it is label-level grouping, and the UI says "grouped by
  syndrome", not "symptoms reported".

## The two streams (never added together)

`GET /api/v2/syndromic-trends?syndrome=…&state=…&weeks=52` returns
two weekly series:

* **epiclim** — EpiClim `disease_reports` grouped by the mapping
  above (optionally one state). A week with no report means unknown,
  never zero: the series lists only reported weeks.
* **clinic** — `clinic_reports` filed under a syndrome label
  ("Fever (syndrome)", "Diarrhoea (syndrome)",
  "Brain fever / AES (syndrome)") or under a disease label in the
  syndrome. A clinic count and an IDSP report are different things,
  so the two series are shown side by side, never summed.

## Trend label and spike flag (documented rules, not science)

* **Trend** compares the last 4 *reported* weeks with the prior 4:
  rising ≥ 1.5× and ≥ 10 recent cases; falling ≤ 0.5×; otherwise
  stable. Under 10 cases in both windows: "too little data" — a
  2-case jump is not a trend.
* **Spike**: latest week above 2× its prior 4-week mean *and* ≥ 10
  cases that week. A spike is a signal to investigate, not a
  confirmed outbreak.

## Clinic syndrome reports

The Report screen offers the three syndrome labels under "Disease
or syndrome", marked "— before diagnosis". The backend already
stores a free-text disease string, so no schema change was needed;
`clinic_syndrome_of()` maps the label back to the syndrome for the
trends endpoint. Syndrome rows are clinic-stream rows: they never
enter `disease_reports`, never feed the forecast, and TEST rows
(`is_test = true`) never appear in live views — the same rules as
every clinic report.
