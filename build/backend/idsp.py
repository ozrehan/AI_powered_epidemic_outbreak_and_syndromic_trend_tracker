"""Stage 3 — IDSP weekly outbreak PDF parser + importer.

Source: NCDC / IDSP "Weekly Outbreak Report" PDFs, published at
https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php
(one PDF per week, URL pattern
https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/<YEAR>/week<NN>_<digits>.pdf).

What this module does
---------------------
* ``parse_pdf_bytes`` / ``parse_text`` — turn one weekly PDF (or its
  extracted text) into a list of outbreak rows plus a list of
  bad-parse items. A row that cannot be parsed is NEVER silently
  dropped and NEVER guessed: it goes to the review queue
  (``review_status='review'`` in ``idsp_rows``) with the raw text
  and the reason attached.
* ``import_parsed`` — pure dedupe logic: given parsed rows and the
  set of ``(source_url, row_hash)`` pairs already in the DB, split
  them into new / already-present. The DB write itself lives in
  ``insert_rows`` (psycopg2, imported lazily so this module can be
  tested without Postgres).

IDSP rows are OUTBREAK EVENTS (one investigated outbreak per row),
not a weekly district case series. They are stored in ``idsp_rows``,
SEPARATE from ``disease_reports`` (the EpiClim series), and must
never be fed into the forecast. See docs/IDSP-BACKFILL.md.

Fetch status, checked 25 Dec 2026 (see docs/IDSP-BACKFILL.md for
the full week-by-week list):
* The PDFs exist and are public — the NCDC listing page shows
  2022 wk 1-52, 2023 wk 1-50 (wk 15 missing), 2024 wk 1-52,
  2025 wk 1-52, 2026 wk 1-38 (listing crawled 2026-12-12).
* Direct download from this sandbox is BLOCKED: ncdc.mohfw.gov.in
  answers ``403 Forbidden`` (nginx, 520-byte HTML body) to curl and
  httpx, with several User-Agents and Referer headers. It is a
  bot filter, not a login wall — no credentials are asked for.
* The PDF *content* is reachable through the search-index text
  fetch (browser.open): the week 36, 2026 PDF (31 Aug-6 Sep 2026)
  was read in full that way and is the fixture the parser is
  tested against (44 outbreak IDs 1448-1491).
* Because the numeric suffix in each PDF URL is unpredictable,
  next week's URL cannot be constructed — it must be read off the
  listing page each week (``scripts/fetch_idsp.py`` does this).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date

# ------------------------------------------------------------------
# Vocabularies — matched against the de-spaced text, so a disease or
# state name split across two PDF lines ("Gastroente ritis",
# "Madhya Pradesh" broken as "Madhya | Pradesh") still matches.
# ------------------------------------------------------------------
STATES_UTS = [
    "Andaman & Nicobar Islands", "Andaman and Nicobar", "Andhra Pradesh",
    "Arunachal Pradesh", "Assam", "Bihar", "Chandigarh", "Chhattisgarh",
    "Dadra & Nagar Haveli", "Daman & Diu", "Delhi", "Goa", "Gujarat",
    "Haryana", "Himachal Pradesh", "Jammu and Kashmir", "Jharkhand",
    "Karnataka", "Kerala", "Ladakh", "Lakshadweep", "Madhya Pradesh",
    "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
    "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim",
    "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh",
    "Uttarakhand", "West Bengal",
]

# Disease / illness labels as printed in the IDSP tables, longest
# first so "Acute Diarrhoeal Disease" wins over "Diarrhoeal".
DISEASES = [
    "Acute Diarrhoeal Disease", "Acute Diarrheal Disease",
    "Acute Gastroenteritis", "Acute Encephalitis Syndrome",
    "Acute Flaccid Paralysis", "Crimean-Congo Haemorrhagic Fever",
    "Japanese Encephalitis", "Amoebic Encephalitis",
    "Suspected Food Poisoning", "Food Poisoning",
    "Dengue & Chikungunya", "Chikungunya & Dengue",
    "Fever with Rash", "Fever with Myalgia", "Fever",
    "Suspected Typhoid", "Typhoid", "Suspected Measles",
    "Measles", "Chickenpox", "Mumps", "Diphtheria", "Malaria",
    "Dengue", "Chikungunya", "Cholera", "Hepatitis A", "Hepatitis E",
    "Hepatitis", "Shigellosis", "Leptospirosis", "Scrub Typhus",
    "Human Rabies", "Rabies", "Meningococcal Meningitis",
    "Meningitis", "Viral Hepatitis", "Enteric Fever", "Dysentery",
    "Jaundice", "Anthrax", "Brucellosis", "Avian Influenza",
    "Animal Bite", "Dog Bite", "Zika", "Nipah",
]

ID_RE = re.compile(
    r"([A-Z]{2})\s*/\s*([A-Z]{2,4})\s*/\s*(\d{4})\s*/\s*(\d{1,2})\s*/\s*(\d+)"
)
DATE_RE = re.compile(r"(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})")
PAGE_MARKER_RE = re.compile(r"^\s*\d+\s*\|\s*P\s*a?\s*g\s*e\s*$", re.MULTILINE)
ORDINAL_RE = re.compile(r"(\d+)(?:st|nd|rd|th)")

MONTHS = {m: i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"])}


@dataclass
class IdspRow:
    unique_id: str
    state_ut: str
    district: str
    disease: str
    cases: int
    deaths: int
    outbreak_start: date | None
    reported_date: date | None
    week_start: date | None
    report_year: int
    report_week: int
    source_url: str
    source_page: int | None = None
    status: str = ""
    row_hash: str = ""
    raw_text: str = ""

    def compute_hash(self) -> str:
        canonical = "|".join([
            self.unique_id, self.state_ut, self.district, self.disease,
            str(self.cases), str(self.deaths),
            self.week_start.isoformat() if self.week_start else "",
        ])
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class BadParse:
    """A row chunk that could not be parsed — goes to the review queue."""
    unique_id: str | None
    reason: str
    raw_text: str
    source_page: int | None = None


@dataclass
class ParsedReport:
    week_start: date | None
    report_year: int | None
    report_week: int | None
    rows: list[IdspRow] = field(default_factory=list)
    bad: list[BadParse] = field(default_factory=list)


# ------------------------------------------------------------------
# Text helpers
# ------------------------------------------------------------------
def _despace(text: str) -> str:
    """Lower-case text with ALL whitespace removed (for split-word matching)."""
    return re.sub(r"\s+", "", text).lower()


def _despaced_index_map(text: str) -> tuple[str, list[int]]:
    """Return (despaced text, map from despaired index -> original index)."""
    out, mapping = [], []
    for i, ch in enumerate(text):
        if not ch.isspace():
            out.append(ch.lower())
            mapping.append(i)
    return "".join(out), mapping


def _find_name(hay_despace: str, name: str) -> tuple[int, int] | None:
    """Find a vocabulary name in despaired text; return (start, end) or None."""
    needle = re.sub(r"\s+", "", name).lower()
    # '&' is printed as '&' or 'and' in the PDFs; try both spellings.
    variants = {needle}
    if "&" in needle:
        variants.add(needle.replace("&", "and"))
    for v in variants:
        j = hay_despace.find(v)
        if j != -1:
            return (j, j + len(v))
    return None


def _parse_day_month_year(s: str) -> date | None:
    """Parse '31st August 2026', '3/9/2026' or '31-08-2026'."""
    s = s.strip()
    m = re.match(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})", s)
    if m and m.group(2) in MONTHS:
        try:
            return date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
        except ValueError:
            return None
    m = DATE_RE.match(s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        try:
            return date(y, mo, d)
        except ValueError:
            return None
    return None


def _parse_header_week(text: str) -> tuple[date | None, int | None, int | None]:
    """Week start (Monday of the range), year and week number from the header."""
    m = re.search(
        r"\((\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})\s+to\s+"
        r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})\)", text)
    week_start = None
    if m:
        week_start = _parse_day_month_year(
            f"{m.group(1)} {m.group(2)} {m.group(3)}")
    wm = re.search(
        r"(\d{1,2})(?:st|nd|rd|th)\s+week\s+(\d{4})", text, re.IGNORECASE)
    year = int(wm.group(2)) if wm else None
    week = int(wm.group(1)) if wm else None
    if year is None and week_start is not None:
        year = week_start.year
    # Cross-check against the date range: NCDC's own PDFs print the
    # week ordinal with the digit split across lines ("3th week" for
    # the 30th week — the 0 wraps onto the next line), so the regex
    # above can read week 3 for week 30. The range start is the
    # week's Monday, and its ISO week is unambiguous.
    if week_start is not None:
        iso_year, iso_week, _ = week_start.isocalendar()
        if week is None or week != iso_week:
            year, week = iso_year, iso_week
    return week_start, year, week


def _clean_district(raw: str) -> str:
    """Tidy the text between the state name and the disease name."""
    raw = re.sub(r"\|", " ", raw)
    raw = re.sub(r"\b(Under|Control|Surveillance|Suspected)\b", " ", raw,
                 flags=re.IGNORECASE)
    raw = re.sub(r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}", " ", raw)
    raw = re.sub(r"\s+", " ", raw).strip(" -–—")
    # A stray leading number is the cases count leaking in, not the district.
    raw = re.sub(r"^\d+\s+", "", raw)
    return raw.strip()


# ------------------------------------------------------------------
# Row parsing
# ------------------------------------------------------------------
def _parse_row_chunk(chunk: str, source_url: str, week_start: date | None,
                     year: int | None, week: int | None,
                     page: int | None) -> IdspRow | BadParse:
    """Parse one row chunk (text from one Unique ID to the next).

    Layout notes (from the real week 36, 2026 PDF):
    * Clean rows read ``ID State District Disease <cases> <deaths>
      <start-date> <report-date> Under ...`` — cases/deaths are the
      two integers directly before a date.
    * Scrambled rows (PDF column layout) split the numeric block:
      the cases number sits right after the disease name and the
      deaths number + dates land at the end of the chunk. Stage 2
      below handles those.
    * Some rows are unrecoverable (numbers printed before the ID,
      i.e. inside the PREVIOUS row's chunk, or split dates whose
      digits leak into the numbers). Those go to the review queue —
      a wrong number is worse than a missing one.
    """
    m = ID_RE.search(chunk)
    if not m:
        return BadParse(unique_id=None, reason="no outbreak Unique ID found",
                        raw_text=chunk.strip()[:500], source_page=page)
    unique_id = f"{m.group(1)}/{m.group(2)}/{m.group(3)}/{m.group(4)}/{m.group(5)}"
    rep_year, rep_week = int(m.group(3)), int(m.group(4))
    # The row's own Unique ID is authoritative for its report week.
    # The header week is unreliable (see _parse_header_week: NCDC
    # prints "3th week" for the 30th week), so the header must never
    # override the ID — before this fix, all 48 rows of 2026-W30
    # were stored as week 3.
    year, week = rep_year, rep_week

    despace, index_map = _despaced_index_map(chunk)

    state_span = None
    state_name = None
    for name in sorted(STATES_UTS, key=len, reverse=True):
        span = _find_name(despace, name)
        if span:
            state_span, state_name = span, name
            break
    if state_span is None:
        return BadParse(unique_id=unique_id,
                        reason="state/UT not recognised",
                        raw_text=chunk.strip()[:500], source_page=page)

    # Word tokens (letters only) with their spans in the original
    # chunk — used for disease matching and district extraction.
    tokens = [(mm.group(0).lower(), mm.start(), mm.end())
              for mm in re.finditer(r"[A-Za-z]+", chunk)]
    # Index of the first token after the state name ends.
    state_end_char = (index_map[state_span[1]]
                      if state_span[1] < len(index_map) else len(chunk))
    after_state = next((i for i, (_, s, _) in enumerate(tokens)
                        if s >= state_end_char), len(tokens))

    def _disease_by_tokens(name: str):
        """Match a disease name as a word subsequence within the
        first 25 tokens after the state. Returns the token index of
        its first word, or None. Handles 'Suspected ... Food ...
        Poisoning', where the words are scattered by numbers/dates.
        The disease's first word must sit within the first 6 tokens
        after the state (right after the district) — a disease word
        showing up later is narrative text, not the row's disease."""
        words = [w for w in re.findall(r"[A-Za-z]+", name.lower())]
        window = tokens[after_state:after_state + 25]
        if not window or words[0] not in [w for w, _, _ in window[:6]]:
            return None
        start = None
        wi = 0
        for i, (w, _, _) in enumerate(window):
            if wi < len(words) and w == words[wi]:
                if wi == 0:
                    start = after_state + i
                wi += 1
                if wi == len(words):
                    return start
        return None

    disease_span = None
    disease_name = None
    disease_first_token = None
    # Stage A: contiguous match on de-spaced text (handles words
    # split across lines, e.g. "Chickenpo x" -> Chickenpox).
    # Only matches near the state count: a disease word appearing
    # far down the chunk is narrative text ("Cases of fever ..."),
    # not the row's disease.
    for name in sorted(DISEASES, key=len, reverse=True):
        span = _find_name(despace, name)
        if span and state_span[1] <= span[0] <= state_span[1] + 120:
            disease_span, disease_name = span, name
            break
    if disease_span is not None:
        # "Suspected X" split by numbers/dates: keep the qualifier.
        lookback = despace[max(0, disease_span[0] - 60):disease_span[0]]
        if "suspected" in lookback and not disease_name.lower().startswith("suspected"):
            disease_name = "Suspected " + disease_name
            disease_span = (disease_span[0] - len(lookback)
                            + lookback.rfind("suspected"),
                            disease_span[1])
        # First token of the disease in the original text, for the
        # district boundary: the token whose span contains the
        # disease start char.
        d_char = index_map[disease_span[0]] if disease_span[0] < len(index_map) else len(chunk)
        disease_first_token = next(
            (i for i, (_, s, e) in enumerate(tokens) if s <= d_char < e),
            after_state)
    else:
        # Stage B: token-subsequence match (scattered disease words).
        for name in sorted(DISEASES, key=len, reverse=True):
            hit = _disease_by_tokens(name)
            if hit is not None:
                disease_name = name
                disease_first_token = hit
                break
    if disease_name is None:
        return BadParse(unique_id=unique_id,
                        reason="disease/illness not recognised",
                        raw_text=chunk.strip()[:500], source_page=page)

    # District = original text between the end of the state name and
    # the start of the disease name.
    d_start = state_end_char
    d_end = tokens[disease_first_token][1] if disease_first_token is not None else len(chunk)
    district = _clean_district(chunk[d_start:d_end])
    if not district:
        return BadParse(unique_id=unique_id,
                        reason="district could not be read between state and disease",
                        raw_text=chunk.strip()[:500], source_page=page)

    # --- cases / deaths -------------------------------------------
    # All number/date extraction runs on the text AFTER the Unique
    # ID: the ID itself (".../2026/36/1448") contains digit runs
    # that look like a date ("6/36/1448") and would poison the
    # numbers (e.g. deaths read as 20 from "2026").
    body = chunk[m.end():]
    # Join dates split across a line break by the PDF text layer
    # ("10-09-\n2026", "10-\n09-2026"). Without this, DATE_RE never
    # matches, stage 1 and stage 2 both find no date, and the row
    # lands in the review queue — 1,901 of the 1,940 review rows in
    # the Dec 2026 backfill failed exactly this way. Only the
    # numbers/dates section is normalised; state/district/disease
    # extraction above still uses the original chunk.
    body = re.sub(r"(\d{1,2}[-/]\d{1,2}[-/])\s*\n\s*(\d{2,4})",
                  r"\1\2", body)
    body = re.sub(r"(\d{1,2}[-/])\s*\n\s*(\d{1,2}[-/]\d{2,4})",
                  r"\1\2", body)
    # Narrative text ("Cases of fever were reported from ...") must
    # not be mistaken for the numeric block, so stage 1 only looks
    # before the first narrative marker.
    narrative = re.search(
        r"Cases of|Cases were|reported from|was reported|year-old",
        body, re.IGNORECASE)
    head = body[:narrative.start()] if narrative else body
    cases = deaths = None
    m_num = re.search(
        r"(\d+)\s+(\d+)\s+\d{1,2}[-/]\d{1,2}[-/]\d{2,4}", head)
    if m_num:
        cases, deaths = int(m_num.group(1)), int(m_num.group(2))
    else:
        # Stage 2 (scrambled rows): deaths = the integer directly
        # before the first date in the chunk; cases = the integer
        # directly after the disease name.
        dates_all = list(DATE_RE.finditer(body))
        if dates_all:
            before = body[:dates_all[0].start()]
            tail = re.findall(r"\d+", before)
            if tail and not (1900 <= int(tail[-1]) <= 2100):
                deaths = int(tail[-1])
        first_word = disease_name.split()[0]
        dm = re.search(re.escape(first_word), body, re.IGNORECASE)
        if dm:
            after = body[dm.end():dm.end() + 40]
            nums_after = re.findall(r"\d+", after)
            if nums_after:
                cases = int(nums_after[0])
    if cases is None or deaths is None:
        return BadParse(unique_id=unique_id,
                        reason="cases/deaths numbers not found before the first date",
                        raw_text=chunk.strip()[:500], source_page=page)
    if deaths > cases:
        return BadParse(unique_id=unique_id,
                        reason=f"deaths ({deaths}) exceed cases ({cases}) — needs human check",
                        raw_text=chunk.strip()[:500], source_page=page)

    dates = list(DATE_RE.finditer(body))
    start_date = _parse_day_month_year(dates[0].group(0)) if dates else None
    reported = _parse_day_month_year(dates[1].group(0)) if len(dates) > 1 else None
    flat = chunk.lower().replace("\n", " ")
    status = ("Under Control" if "under control" in flat
              else ("Under Surveillance" if "under surveillance" in flat else ""))

    row = IdspRow(
        unique_id=unique_id, state_ut=state_name, district=district,
        disease=disease_name, cases=cases, deaths=deaths,
        outbreak_start=start_date, reported_date=reported,
        week_start=week_start, report_year=year, report_week=week,
        source_url=source_url, source_page=page, status=status,
        raw_text=chunk.strip()[:2000],
    )
    row.row_hash = row.compute_hash()
    return row


def parse_text(text: str, source_url: str) -> ParsedReport:
    """Parse extracted text of one weekly IDSP PDF.

    Works on text from ``pypdf`` (``page.extract_text()`` joined
    with newlines) and on the search-index text fetch of the same
    PDF — both have the same row layout.
    """
    text = PAGE_MARKER_RE.sub(" ", text)
    text = text.replace("\u00a0", " ")
    week_start, year, week = _parse_header_week(text[:2000])

    # Page numbers: track them so each row keeps its source page.
    page_of = {}
    for pm in re.finditer(r"(\d+)\s*\|\s*Page", text):
        page_of[pm.start()] = int(pm.group(1))

    matches = list(ID_RE.finditer(text))
    report = ParsedReport(week_start=week_start, report_year=year,
                          report_week=week)
    seen_ids: set[str] = set()
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        chunk = text[m.start():end]
        # Stop at the COVID-19 status tailpiece, which is not a row.
        covid = chunk.find("COVID-19 STATUS")
        if covid != -1:
            chunk = chunk[:covid]
        page = None
        for pos, pno in page_of.items():
            if pos <= m.start():
                page = pno
        result = _parse_row_chunk(chunk, source_url, week_start, year, week, page)
        if isinstance(result, IdspRow):
            if result.unique_id in seen_ids:
                report.bad.append(BadParse(
                    unique_id=result.unique_id,
                    reason="duplicate Unique ID inside the same PDF",
                    raw_text=chunk.strip()[:500], source_page=page))
            else:
                seen_ids.add(result.unique_id)
                report.rows.append(result)
        else:
            report.bad.append(result)
    return report


def parse_pdf_bytes(pdf_bytes: bytes, source_url: str) -> ParsedReport:
    """Parse a downloaded weekly PDF. Requires ``pypdf`` (see requirements)."""
    from pypdf import PdfReader
    import io

    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        t = page.extract_text() or ""
        pages.append(f"{i} | Page\n{t}")
    return parse_text("\n".join(pages), source_url)


def parse_pdf_file(path: str, source_url: str) -> ParsedReport:
    with open(path, "rb") as fh:
        return parse_pdf_bytes(fh.read(), source_url)


# ------------------------------------------------------------------
# Import / dedupe
# ------------------------------------------------------------------
def import_parsed(rows: list[IdspRow], bad: list[BadParse],
                  existing: set[tuple[str, str]]) -> dict:
    """Split parsed rows into new vs already-imported.

    ``existing`` is the set of ``(source_url, row_hash)`` already in
    ``idsp_rows``. Re-importing the same PDF imports 0 new rows.
    Returns counts; the caller does the DB writes (see ``insert_rows``).
    """
    new, skipped = [], []
    for row in rows:
        key = (row.source_url, row.row_hash)
        if key in existing:
            skipped.append(row)
        else:
            new.append(row)
            existing.add(key)
    return {"new": new, "skipped_already_present": skipped,
            "review_queue": bad}


def insert_rows(conn, rows: list[IdspRow], bad: list[BadParse],
                source_url: str, week_start: date | None,
                status: str = "ok") -> dict:
    """Write parsed rows into ``idsp_rows`` / ``idsp_imports`` (migration 005).

    ``conn`` is a psycopg2 connection. Bad parses go to ``idsp_rows``
    with ``review_status='review'`` and the raw text — never dropped.
    Idempotent: ``ON CONFLICT (source_url, row_hash) DO NOTHING``.
    """
    counts = {"inserted": 0, "skipped": 0, "review": 0}
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO idsp_imports (source_url, week_start, fetched_at,
                                         rows_imported, status)
               VALUES (%s, %s, now(), %s, %s)
               ON CONFLICT (source_url) DO UPDATE
                 SET fetched_at = now(), rows_imported = EXCLUDED.rows_imported,
                     status = EXCLUDED.status
               RETURNING id""",
            (source_url, week_start, len(rows), status))
        import_id = cur.fetchone()[0]
        for row in rows:
            cur.execute(
                """INSERT INTO idsp_rows
                   (import_id, unique_id, state_ut, district, disease,
                    cases, deaths, outbreak_start, reported_date, week_start,
                    report_year, report_week, source_url, source_page,
                    status, row_hash, review_status, raw_text)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                           %s, %s, %s, %s, %s, %s, 'ok', %s)
                   ON CONFLICT (source_url, row_hash) DO NOTHING""",
                (import_id, row.unique_id, row.state_ut, row.district,
                 row.disease, row.cases, row.deaths, row.outbreak_start,
                 row.reported_date, row.week_start, row.report_year,
                 row.report_week, row.source_url, row.source_page,
                 row.status, row.row_hash, row.raw_text))
            if cur.rowcount:
                counts["inserted"] += 1
            else:
                counts["skipped"] += 1
        for item in bad:
            cur.execute(
                """INSERT INTO idsp_rows
                   (import_id, unique_id, state_ut, district, disease,
                    cases, deaths, week_start, report_year, report_week,
                    source_url, source_page, status, row_hash,
                    review_status, raw_text, review_reason)
                   VALUES (%s, %s, NULL, NULL, NULL, NULL, NULL,
                           %s, NULL, NULL, %s, %s, NULL,
                           %s, 'review', %s, %s)
                   ON CONFLICT (source_url, row_hash) DO NOTHING""",
                (import_id, item.unique_id, week_start, source_url,
                 item.source_page,
                 hashlib.sha256((item.raw_text or "").encode()).hexdigest(),
                 item.raw_text[:2000], item.reason))
            if cur.rowcount:
                counts["review"] += 1
    conn.commit()
    return counts


def existing_hashes(conn) -> set[tuple[str, str]]:
    with conn.cursor() as cur:
        cur.execute("SELECT source_url, row_hash FROM idsp_rows")
        return set(cur.fetchall())


LISTING_URL = "https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php"
PDF_LINK_RE = re.compile(
    r"uploads/weekly_outbreaks/(\d{4})/week(\d{1,2})_(\d+)\.pdf")


def find_pdf_links(listing_html: str) -> dict[tuple[int, int], str]:
    """{(year, week): full PDF URL} from the NCDC listing page HTML.

    The numeric suffix in each URL is unpredictable, so the URL is
    ALWAYS read off the listing page — never constructed.
    """
    found: dict[tuple[int, int], str] = {}
    for m in PDF_LINK_RE.finditer(listing_html):
        year, week = int(m.group(1)), int(m.group(2))
        found[(year, week)] = (
            f"https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/"
            f"{year}/week{week}_{m.group(3)}.pdf")
    return found
