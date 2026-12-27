"""POST /ingest — validate and load a new weekly CSV.

Same format as data/epiclim_clean.csv. Required columns:
    date, state_ut, district, disease, cases, deaths, preci, LAI, Temp
Extra columns in the real file (year, week, Latitude, Longitude)
are accepted and kept; they are not required.

Validation, per row (bad rows are rejected with a reason, good
rows are still loaded):
  * date must parse, must be a Monday, and must not be in the future
    (relative to today).
  * cases must be a number >= 0.
  * deaths, preci, LAI, Temp must be numbers >= 0 when present
    (empty deaths is allowed — the real file leaves deaths empty
    in ~72% of rows).
  * state_ut, district and disease must be non-empty.

File-level errors (HTTP 400, nothing loaded):
  * not a readable CSV, empty file, no data rows.
  * a required column is missing.
  * every row was rejected (zero valid rows).

Duplicates are NOT removed: the real EpiClim file itself contains
duplicate rows (see Day 3 notes), so silently dropping rows that
look alike would hide real reporting. A duplicate row is loaded
as-is; the response says how many rows were added.

Nothing here invents data: only rows from the uploaded file are
loaded, and the response reports exactly what was added and what
was rejected and why.
"""

import io
from datetime import date

import pandas as pd

REQUIRED_COLUMNS = [
    "date", "state_ut", "district", "disease", "cases", "deaths",
    "preci", "LAI", "Temp",
]

# Numeric columns that must be >= 0 when a value is present.
# "cases" is required to be present; the rest may be empty.
NUMERIC_COLUMNS = ["cases", "deaths", "preci", "LAI", "Temp"]


class IngestFileError(ValueError):
    """The whole file is bad — nothing was loaded (HTTP 400)."""


def validate_upload(content: bytes, today: date | None = None):
    """Validate an uploaded CSV.

    Returns (valid_rows_df, rejected) where valid_rows_df is a
    DataFrame with the original columns (valid rows only) and
    rejected is a list of {"row": n, "reason": str} with n the
    1-based data-row number (header excluded).

    Raises IngestFileError for file-level problems.
    """
    if today is None:
        today = date.today()
    if not content or not content.strip():
        raise IngestFileError("Uploaded file is empty.")
    try:
        raw = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)
    except Exception as exc:  # noqa: BLE001 - any parse failure is a 400
        raise IngestFileError(f"Could not read the file as CSV: {exc}")
    if raw.empty:
        raise IngestFileError("CSV has a header but no data rows.")
    missing = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing:
        raise IngestFileError(
            "Missing required column(s): " + ", ".join(missing) + ". "
            "Required columns: " + ", ".join(REQUIRED_COLUMNS) + "."
        )

    valid_idx, rejected = [], []
    for pos, (_, row) in enumerate(raw.iterrows(), start=1):
        reason = _row_problem(row, today)
        if reason is None:
            valid_idx.append(pos - 1)
        else:
            rejected.append({"row": pos, "reason": reason})
    if not valid_idx:
        raise IngestFileError(
            f"All {len(raw)} row(s) were rejected, so nothing was loaded. "
            "First problems: "
            + "; ".join(f"row {r['row']}: {r['reason']}"
                        for r in rejected[:3])
        )
    valid = raw.iloc[valid_idx].copy()
    valid["date"] = pd.to_datetime(valid["date"])
    for col in NUMERIC_COLUMNS:
        valid[col] = pd.to_numeric(valid[col], errors="coerce")
    return valid, rejected


def _row_problem(row, today):
    """Return a rejection reason for one row, or None if it is valid."""
    date_text = str(row["date"]).strip()
    if not date_text:
        return "date is empty"
    parsed = pd.to_datetime(date_text, errors="coerce")
    if pd.isna(parsed):
        return f"date '{date_text}' does not parse as a date"
    if parsed.weekday() != 0:
        return (f"date {parsed.date()} is a "
                f"{parsed.day_name()}, not a Monday "
                "(weekly data uses Mondays)")
    if parsed.date() > today:
        return f"date {parsed.date()} is in the future (today is {today})"
    for col in ("state_ut", "district", "disease"):
        if not str(row[col]).strip():
            return f"{col} is empty"
    for col in NUMERIC_COLUMNS:
        text = str(row[col]).strip()
        if text == "":
            if col == "cases":
                return "cases is empty"
            continue  # empty deaths / weather is allowed (missing in source)
        try:
            value = float(text)
        except ValueError:
            return f"{col} '{text}' is not a number"
        if value < 0:
            return f"{col} is negative ({text})"
        if col == "cases" and not float(text).is_integer():
            return f"cases '{text}' is not a whole number"
    return None
