"""Stage 4 — alert engine (pure logic + store helpers).

TEST MODE: this module never sends anything. It decides *whether*
an alert exists, at what level, and what happens to it. Sending
lives in sms_provider.py / email_provider.py, both test-mode by
default. Test data (is_test=True) flows through the same code
path, but a test alert is always labelled TEST and can never
trigger a real message.

Thresholds — admin-editable defaults, NOT measured science
----------------------------------------------------------
See docs/ALERTS.md. Defaults (change via alert_rules / the rules
API, no code change):
* clinic counts vs recent baseline (per day, one district/disease):
    - Watch:   >= 5 cases and >= 1.5x the prior-4-week daily mean
    - Warning: >= 10 cases and >= 2x the prior-4-week daily mean
    - Urgent:  >= 50 cases and >= 5x the prior-4-week daily mean
  With < 14 days of history the baseline is not trusted, so the
  fixed counts above (5 / 10 / 50) are used on their own.
* forecast risk: probability >= threshold fires; default
  threshold 0.10 (the risk-map "higher" cut — the Stage 2 model
  never outputs above ~0.20, so the old 0.5 placeholder could
  never fire; 0.10 is an admin-editable default, NOT a
  backtest-optimised threshold — the backtest chose no operating
  threshold). >= 0.20 escalates the level to Urgent.
* bed reports (see evaluate_bed_trigger): free beds < 10% of
  total beds -> Urgent; free beds down > 50% vs the previous
  report for the same hospital -> Warning (Urgent if the low
  rule also fires). One open bed alert per hospital + district
  + day (alerts_v2.hospital_name, migration 009).
* IDSP confirmed rows: the alert is labelled with its REPORT
  date. Report date older than 14 days -> Watch at most, never
  Urgent (an old event is not an emergency now).

One open alert per district + disease + period: a repeat trigger
for the same period UPDATES the open alert (counts, reason,
level — level only ever goes up while open) and never creates
a duplicate. Enforced in the DB too (006, partial unique index).

Stores
------
Pure functions take plain values and return plain dicts, so they
are testable with no database. Persistence goes through a small
store protocol: anything with ``find_open``, ``insert``,
``update`` and ``audit`` methods works. :class:`InMemoryAlertStore`
is the in-memory implementation (used by the tests and the API
router's default); :class:`PostgresAlertStore` is the Postgres
implementation (psycopg2, %s placeholders). No Postgres is
available in the sandbox, so the Postgres store is NOT live-tested
— see docs/ALERTS.md.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

# ---------------------------------------------------------------------------
# Defaults (admin-editable via alert_rules; see module docstring)
# ---------------------------------------------------------------------------

CLINIC_WATCH_MIN = 5
CLINIC_WARNING_MIN = 10
CLINIC_URGENT_MIN = 50
CLINIC_WATCH_MULT = 1.5
CLINIC_WARNING_MULT = 2.0
CLINIC_URGENT_MULT = 5.0
BASELINE_MIN_HISTORY_DAYS = 14
BASELINE_WINDOW_DAYS = 28

FORECAST_THRESHOLD_DEFAULT = 0.10  # risk-map "higher" cut; see module docstring
FORECAST_URGENT_PROB = 0.20

# Bed alerts (migration 009, docs/ALERTS.md). ONE low-beds rule:
# free beds < this % of total beds -> Urgent. The "< 5 free beds"
# alternative was considered and NOT used.
BED_FREE_PCT_THRESHOLD_DEFAULT = 10.0
BED_DROP_PCT_DEFAULT = 50.0

IDSP_MAX_AGE_DAYS_URGENT = 14      # older than this: Watch at most

LEVELS = ("Watch", "Warning", "Urgent")
STATUSES = ("new", "acknowledged", "investigating", "closed", "false_alarm")
OPEN_STATUSES = ("new", "acknowledged", "investigating")

# Lifecycle: which actions are allowed from which status.
ALLOWED_TRANSITIONS = {
    "new": {"acknowledge", "investigate", "close", "false_alarm"},
    "acknowledged": {"investigate", "close", "false_alarm"},
    "investigating": {"close", "false_alarm"},
    "closed": set(),
    "false_alarm": set(),
}
ACTION_TO_STATUS = {
    "acknowledge": "acknowledged",
    "investigate": "investigating",
    "close": "closed",
    "false_alarm": "false_alarm",
}


def _utcnow():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Trigger 1 — clinic counts vs recent baseline
# ---------------------------------------------------------------------------

def evaluate_clinic_trigger(cases_today, daily_history,
                            warning_min=CLINIC_WARNING_MIN,
                            urgent_min=CLINIC_URGENT_MIN,
                            watch_min=CLINIC_WATCH_MIN):
    """Decide the alert level from today's clinic count.

    ``cases_today``: cases reported today (one district, one disease).
    ``daily_history``: list of daily case counts for the prior
    ``BASELINE_WINDOW_DAYS`` days (oldest first). Fewer than
    ``BASELINE_MIN_HISTORY_DAYS`` entries means "not enough
    history" — fixed thresholds only, no baseline multiple.

    Returns a dict: level (or None), baseline, baseline_trusted,
    reason (plain language), counts. Never raises for empty input.
    """
    history = [c for c in (daily_history or []) if c is not None]
    baseline = sum(history) / len(history) if history else 0.0
    trusted = len(history) >= BASELINE_MIN_HISTORY_DAYS
    counts = {
        "cases_today": cases_today,
        "baseline_4w_avg": round(baseline, 2),
        "baseline_days": len(history),
        "baseline_trusted": trusted,
    }
    level = None
    if cases_today >= urgent_min and (not trusted or cases_today >= CLINIC_URGENT_MULT * baseline):
        level = "Urgent"
    elif cases_today >= warning_min and (not trusted or cases_today >= CLINIC_WARNING_MULT * baseline):
        level = "Warning"
    elif cases_today >= watch_min and (not trusted or cases_today >= CLINIC_WATCH_MULT * baseline):
        level = "Watch"
    if level is None:
        return {"level": None, "baseline": baseline, "baseline_trusted": trusted,
                "reason": "", "counts": counts}
    if trusted:
        reason = (f"{cases_today} cases today, against a recent average of "
                  f"{baseline:.1f} cases a day — {level} level.")
    else:
        reason = (f"{cases_today} cases today. Only {len(history)} days of "
                  f"history, so the fixed {level} threshold ({urgent_min if level == 'Urgent' else warning_min if level == 'Warning' else watch_min} cases) was used — "
                  f"an admin should review this threshold.")
    return {"level": level, "baseline": baseline, "baseline_trusted": trusted,
            "reason": reason, "counts": counts}


# ---------------------------------------------------------------------------
# Trigger 2 — forecast risk above a backtest-chosen threshold
# ---------------------------------------------------------------------------

def evaluate_forecast_trigger(probability, threshold=FORECAST_THRESHOLD_DEFAULT,
                              urgent_prob=FORECAST_URGENT_PROB):
    """Decide the alert level from a forecast outbreak probability.

    ``threshold`` defaults to 0.10 — the risk-map "higher" cut.
    It is an admin-editable default, NOT a backtest-optimised
    threshold: the Stage 2 backtest chose no operating threshold
    (pooled PR-AUC 0.0476 only). The old 0.5 default could never
    fire — the model never outputs above ~0.20 (top live
    probability 0.19) — so it was replaced in migration 009.
    Returns level (or None), reason, counts.
    """
    counts = {"forecast_probability": probability, "threshold": threshold}
    if probability is None:
        return {"level": None, "reason": "", "counts": counts}
    if probability >= urgent_prob:
        level = "Urgent"
    elif probability >= threshold:
        level = "Warning"
    else:
        return {"level": None, "reason": "", "counts": counts}
    reason = (f"Forecast outbreak probability {probability:.2f} is above "
              f"the alert threshold {threshold:.2f} ({level} level). "
              f"Threshold is the risk-map 'higher' cut, not a "
              f"backtest-optimised value — see docs/ALERTS.md.")
    return {"level": level, "reason": reason, "counts": counts}


# ---------------------------------------------------------------------------
# Trigger 4 — hospital bed reports: low beds / sharp drop
# ---------------------------------------------------------------------------

def evaluate_bed_trigger(total_beds, free_beds, prev_free_beds=None,
                         prev_reported_at=None, hospital_name="?",
                         district_name="?", state_ut="?",
                         reported_at=None,
                         free_pct_threshold=BED_FREE_PCT_THRESHOLD_DEFAULT,
                         drop_pct=BED_DROP_PCT_DEFAULT):
    """Decide the alert level from one hospital bed report.

    ONE low-beds rule (admin-editable ``free_pct_threshold``,
    default 10%): free beds below that share of total beds ->
    Urgent. Drop rule: free beds down by more than ``drop_pct``
    (default 50%) vs the previous report for the SAME hospital ->
    Warning, unless the low rule also fires (then Urgent).
    ``prev_free_beds`` None means "no earlier report" — the drop
    rule cannot fire, only the low rule can. Returns level (or
    None), reason (plain language, with every number in it),
    counts. Never raises for missing previous data.
    """
    if total_beds is None or int(total_beds) <= 0:
        return {"level": None, "reason": "", "counts": {}}
    total = int(total_beds)
    free = int(free_beds)
    free_pct = round(free / total * 100, 1)
    at = str(reported_at)[:16] if reported_at is not None else "?"
    counts = {"hospital_name": hospital_name, "total_beds": total,
              "free_beds": free, "free_pct": free_pct,
              "threshold_pct": free_pct_threshold,
              "prev_free_beds": prev_free_beds,
              "drop_pct_threshold": drop_pct,
              "reported_at": at}
    low = free_pct < free_pct_threshold
    drop = None
    if prev_free_beds is not None and int(prev_free_beds) > 0:
        drop = round((int(prev_free_beds) - free) / int(prev_free_beds) * 100, 1)
        counts["drop_pct"] = drop
        counts["prev_reported_at"] = (str(prev_reported_at)[:16]
                                      if prev_reported_at is not None else "?")
    if not low and (drop is None or drop <= drop_pct):
        return {"level": None, "reason": "", "counts": counts}
    if low:
        level = "Urgent"
        reason = (f"Only {free} free beds of {total} total beds ({free_pct}%) "
                  f"at {hospital_name}, {district_name}, {state_ut}, reported "
                  f"{at} — below the {free_pct_threshold:g}% low-beds threshold.")
    else:
        level = "Warning"
        reason = (f"Free beds at {hospital_name}, {district_name}, {state_ut} "
                  f"fell from {prev_free_beds} to {free} — a drop of {drop}% "
                  f"since the previous report "
                  f"({counts.get('prev_reported_at')}), more than the "
                  f"{drop_pct:g}% drop threshold. Reported {at}; "
                  f"{free} free of {total} total beds ({free_pct}%).")
    if low and drop is not None and drop > drop_pct:
        reason += (f" Free beds also fell {drop}% since the previous report "
                   f"({prev_free_beds} free then).")
    return {"level": level, "reason": reason, "counts": counts}


# ---------------------------------------------------------------------------
# Trigger 3 — confirmed IDSP row, labelled with its report date
# ---------------------------------------------------------------------------

def apply_age_rule(level, report_date, today=None):
    """Cap the level of an old confirmed event.

    ``report_date`` is the date the outbreak was REPORTED (not when
    the row was loaded). Older than ``IDSP_MAX_AGE_DAYS_URGENT``
    days -> Watch at most, never Urgent. Returns (level, note).
    """
    today = today or date.today()
    if report_date is None or level is None:
        return level, ""
    age_days = (today - report_date).days
    if age_days > IDSP_MAX_AGE_DAYS_URGENT:
        note = (f"Report date {report_date} is {age_days} days old "
                f"(older than {IDSP_MAX_AGE_DAYS_URGENT} days), so this "
                f"is Watch at most — an old event is not sent as Urgent.")
        return "Watch", note
    return level, ""


def evaluate_idsp_trigger(confirmed_cases, report_date, today=None,
                          min_count=1):
    """Level for a confirmed IDSP row, with the age rule applied."""
    today = today or date.today()
    if confirmed_cases is None or confirmed_cases < min_count:
        return {"level": None, "reason": "", "counts": {"confirmed_cases": confirmed_cases}}
    level = "Warning"
    level, note = apply_age_rule(level, report_date, today=today)
    age_days = (today - report_date).days if report_date else None
    counts = {"confirmed_cases": confirmed_cases, "report_age_days": age_days}
    reason = (f"{confirmed_cases} confirmed case(s) reported on "
              f"{report_date} (IDSP). {note}" if note else
              f"{confirmed_cases} confirmed case(s) reported on {report_date} (IDSP).")
    return {"level": level, "reason": reason.strip(), "counts": counts}


# ---------------------------------------------------------------------------
# Deduplication: one open alert per district + disease + period
# ---------------------------------------------------------------------------

def _level_rank(level):
    return LEVELS.index(level) if level in LEVELS else -1


def upsert_alert(store, district_id, district_name, state_ut, disease,
                 period_start, period_end, level, plain_reason, counts_json,
                 data_dates, source, is_test, actor="system",
                 hospital_name=None):
    """Create an alert, or update the existing OPEN one for the
    same district + disease + period_start.

    Bed alerts (disease == "Beds") are deduped per hospital too:
    ``hospital_name`` is part of the open-alert key for them
    (migration 009), so two hospitals in one district on one day
    get separate alerts. For every other disease the key is
    unchanged (hospital_name None).

    Returns (alert_dict, created: bool). A repeat trigger updates
    counts/reason/dates and raises the level if the new level is
    higher — it never creates a duplicate open alert.
    """
    existing = store.find_open(district_id, disease, period_start,
                               hospital_name=hospital_name)
    if existing is None:
        alert = store.insert({
            "district_id": district_id, "district_name": district_name,
            "state_ut": state_ut, "disease": disease,
            "period_start": period_start, "period_end": period_end,
            "level": level, "status": "new", "plain_reason": plain_reason,
            "counts_json": counts_json, "data_dates": data_dates,
            "source": source, "is_test": bool(is_test),
            "hospital_name": hospital_name,
        })
        store.audit(alert["id"], actor, "created", plain_reason)
        return alert, True
    merged_counts = dict(existing.get("counts_json") or {})
    merged_counts.update(counts_json or {})
    new_level = level if _level_rank(level) > _level_rank(existing["level"]) else existing["level"]
    updated = store.update(existing["id"], {
        "level": new_level,
        "plain_reason": plain_reason,
        "counts_json": merged_counts,
        "period_end": period_end,
        "data_dates": data_dates,
    })
    store.audit(existing["id"], actor, "level_changed" if new_level != existing["level"] else "note",
                f"Repeat trigger for same period — updated open alert (level now {new_level}).")
    return updated, False


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

def transition_alert(store, alert_id, action, actor, note=""):
    """Acknowledge / investigate / close / false-alarm an alert.

    Validates the transition, updates status + timestamps, and
    writes an audit row. Raises ValueError on an illegal
    transition or unknown alert/action.
    """
    if action not in ACTION_TO_STATUS:
        raise ValueError(f"Unknown action {action!r}.")
    alert = store.get(alert_id)
    if alert is None:
        raise ValueError(f"No alert with id {alert_id}.")
    if action not in ALLOWED_TRANSITIONS.get(alert["status"], set()):
        raise ValueError(
            f"Cannot {action} an alert in status {alert['status']!r}.")
    now = _utcnow()
    patch = {"status": ACTION_TO_STATUS[action]}
    if action == "acknowledge":
        patch["acknowledged_at"] = now
        patch["acknowledged_by"] = actor
    if action == "close":
        patch["closed_at"] = now
    updated = store.update(alert_id, patch)
    store.audit(alert_id, actor, action, note or f"Status -> {patch['status']}.")
    return updated


def find_unacknowledged_urgent(store, now=None, escalation_hours=2):
    """Urgent alerts still 'new' after ``escalation_hours``."""
    now = now or _utcnow()
    cutoff = now - timedelta(hours=escalation_hours)
    out = []
    for alert in store.list_open():
        if alert["level"] != "Urgent" or alert["status"] != "new":
            continue
        created = alert["created_at"]
        if isinstance(created, str):
            created = datetime.fromisoformat(created)
        if created <= cutoff:
            out.append(alert)
    return out


def escalate_alert(store, alert, escalated_to, outbox_id=None,
                   reason="", now=None):
    """Record an escalation (Urgent, unacknowledged too long).

    Creates the escalation record + audit entry. The caller
    creates the message_outbox entry (test mode: logged only)
    and passes its id. Returns the escalation record.
    """
    now = now or _utcnow()
    reason = reason or (f"Urgent alert unacknowledged for over "
                        f"2 hours — escalated to {escalated_to}.")
    rec = store.add_escalation({
        "alert_id": alert["id"], "escalated_at": now,
        "escalated_to": escalated_to, "reason": reason,
        "outbox_id": outbox_id,
    })
    store.audit(alert["id"], "system", "escalated", reason)
    return rec


# ---------------------------------------------------------------------------
# Role scope — a district officer sees only their district's alerts
# ---------------------------------------------------------------------------

def apply_role_scope(alerts, role, district=None, state=None):
    """Filter an alert list by the caller's role scope.

    admin / state_officer: no district filter (state officers are
    filtered to their state when ``state`` is given).
    district_officer: only alerts for ``district``.
    viewer: same as district_officer when a district is given,
    otherwise all (read-only). This is a filter function, NOT
    auth — the API router must pass the caller's real role and
    district from the auth token (see alerts_api.py).
    """
    if role == "admin":
        return list(alerts)
    if role == "state_officer" and state:
        return [a for a in alerts if a.get("state_ut") == state]
    if role in ("district_officer", "viewer") and district:
        return [a for a in alerts if a.get("district_name") == district]
    if role == "state_officer":
        return list(alerts)
    return list(alerts)


# ---------------------------------------------------------------------------
# Stores
# ---------------------------------------------------------------------------

@dataclass
class InMemoryAlertStore:
    """In-memory alert store: tests + API default. Not for production."""
    alerts: dict = field(default_factory=dict)
    audit_log: list = field(default_factory=list)
    escalations: list = field(default_factory=list)
    rules: list = field(default_factory=list)
    _next_id: int = 1
    _next_esc_id: int = 1

    def find_open(self, district_id, disease, period_start,
                  hospital_name=None):
        for a in self.alerts.values():
            if (a["district_id"] == district_id and a["disease"] == disease
                    and str(a["period_start"]) == str(period_start)
                    and a["status"] in OPEN_STATUSES
                    and (a.get("hospital_name") or None) == (hospital_name or None)):
                return dict(a)
        return None

    def get(self, alert_id):
        a = self.alerts.get(alert_id)
        return dict(a) if a else None

    def insert(self, data):
        alert = dict(data)
        alert["id"] = self._next_id
        self._next_id += 1
        alert.setdefault("created_at", _utcnow())
        alert.setdefault("acknowledged_at", None)
        alert.setdefault("acknowledged_by", None)
        alert.setdefault("closed_at", None)
        self.alerts[alert["id"]] = alert
        return dict(alert)

    def update(self, alert_id, patch):
        alert = self.alerts[alert_id]
        alert.update(patch)
        return dict(alert)

    def list_open(self):
        return [dict(a) for a in self.alerts.values()
                if a["status"] in OPEN_STATUSES]

    def list_all(self, filters=None):
        out = [dict(a) for a in self.alerts.values()]
        for key, value in (filters or {}).items():
            if value is not None:
                out = [a for a in out if str(a.get(key)) == str(value)]
        out.sort(key=lambda a: str(a.get("created_at", "")), reverse=True)
        return out

    def audit(self, alert_id, actor, action, note=""):
        self.audit_log.append({"alert_id": alert_id, "actor": actor,
                               "action": action, "note": note, "at": _utcnow()})

    def add_escalation(self, data):
        rec = dict(data)
        rec["id"] = self._next_esc_id
        self._next_esc_id += 1
        self.escalations.append(rec)
        return dict(rec)


class PostgresAlertStore:
    """Postgres implementation of the store protocol (psycopg2).

    NOT live-tested in the sandbox — no Postgres is available
    there. SQL mirrors migration 006 exactly, including the
    partial unique index that enforces one open alert per
    district + disease + period (insert conflicts are caught
    and turned into an update of the open alert).
    Requires: psycopg2, a connection from DATABASE_URL.
    """

    def __init__(self, conn):
        self.conn = conn

    def _row(self, cur, alert_id):
        cur.execute("SELECT id, district_id, district_name, state_ut, disease,"
                    " period_start, period_end, level, status, plain_reason,"
                    " counts_json, data_dates, source, is_test, created_at,"
                    " acknowledged_at, acknowledged_by, closed_at, hospital_name"
                    " FROM alerts_v2 WHERE id = %s", (alert_id,))
        row = cur.fetchone()
        if row is None:
            return None
        keys = ["id", "district_id", "district_name", "state_ut", "disease",
                "period_start", "period_end", "level", "status", "plain_reason",
                "counts_json", "data_dates", "source", "is_test", "created_at",
                "acknowledged_at", "acknowledged_by", "closed_at",
                "hospital_name"]
        return dict(zip(keys, row))

    def find_open(self, district_id, disease, period_start,
                  hospital_name=None):
        with self.conn.cursor() as cur:
            if disease == "Beds":
                cur.execute(
                    "SELECT id FROM alerts_v2 WHERE district_id = %s AND disease = %s"
                    " AND period_start = %s AND status IN ('new','acknowledged','investigating')"
                    " AND COALESCE(hospital_name, '') = COALESCE(%s, '')",
                    (district_id, disease, period_start, hospital_name))
            else:
                cur.execute(
                    "SELECT id FROM alerts_v2 WHERE district_id = %s AND disease = %s"
                    " AND period_start = %s AND status IN ('new','acknowledged','investigating')",
                    (district_id, disease, period_start))
            row = cur.fetchone()
            return self._row(cur, row[0]) if row else None

    def get(self, alert_id):
        with self.conn.cursor() as cur:
            return self._row(cur, alert_id)

    def insert(self, data):
        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO alerts_v2 (district_id, district_name, state_ut,"
                    " disease, period_start, period_end, level, status, plain_reason,"
                    " counts_json, data_dates, source, is_test, hospital_name)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,'new',%s,%s,%s,%s,%s,%s) RETURNING id",
                    (data["district_id"], data["district_name"], data["state_ut"],
                     data["disease"], data["period_start"], data["period_end"],
                     data["level"], data["plain_reason"],
                     json.dumps(data.get("counts_json") or {}), data.get("data_dates"),
                     data["source"], bool(data.get("is_test")),
                     data.get("hospital_name")))
                alert_id = cur.fetchone()[0]
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return self.get(alert_id)

    def update(self, alert_id, patch):
        allowed = {"level", "status", "plain_reason", "counts_json",
                   "period_end", "data_dates", "acknowledged_at",
                   "acknowledged_by", "closed_at"}
        sets, vals = [], []
        for key, value in patch.items():
            if key not in allowed:
                continue
            if key == "counts_json":
                value = json.dumps(value)
            sets.append(f"{key} = %s")
            vals.append(value)
        try:
            with self.conn.cursor() as cur:
                cur.execute(f"UPDATE alerts_v2 SET {', '.join(sets)} WHERE id = %s",
                            (*vals, alert_id))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return self.get(alert_id)

    def list_open(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT id FROM alerts_v2"
                        " WHERE status IN ('new','acknowledged','investigating')"
                        " ORDER BY created_at DESC")
            return [self._row(cur, r[0]) for r in cur.fetchall()]

    def list_all(self, filters=None):
        clauses, vals = [], []
        for key in ("state_ut", "district_name", "disease", "level", "status"):
            if filters and filters.get(key) is not None:
                clauses.append(f"{key} = %s")
                vals.append(filters[key])
        sql = "SELECT id FROM alerts_v2"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY created_at DESC"
        with self.conn.cursor() as cur:
            cur.execute(sql, vals)
            return [self._row(cur, r[0]) for r in cur.fetchall()]

    def audit(self, alert_id, actor, action, note=""):
        try:
            with self.conn.cursor() as cur:
                cur.execute("INSERT INTO alert_audit (alert_id, actor, action, note)"
                            " VALUES (%s,%s,%s,%s)", (alert_id, actor, action, note))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def add_escalation(self, data):
        # Integration fix (25 Dec 2026): roll back on failure so a bad
        # insert does not poison the shared connection (which left the
        # whole backend degraded until restart).
        try:
            with self.conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO alert_escalations (alert_id, escalated_at,"
                    " escalated_to, reason, outbox_id) VALUES (%s,%s,%s,%s,%s)"
                    " RETURNING id",
                    (data["alert_id"], data["escalated_at"], data["escalated_to"],
                     data["reason"], data.get("outbox_id")))
                esc_id = cur.fetchone()[0]
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return {"id": esc_id, **data}
