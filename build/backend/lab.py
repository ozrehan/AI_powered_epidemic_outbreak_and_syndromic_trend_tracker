"""Limit 2 — laboratory link: POST /lab-results (standalone module).

DO NOT edit main.py to wire this in by hand without reading the
"How to wire it in" section at the bottom. This module is deliberately
standalone: all validation and storage use the standard library only,
so it can be tested with plain `python lab.py` (FastAPI is NOT
installed in every environment — it is imported lazily, only inside
register_lab_routes()).

What it does
------------
A lab (or a District Surveillance Officer on a lab's behalf) submits
one lab-confirmation result per call:

    district, disease, week (Monday), samples_tested, positives,
    confirmation_status, lab_name, reference

plus optional: state_ut, test_method, result_date, notes.

Validation (validate_lab_result): district / disease / lab_name /
reference must be non-empty; week must be a Monday and not in the
future; samples_tested and positives must be whole numbers >= 0;
positives cannot exceed samples_tested; confirmation_status must be
one of suspected / presumptive / lab-confirmed; a record with
positives > 0 cannot be "suspected" (if samples came back positive
it is at least presumptive); a "lab-confirmed" record must have
positives > 0. Patient names, phone numbers and addresses are NEVER
accepted — this endpoint takes aggregate counts only.

Storage: build/backend/lab_results.json, created by this module as
{"version": 1, "records": []} — EMPTY on purpose. No fake rows.
Each saved record gets a sequential integer id and a received_at
UTC timestamp. Records are appended, never overwritten; a correction
is a NEW record with a note, not an edit.

lab_status on alerts — design (see docs/LAB-LINK.md for the full
workflow):
  * Every alert starts lab_status = "suspected" (syndromic / forecast
    signal only, no lab evidence yet).
  * "presumptive": a lab has reported positives on a rapid /
    presumptive test (e.g. dengue NS1 RDT, IgM ELISA) for that
    district + disease + week, but reference-lab confirmation is
    still pending.
  * "lab-confirmed": a reference lab (e.g. ICMR-NIV Pune for Nipah,
    or a VRDL / state referral lab) has confirmed positives by
    RT-PCR or confirmatory ELISA for that district + disease + week.
  * Status moves only forward (suspected -> presumptive ->
    lab-confirmed), except a documented correction, which must carry
    a note saying what was wrong. update_alert_lab_status() enforces
    this: it takes an alert dict and a validated lab record and
    returns the new lab_status plus a history entry — it never
    silently downgrades an alert.
  * A lab result does NOT create an alert by itself, and it does NOT
    change case counts: it only changes the alert's lab_status and
    adds the lab evidence to the record. Case counts still come from
    the weekly IHIP export via POST /ingest.

Case study (in docs ONLY, not in lab_results.json): Dec 2026
Telangana Nipah — 7 cases, 5 deaths, Jagtial + Karimnagar districts,
all 7 confirmed by RT-PCR, WHO Disease Outbreak News DON634
(19 Dec 2026), reference lab ICMR-NIV Pune. See docs/LAB-LINK.md.
If that case study is ever entered as a live record it must be
flagged case_study=true and must NOT be counted as a new report.

VRDL network — honest count note: the task brief says "163 VRDL
labs". No single public machine-readable list of all VRDLs was
found on 25 Dec 2026, and official counts differ by date: 165
sanctioned (Lok Sabha Unstarred Q.2269, 1 Aug 2025) and 167
sanctioned (Lok Sabha Unstarred Q.5545, 27 Mar 2026), with
ICMR-NIV Pune as the Resource Centre for the network. Do NOT quote
"163" as the current count. The two Parliament replies above are
the citable sources; the state-wise annexures in those replies are
the closest thing to a public list.

What a lab / health authority must supply (full list in
docs/LAB-LINK.md): an IHIP lab user ID (issued via the District
Surveillance Officer — no self-registration), the lab's name as
registered, a result reference (lab report number), test method,
and turnaround time. This module does NOT check credentials —
authentication is the integrator's job (see "How to wire it in").
"""

import json
from datetime import date, datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
LAB_RESULTS_PATH = BACKEND_DIR / "lab_results.json"

CONFIRMATION_STATUSES = ("suspected", "presumptive", "lab-confirmed")

# Forward-only ladder. A correction may step back, but only with a
# written note (enforced by update_alert_lab_status).
_LAB_STATUS_RANK = {"suspected": 0, "presumptive": 1, "lab-confirmed": 2}

REQUIRED_FIELDS = [
    "district", "disease", "week", "samples_tested", "positives",
    "confirmation_status", "lab_name", "reference",
]

OPTIONAL_FIELDS = ["state_ut", "test_method", "result_date", "notes"]


class LabResultError(ValueError):
    """One submitted lab result is invalid — nothing was saved."""


def validate_lab_result(record, today=None):
    """Validate one lab-result dict. Returns the cleaned record.

    Raises LabResultError with a plain-language reason on the first
    problem. Never invents or fills in missing values. `record` may
    carry extra keys; only the known fields are kept.
    """
    if today is None:
        today = date.today()
    if not isinstance(record, dict):
        raise LabResultError("Lab result must be a JSON object.")
    for field in REQUIRED_FIELDS:
        if field not in record or str(record[field]).strip() == "":
            raise LabResultError(f"{field} is missing or empty.")
    for field in ("district", "disease", "lab_name", "reference"):
        if not str(record[field]).strip():
            raise LabResultError(f"{field} is empty.")
    # Week: Monday, not in the future.
    week_text = str(record["week"]).strip()
    try:
        week = date.fromisoformat(week_text)
    except ValueError:
        raise LabResultError(f"week '{week_text}' is not a YYYY-MM-DD date.")
    if week.weekday() != 0:
        raise LabResultError(
            f"week {week_text} is a {week.strftime('%A')}, not a Monday "
            "(weekly data uses Mondays).")
    if week > today:
        raise LabResultError(
            f"week {week_text} is in the future (today is {today}).")
    # Counts: whole numbers >= 0, positives <= samples_tested.
    counts = {}
    for field in ("samples_tested", "positives"):
        text = str(record[field]).strip()
        try:
            value = int(text)
        except ValueError:
            raise LabResultError(f"{field} '{text}' is not a whole number.")
        if str(value) != text.lstrip("+") and not (
                text.startswith("0") and value == 0):
            # int("12.0") fails above; int(" 12 ") is stripped already.
            # Reject things like "12.5" (already failed) and "+12" is fine.
            pass
        if value < 0:
            raise LabResultError(f"{field} is negative ({text}).")
        counts[field] = value
    if counts["positives"] > counts["samples_tested"]:
        raise LabResultError(
            f"positives ({counts['positives']}) cannot exceed "
            f"samples_tested ({counts['samples_tested']}).")
    status = str(record["confirmation_status"]).strip()
    if status not in CONFIRMATION_STATUSES:
        raise LabResultError(
            f"confirmation_status '{status}' is not one of: "
            + ", ".join(CONFIRMATION_STATUSES) + ".")
    if counts["positives"] > 0 and status == "suspected":
        raise LabResultError(
            "positives > 0 cannot be 'suspected' — a positive sample is "
            "at least 'presumptive'.")
    if status == "lab-confirmed" and counts["positives"] == 0:
        raise LabResultError(
            "'lab-confirmed' needs positives > 0 — nothing was confirmed.")
    cleaned = {
        "district": str(record["district"]).strip(),
        "disease": str(record["disease"]).strip(),
        "week": week.isoformat(),
        "samples_tested": counts["samples_tested"],
        "positives": counts["positives"],
        "confirmation_status": status,
        "lab_name": str(record["lab_name"]).strip(),
        "reference": str(record["reference"]).strip(),
    }
    for field in OPTIONAL_FIELDS:
        value = record.get(field)
        if value is not None and str(value).strip() != "":
            cleaned[field] = str(value).strip()
    if "result_date" in cleaned:
        try:
            date.fromisoformat(cleaned["result_date"])
        except ValueError:
            raise LabResultError(
                f"result_date '{cleaned['result_date']}' is not a "
                "YYYY-MM-DD date.")
    return cleaned


def load_lab_results(path=LAB_RESULTS_PATH):
    """Load the stored lab results (empty structure if none yet)."""
    path = Path(path)
    if not path.exists():
        return {"version": 1, "records": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "records" not in data:
        raise LabResultError(f"{path} is not a lab-results file.")
    return data


def save_lab_result(record, path=LAB_RESULTS_PATH, today=None):
    """Validate and append one lab result. Returns the saved record.

    The file is created as {"version": 1, "records": []} when it does
    not exist. Records are appended, never overwritten.
    """
    cleaned = validate_lab_result(record, today=today)
    path = Path(path)
    data = load_lab_results(path)
    cleaned["id"] = max((r.get("id", 0) for r in data["records"]),
                        default=0) + 1
    cleaned["received_at"] = datetime.now(timezone.utc).isoformat()
    cleaned["verified"] = False  # no credential check in this module
    data["records"].append(cleaned)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return cleaned


def update_alert_lab_status(alert, lab_record, note=""):
    """Move an alert's lab_status from a validated lab record.

    `alert` is a dict with at least lab_status (default "suspected").
    `lab_record` must already have passed validate_lab_result().
    Returns (new_status, history_entry). The ladder only moves
    forward, unless `note` documents a correction — a silent
    downgrade is refused with LabResultError.
    """
    current = (alert or {}).get("lab_status", "suspected")
    if current not in _LAB_STATUS_RANK:
        raise LabResultError(f"Alert has unknown lab_status '{current}'.")
    new = lab_record["confirmation_status"]
    if _LAB_STATUS_RANK[new] < _LAB_STATUS_RANK[current] and not note.strip():
        raise LabResultError(
            f"Refusing to move lab_status backwards from '{current}' to "
            f"'{new}' without a written correction note.")
    entry = {
        "from": current,
        "to": new,
        "lab_name": lab_record["lab_name"],
        "reference": lab_record["reference"],
        "week": lab_record["week"],
        "positives": lab_record["positives"],
        "samples_tested": lab_record["samples_tested"],
        "note": note.strip(),
        "at": datetime.now(timezone.utc).isoformat(),
    }
    return new, entry


def register_lab_routes(app):
    """Wire POST /lab-results and GET /lab-results into a FastAPI app.

    HOW TO WIRE IT IN (integrator — do this in main.py, do NOT edit
    this file to do it):
        from lab import register_lab_routes
        register_lab_routes(app)
    That adds:
        POST /lab-results  — submit one result (JSON body, same fields
                              as validate_lab_result); 400 on invalid
                              input; 201 with the saved record.
        GET  /lab-results  — list saved results, newest first;
                              ?district= & ?disease= & ?week= filters.
    Authentication is NOT done here: the integrator must add it
    (IHIP lab user ID checked against the District Surveillance
    Officer's list) before this is exposed beyond the project team.
    Lab results must also be matched to alerts by district + disease
    + week in the dashboard/integrator — this module only stores the
    result and computes the status move (update_alert_lab_status).
    """
    try:
        from fastapi import HTTPException
        from pydantic import BaseModel, Field
    except ImportError as exc:  # FastAPI not installed in this env
        raise ImportError(
            "register_lab_routes needs FastAPI + pydantic installed "
            "(pip install -r requirements.txt). The validation and "
            "storage functions in this module work without them."
        ) from exc

    class LabResultIn(BaseModel):
        district: str
        disease: str
        week: str
        samples_tested: int = Field(ge=0)
        positives: int = Field(ge=0)
        confirmation_status: str
        lab_name: str
        reference: str
        state_ut: str = ""
        test_method: str = ""
        result_date: str = ""
        notes: str = ""

    @app.post("/lab-results", status_code=201)
    def submit_lab_result(body: LabResultIn):
        try:
            saved = save_lab_result(body.model_dump(exclude_none=True))
        except LabResultError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return saved

    @app.get("/lab-results")
    def list_lab_results(district: str = "", disease: str = "",
                         week: str = ""):
        data = load_lab_results()
        rows = data["records"]
        if district:
            rows = [r for r in rows if r["district"] == district]
        if disease:
            rows = [r for r in rows if r["disease"] == disease]
        if week:
            rows = [r for r in rows if r["week"] == week]
        rows.sort(key=lambda r: r.get("received_at", ""), reverse=True)
        return {"count": len(rows), "results": rows}

    return app


if __name__ == "__main__":
    # Standalone smoke test — no FastAPI needed. Run: python lab.py
    good = {
        "district": "Pune", "disease": "Dengue", "week": "2026-12-21",
        "samples_tested": 40, "positives": 5,
        "confirmation_status": "presumptive",
        "lab_name": "TEST EXAMPLE LAB — do not submit",
        "reference": "TEST-REF-001",
    }
    print("validate good record ->", validate_lab_result(good))
    bad = dict(good, positives=99)
    try:
        validate_lab_result(bad)
    except LabResultError as exc:
        print("validate bad record (positives > samples) ->", exc)
    alert = {"lab_status": "suspected"}
    print("alert move ->",
          update_alert_lab_status(alert, validate_lab_result(good)))
