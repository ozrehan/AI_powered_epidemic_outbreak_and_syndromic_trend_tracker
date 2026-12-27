"""Title-fulfilment endpoints (26 Dec 2026): what makes the title true.

* GET /api/v2/syndromes — the syndrome mapping + real totals.
* GET /api/v2/syndromic-trends — weekly trend per syndrome, from
  EpiClim (disease_reports, grouped by the syndrome mapping) and
  from clinic_reports (syndrome counts filed before diagnosis),
  kept as two separate series, each labelled with its source.
  A missing week means unknown, never zero: the series lists only
  weeks with a report.
* GET /api/v2/outbreaks — every outbreak the system has actually
  detected, as a timeline: alerts (clinic / forecast / IDSP /
  bed triggers) plus the 44 AES clusters ("investigate", never
  "confirmed"). No outbreak is invented by this endpoint; it only
  lists what alerts and the AES rule already flagged.
* GET /api/v2/forecast-reasons — plain-language reasons for one
  district-disease forecast, built from the same lagged reporting
  facts the gradient-boosting model uses (reported last week?
  reports in the last 4/8 weeks? cases in the last 4 weeks? weeks
  since the last report? same-season rate?). These are the model's
  inputs in words — not SHAP values, and labelled as such.

All endpoints read Postgres only, exclude is_test rows, and carry
source + as_of date. Tables that do not exist yet (fresh DB before
migrations) return an honest empty list with a note, never a 500.
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from syndromes import (
    CLINIC_SYNDROME_MAP,
    MISSING_SYNDROMES,
    SYNDROME_MAP,
    SYNDROMES,
    clinic_syndrome_of,
    spike_flag,
    syndrome_of,
    trend_label,
)

SOURCE_LABEL = "EpiClim epiclim_clean.csv (IDSP weekly reports), 2009–2022"


def _table_exists(conn, name: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = %s",
            (name,),
        )
        return cur.fetchone() is not None


def _weekly(rows):
    return [{"date": str(d), "cases": int(c)} for d, c in rows]


def create_title_router(db):
    router = APIRouter()

    @router.get("/api/v2/syndromes")
    def syndromes():
        """The syndrome mapping with real totals per syndrome."""
        conn = db.ensure_connected()
        totals = {}
        as_of = None
        if _table_exists(conn, "disease_reports"):
            diseases = list(SYNDROME_MAP.keys())
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT disease, COUNT(*), COALESCE(SUM(cases), 0), "
                    "MAX(report_date) FROM disease_reports "
                    "WHERE is_test = FALSE AND disease = ANY(%s) "
                    "GROUP BY disease",
                    (diseases,),
                )
                for disease, n, cases, last in cur.fetchall():
                    totals[syndrome_of(disease)] = totals.get(
                        syndrome_of(disease), {"rows": 0, "cases": 0}
                    )
                    totals[syndrome_of(disease)]["rows"] += int(n)
                    totals[syndrome_of(disease)]["cases"] += int(cases)
                    if last and (as_of is None or str(last) > as_of):
                        as_of = str(last)
        out = []
        for s in SYNDROMES:
            t = totals.get(s["name"], {"rows": 0, "cases": 0})
            out.append({**s, "report_rows": t["rows"], "total_cases": t["cases"]})
        return {
            "as_of_date": as_of,
            "source": SOURCE_LABEL,
            "syndromes": out,
            "missing_syndromes": MISSING_SYNDROMES,
            "note": ("Syndromes group the 10 reported disease labels by "
                     "presenting symptom, before diagnosis. A missing week "
                     "means unknown, never zero."),
        }

    @router.get("/api/v2/syndromic-trends")
    def syndromic_trends(
        syndrome: str = Query(...),
        state: str | None = Query(default=None),
        weeks: int = Query(default=52, ge=1, le=700),
    ):
        """Weekly trend for one syndrome, two labelled streams.

        ``epiclim``: EpiClim disease_reports grouped by the syndrome
        mapping (optionally one state). ``clinic``: clinic_reports
        filed under a syndrome label or a disease in the syndrome
        (optionally one state, via the facility's state). The two
        streams are never added together — a clinic count and an
        IDSP report are different things.
        """
        names = [s["name"] for s in SYNDROMES]
        if syndrome not in names:
            return {
                "syndrome": syndrome,
                "error": f"Unknown syndrome. Choose one of: {', '.join(names)}.",
                "epiclim": [], "clinic": [],
            }
        diseases = [d for d, s in SYNDROME_MAP.items() if s == syndrome]
        conn = db.ensure_connected()
        epiclim_weeks: list = []
        clinic_weeks: list = []
        as_of = None
        if _table_exists(conn, "disease_reports"):
            sql = ("SELECT dr.report_date, COALESCE(SUM(dr.cases), 0) "
                   "FROM disease_reports dr JOIN districts d "
                   "ON dr.district_id = d.id "
                   "WHERE dr.is_test = FALSE AND dr.disease = ANY(%s)")
            params: list = [diseases]
            if state:
                sql += " AND lower(d.state_ut) = lower(%s)"
                params.append(state)
            sql += " GROUP BY dr.report_date ORDER BY dr.report_date"
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
            epiclim_weeks = _weekly(rows)
            if rows:
                as_of = str(rows[-1][0])
        if _table_exists(conn, "clinic_reports"):
            clinic_labels = [d for d, s in SYNDROME_MAP.items() if s == syndrome]
            clinic_labels += [k for k, s in CLINIC_SYNDROME_MAP.items()
                              if s == syndrome]
            sql = ("SELECT cr.report_date, COALESCE(SUM(cr.cases), 0) "
                   "FROM clinic_reports cr LEFT JOIN facilities f "
                   "ON cr.facility_id = f.id "
                   "WHERE cr.is_test = FALSE AND cr.disease = ANY(%s)")
            params = [clinic_labels]
            if state:
                sql += " AND lower(f.state_ut) = lower(%s)"
                params.append(state)
            sql += " GROUP BY cr.report_date ORDER BY cr.report_date"
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
            clinic_weeks = _weekly(rows)
        # Trend label + spike flag, from the EpiClim series (the long
        # one). Last 4 weeks vs the prior 4; the latest week vs its
        # prior 4-week mean. Weeks with no report are unknown, so the
        # windows are the last 4 / prior 4 *reported* weeks.
        series = epiclim_weeks[-weeks:]
        cases = [w["cases"] for w in series]
        recent = sum(cases[-4:]) if cases else 0
        prior = sum(cases[-8:-4]) if len(cases) > 4 else 0
        label = trend_label(recent, prior)
        last_week = cases[-1] if cases else 0
        prior_mean = (sum(cases[-5:-1]) / 4) if len(cases) >= 5 else 0.0
        return {
            "syndrome": syndrome,
            "state": state or "",
            "as_of_date": as_of,
            "source": SOURCE_LABEL,
            "epiclim": series,
            "clinic": clinic_weeks[-weeks:],
            "total_cases_epiclim": sum(cases),
            "trend": label,
            "spike": spike_flag(last_week, prior_mean),
            "spike_note": (
                "Latest week above 2x its prior 4-week mean (and >= 10 "
                "cases) — investigate, not a confirmed outbreak."
                if spike_flag(last_week, prior_mean) else None),
            "note": ("EpiClim and clinic streams are separate and never "
                     "added together. A week with no report means unknown, "
                     "never zero."),
        }

    @router.get("/api/v2/outbreaks")
    def outbreaks(
        state: str | None = Query(default=None),
        disease: str | None = Query(default=None),
        status: str | None = Query(default=None),
    ):
        """Timeline of every outbreak the system has actually detected.

        Two kinds, kept distinct: ``alert`` rows are signals the
        alert engine raised (clinic / forecast / IDSP / bed triggers,
        with their lifecycle status); ``aes-cluster`` rows are the 44
        AES clusters from the Nipah early-warning rule, status
        "investigate" — never "confirmed". Newest first.
        """
        conn = db.ensure_connected()
        items: list[dict] = []
        if _table_exists(conn, "alerts_v2"):
            sql = ("SELECT id, district_name, state_ut, disease, "
                   "period_start, period_end, level, status, plain_reason, "
                   "counts_json, source, is_test FROM alerts_v2 WHERE 1=1")
            params: list = []
            if state:
                sql += " AND lower(state_ut) = lower(%s)"
                params.append(state)
            if disease:
                sql += " AND lower(disease) = lower(%s)"
                params.append(disease)
            if status:
                sql += " AND lower(status) = lower(%s)"
                params.append(status)
            sql += " ORDER BY period_start DESC, id DESC"
            with conn.cursor() as cur:
                cur.execute(sql, params)
                for (aid, dist, st, dis, pstart, pend, level, stt,
                     reason, counts, src, is_test) in cur.fetchall():
                    counts = counts or {}
                    items.append({
                        "id": f"alert-{aid}",
                        "kind": "alert",
                        "district": dist, "state": st, "disease": dis,
                        "start_week": str(pstart), "end_week": str(pend),
                        "peak_cases": counts.get("cases_today")
                        or counts.get("cases") or None,
                        "level": level, "status": stt,
                        "source": src, "is_test": bool(is_test),
                        "reason": reason,
                    })
        # AES clusters come from the same rule as /nipah/clusters.
        try:
            clusters = db.aes_clusters()
        except Exception:  # noqa: BLE001 - table may not exist yet
            clusters = []
        for c in clusters:
            if state and c.get("state", "").lower() != state.lower():
                continue
            if disease and "Acute Encephalitis Syndrome" != disease:
                continue
            if status and status.lower() != "investigate":
                continue
            items.append({
                "id": f"aes-{c.get('district')}-{c.get('week')}",
                "kind": "aes-cluster",
                "district": c.get("district"), "state": c.get("state"),
                "disease": "Acute Encephalitis Syndrome",
                "start_week": str(c.get("week")),
                "end_week": str(c.get("week")),
                "peak_cases": c.get("cases"),
                "level": "Watch",
                "status": "investigate",
                "source": "AES cluster rule (8-week baseline)",
                "is_test": False,
                "reason": (f"AES cases {c.get('cases')} vs baseline "
                           f"{c.get('baseline_8w')} — investigate, "
                           "never confirmed Nipah."),
            })
        items.sort(key=lambda x: x["start_week"] or "", reverse=True)
        return {
            "count": len(items),
            "as_of_date": db.latest_date() if hasattr(db, "latest_date") else None,
            "source": "alerts_v2 + AES cluster rule on " + SOURCE_LABEL,
            "outbreaks": items,
            "note": ("Detected signals only. An alert is a signal to "
                     "investigate; an AES cluster is 'investigate', never "
                     "'confirmed Nipah'."),
        }

    @router.get("/api/v2/forecast-reasons")
    def forecast_reasons(
        state: str = Query(...),
        district: str = Query(...),
        disease: str = Query(...),
    ):
        """Plain-language reasons for one district-disease forecast.

        Built from the same lagged reporting facts the
        gradient-boosting model (hgb_outbreak_prob_v1) uses as
        features — reported last week? reports in the last 4/8
        weeks? cases in the last 4 weeks? weeks since the last
        report? same-season rate? These are the model's inputs in
        words. They are NOT SHAP values.
        """
        conn = db.ensure_connected()
        reasons: list[str] = []
        as_of = None
        if not _table_exists(conn, "disease_reports"):
            return {"state": state, "district": district, "disease": disease,
                    "as_of_date": None, "reasons": [],
                    "note": "No reports in the database yet."}
        sql = ("SELECT dr.report_date, dr.cases FROM disease_reports dr "
               "JOIN districts d ON dr.district_id = d.id "
               "WHERE dr.is_test = FALSE AND dr.disease = %s "
               "AND lower(d.state_ut) = lower(%s) "
               "AND lower(d.district_original) = lower(%s) "
               "ORDER BY dr.report_date")
        with conn.cursor() as cur:
            cur.execute(sql, (disease, state, district))
            rows = [(str(d), int(c)) for d, c in cur.fetchall()]
        if not rows:
            return {"state": state, "district": district, "disease": disease,
                    "as_of_date": None, "reasons": [],
                    "note": (f"No reports of {disease} in {district}, "
                             f"{state} — the model has nothing to learn "
                             "from here, so its probability is low.")}
        from datetime import date as _date, timedelta as _td
        last = _date.fromisoformat(rows[-1][0])
        as_of = rows[-1][0]
        by_week = {d: c for d, c in rows}
        # Weeks are Mondays; look back from the last reported week.
        def _cases_in(weeks_back: int) -> tuple[int, int]:
            n_reports = 0
            total = 0
            for i in range(weeks_back):
                d = last - _td(weeks=i)
                if d.isoformat() in by_week:
                    n_reports += 1
                    total += by_week[d.isoformat()]
            return n_reports, total
        lag1 = (last - _td(weeks=1)).isoformat() in by_week
        n4, sum4 = _cases_in(4)
        n8, sum8 = _cases_in(8)
        # Weeks since the last report before the as-of week: the last
        # reported week IS the as-of week here, so count back from the
        # second-most-recent report.
        prev_weeks = sorted(by_week.keys())
        gap = 0
        if len(prev_weeks) >= 2:
            gap = (_date.fromisoformat(prev_weeks[-1])
                   - _date.fromisoformat(prev_weeks[-2])).days // 7
        # Same-season rate: same ISO week number in past years.
        iso = last.isocalendar()[1]
        same = [d for d in prev_weeks
                if _date.fromisoformat(d).isocalendar()[1] == iso]
        season_rate = len(same) / max(len({ _date.fromisoformat(d).year
                                            for d in prev_weeks }), 1)
        reasons.append(
            f"Most recent report: {as_of}, {rows[-1][1]} case(s).")
        reasons.append(
            f"Also reported in the week before that"
            if lag1 else
            f"No report in the week before {as_of}")
        reasons.append(
            f"{n4} report(s) in the last 4 weeks up to {as_of}, {sum4} cases; "
            f"{n8} report(s) in the last 8 weeks, {sum8} cases.")
        reasons.append(
            f"Weeks since the previous report before the latest: {gap}."
            if gap else "This is the first report for this district-disease.")
        reasons.append(
            f"Same-season rate: reported in this calendar week in "
            f"{len(same)} past year(s) ({season_rate:.0%} of years with data).")
        reasons.append(
            "Model: hgb_outbreak_prob_v1, pooled PR-AUC 0.048 — low "
            "skill: investigate, do not treat as confirmed. "
            "These are the model's inputs in words, not SHAP values.")
        return {"state": state, "district": district, "disease": disease,
                "as_of_date": as_of, "reasons": reasons,
                "source": SOURCE_LABEL,
                "note": "Reasons are lagged reporting facts, not causes."}

    return router
