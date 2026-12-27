# Laboratory link — how lab confirmation reaches an alert

Date: **25 December 2026**. Code: `build/backend/lab.py` (standalone —
`main.py` was NOT edited; wiring is the integrator's job, see below).
Storage: `build/backend/lab_results.json` — created EMPTY on purpose,
no fake rows. Template: `build/backend/lab_results_template.csv`.

## The short answer

Alerts start as **suspected** (syndromic / forecast signal only). A lab
result moves the alert to **presumptive** (rapid-test positive) and then
**lab-confirmed** (reference-lab RT-PCR / confirmatory ELISA positive).
Lab results never create an alert by themselves and never change case
counts — case counts still come only from the weekly IHIP export via
POST /ingest (see `docs/LIVE-DATA.md`).

## The endpoint (design — not yet wired into main.py)

```
POST /lab-results   submit one result (JSON body) -> 201 + saved record, or 400
GET  /lab-results   list saved results, newest first (?district= &disease= &week=)
```

Wire it in (integrator, in `main.py` — two lines, do not edit `lab.py`):

```python
from lab import register_lab_routes
register_lab_routes(app)
```

`register_lab_routes(app)` is in `lab.py`. It imports FastAPI/pydantic
lazily, so the validation and storage functions work without them
(FastAPI is not installed in every environment — verified 25 Dec 2026:
calling it without FastAPI raises a clear `ImportError` instead of
failing silently).

### Request fields

| Field | Required | Rule |
|---|---|---|
| `district` | yes | Non-empty, as spelled in the case data |
| `disease` | yes | Non-empty, same disease names as the case file (e.g. `Dengue`, `Nipah`) |
| `week` | yes | Monday of the week, YYYY-MM-DD, not in the future |
| `samples_tested` | yes | Whole number ≥ 0 |
| `positives` | yes | Whole number ≥ 0, and ≤ `samples_tested` |
| `confirmation_status` | yes | One of `suspected` / `presumptive` / `lab-confirmed` |
| `lab_name` | yes | Lab name as registered (e.g. `District Public Health Laboratory, Pune`) |
| `reference` | yes | Lab report number / reference (e.g. `DPHL-PUN-2026-1234`) |
| `state_ut` | no | State/UT |
| `test_method` | no | e.g. `Dengue NS1 ELISA`, `RT-PCR`, `IgM ELISA` |
| `result_date` | no | YYYY-MM-DD |
| `notes` | no | Free text, e.g. correction notes |

Patient names, phone numbers and addresses are **never** accepted —
aggregate counts only.

### Validation rules (enforced by `validate_lab_result()`)

- `positives` > `samples_tested` → rejected.
- `positives` > 0 with status `suspected` → rejected (a positive sample
  is at least `presumptive`).
- Status `lab-confirmed` with `positives` = 0 → rejected (nothing was
  confirmed).
- Week not a Monday, or in the future → rejected.
- Any required field missing/empty → rejected, with a plain-language
  reason. Nothing is invented or filled in.

### Storage

- `build/backend/lab_results.json`: `{"version": 1, "records": []}`.
  Each saved record gets a sequential integer `id` and a `received_at`
  UTC timestamp. Records are appended, never overwritten; a correction
  is a NEW record with a note.
- Every saved record carries `"verified": false` until credential
  checking exists (see "still missing"). Do not present an unverified
  record as a verified lab confirmation.

## lab_status on alerts — the workflow

| lab_status | Meaning | What moves an alert there |
|---|---|---|
| `suspected` | **Starting state of every alert.** Syndromic / forecast signal only; no lab evidence yet. | Alert raised by POST /alerts/check or the XGBoost observed-surge check. |
| `presumptive` | A lab reported positives on a rapid / presumptive test for that district + disease + week (e.g. dengue NS1 RDT, IgM ELISA), reference confirmation pending. | A validated lab result with `confirmation_status=presumptive` matching district + disease + week. |
| `lab-confirmed` | A reference lab confirmed positives (RT-PCR or confirmatory ELISA) for that district + disease + week. | A validated lab result with `confirmation_status=lab-confirmed` from a reference lab. |

Rules (enforced by `update_alert_lab_status()` in `lab.py`):

1. Status moves **only forward**: suspected → presumptive → lab-confirmed.
2. A step **backwards is refused** unless a written correction note is
   supplied (e.g. "RT-PCR was for a different district; reverted
   pending re-test") — the note is stored in the alert's history.
3. Every move stores a history entry: from/to, lab name, reference,
   week, positives/samples_tested, note, timestamp.
4. A lab result matched to the **wrong week or district does nothing**
   — matching is by (district, disease, week); the integrator must do
   that match when wiring the endpoint to alerts. `lab.py` computes the
   move; it does not decide which alert a result belongs to.
5. Lab confirmation **does not change the alert's existence**: a
   lab-confirmed alert that turns out to be a false signal is closed
   with a note, not deleted.

### Worked example (TEST data, not real)

1. Week of Mon 2026-12-21, Pune dengue: forecast/observed surge raises
   an alert → `lab_status = suspected`.
2. District lab reports 40 samples, 5 NS1 ELISA positive →
   POST /lab-results (`presumptive`) → alert becomes `presumptive`.
3. State referral lab confirms 2 of those by RT-PCR →
   POST /lab-results (`lab-confirmed`) → alert becomes `lab-confirmed`.

## Dashboard — Lab section (design, not yet built)

- On each alert card: a **Lab status badge** — Suspected (grey) /
  Presumptive (amber) / Lab-confirmed (green) — plus lab name,
  test method, positives/samples, reference and result date when present.
- A **Lab results table** (from GET /lab-results): district, disease,
  week, lab, method, positives/samples, status, reference.
- Plain-language line under the badge, e.g.:
  "Suspected — no lab result yet for this district and week. Treat as
  investigate, not confirmed." / "Lab-confirmed by [lab] (RT-PCR,
  ref [reference]) — treat as confirmed."
- The dashboard must show `verified: false` records as
  "submitted, not yet verified" — never as confirmed by a named lab
  until credentials are checked.

## Case study — Dec 2026 Telangana Nipah (CASE STUDY, docs only)

> **CASE STUDY — not a live record.** This record is documented here
> only. It is NOT in `lab_results.json`, and must NOT be counted as a
> new report. If it is ever entered as a live record it must be flagged
> `case_study=true`.

- **Event:** first reported Nipah virus (NiV) occurrence in Telangana.
- **Cases/deaths:** **7 laboratory-confirmed cases, 5 deaths**,
  Jagtial and Karimnagar districts, cases 2–16 Dec 2026, all adults
  aged 25–52, predominantly neurological symptoms. No new case since
  12 Dec 2026 (per the Telangana health bulletin reported 19–20 Dec).
- **Confirmation:** all 7 confirmed by **RT-PCR**. Reference lab:
  **ICMR–National Institute of Virology (NIV), Pune**.
- **Source:** WHO Disease Outbreak News **DON634**, 19 Dec 2026 —
  https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON634
  ("Nipah virus infection – India"). WHO risk: low (national,
  regional, global); cases geographically localised, no evidence of
  spread to other states.
- **Context (from DON634):** potential common exposure via locally
  produced palm wine (date-palm sap, Jagtial); ~579 contacts under
  follow-up; National Joint Outbreak Response Team deployed after the
  first confirmation on 2 Dec 2026.
- **How it maps to this system:** an AES-cluster flag in Jagtial /
  Karimnagar (event-based Nipah track) would start `suspected`; the
  NIV Pune RT-PCR confirmations would move it straight to
  `lab-confirmed` (7/7 positive, reference DON634). That is the
  reference example for the lab-confirmed transition.

## VRDL network — honest count note

- The task brief says "163 VRDL labs". **No single public
  machine-readable list of all VRDLs was found on 25 Dec 2026**, and
  official counts differ by date — do not quote 163 as current:
  - **165 sanctioned** — Lok Sabha Unstarred Q.2269, 1 Aug 2025
    (DHR scheme "Establishment of a network of Laboratories for
    managing epidemics and Natural Calamities"; state/UT-wise list in
    the annexure).
  - **167 sanctioned** — Lok Sabha Unstarred Q.5545, 27 Mar 2026
    (same scheme; 11 regional VRDLs are BSL-3).
  - **ICMR–NIV Pune is the Resource Centre** for the VRDL network
    (Q.2269 reply) and a BSL-4 lab.
- The state-wise annexures in those two Parliament replies are the
  closest thing to a public list. A lab submitting results should
  give its VRDL name as listed in the annexure for its state, or its
  state referral / district public health lab name if it is not a VRDL.

## What a health authority / lab must supply

1. **An IHIP lab user ID** — issued via the District Surveillance
   Officer (lab user IDs are tied to one laboratory; example format in
   the manuals: `lb28cht0051`). No self-registration. The lab signs in
   only on the official portal, https://ihip.mohfw.gov.in/idsp.
2. **Result format** — one result per (district, disease, week): the
   fields in the table above, or the CSV template
   (`build/backend/lab_results_template.csv`: header + 2 rows labelled
   TEST EXAMPLE ONLY). `reference` (lab report number) is mandatory —
   a result without a reference is rejected.
3. **Test method named exactly** (e.g. `RT-PCR`, `Dengue NS1 ELISA`,
   `IgM ELISA`, `RDT`) — "presumptive" vs "lab-confirmed" depends on
   it: RDT/NS1/IgM screening = presumptive; RT-PCR / confirmatory
   ELISA at a reference lab = lab-confirmed. For Nipah, only NIV
   (Pune) RT-PCR confirmation counts as lab-confirmed in this system.
4. **Turnaround** — the lab must report the `result_date` (date the
   result was issued). There is no fixed turnaround in this system yet:
   the health authority must set and publish one (e.g. dengue NS1
   within 48 hours, Nipah RT-PCR via NIV within 24–72 hours of sample
   receipt) — until then, every lab result shown on the dashboard
   carries its result date so delay is visible.
5. **A correction process** — wrong results are corrected by a new
   record with a note, never by editing or deleting the old one.

## Tests (standalone, 25 Dec 2026 — exact output in the delivery report)

- `python lab.py` smoke test + a 9-case bad-input battery run against
  `validate_lab_result()` (positives > tested, bad status, positive-
  but-suspected, lab-confirmed with zero positives, Tuesday week,
  future week, missing reference, negative count, empty district):
  all 9 rejected with plain-language errors; the good record validated
  and saved (ids 1–2 in a temp file only — the live JSON stayed empty);
  the alert ladder moved suspected → presumptive, refused a silent
  downgrade, and allowed it with a correction note; `register_lab_routes`
  without FastAPI raised a clear `ImportError`.
- Full exact output is in the delivery report to the parent agent.

## What is still missing for real deployment

1. **Wiring** — `register_lab_routes(app)` is not yet called in
   `main.py`, and the AlertItem model has no `lab_status` field yet.
   The integrator must add both, plus the match of a lab result to its
   alert by (district, disease, week).
2. **Authentication** — no credential check exists. Before exposure,
   the endpoint must check the IHIP lab user ID against the DSO's list
   (and reject anonymous submissions). Until then, all records stay
   `"verified": false`.
3. **Dashboard Lab section** — designed above, not built.
4. **A real lab partner** — no lab has agreed to submit results; the
   endpoint has only ever received TEST records.
5. **Turnaround standard** — no published turnaround time yet (item 4
   above); the health authority must set it.
6. **VRDL list** — no machine-readable list of all VRDLs; the count
   (165 vs 167) must be re-checked against the latest Parliament reply
   before it is quoted anywhere public.
