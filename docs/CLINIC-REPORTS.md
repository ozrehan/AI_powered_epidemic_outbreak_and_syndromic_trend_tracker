# Clinic reports — syndromic stream (Stage 3)

Date: **25 December 2026**. Code: `build/backend/clinic.py`
(router, not wired into `main.py` — see Wiring). Tables:
`facilities`, `clinic_reports` (migration `005_live_data.sql`).
Offline outbox helper: `build/backend/clinic_offline_queue.js`.

## The one rule

**Clinic reports are a SEPARATE stream from IDSP/epiclim data.**
They are syndromic counts filed by a facility (PHC / CHC /
hospital), including zero reports. They are **never** written into
`disease_reports` and **never** fed to the forecast. A clinic
report says "this facility saw N cases of this syndrome today";
an IDSP row says "this outbreak was investigated". Mixing them
would corrupt both.

## Endpoints (router `make_clinic_router(store, publish=None)`)

| Method | Path | Behaviour |
|---|---|---|
| POST | `/clinic/reports` | Submit one report. 201 on first submit. **200 + `"duplicate": true` when the same `client_uuid` was already submitted** — the original row is returned, never a second row. 403 when `X-Facility-Id` disagrees with the body. 422 when `deaths > cases` or a number is negative. |
| GET | `/clinic/reports?facility=&disease=&review_status=` | List, newest first. `{"reports": [...], "count": N}`. |
| GET | `/clinic/reports/{id}` | One report. 404 when missing. |

Request body (`ClinicReportIn`):

```json
{
  "facility_id": 3,
  "reported_by": "ANM Asha",
  "report_date": "2026-12-20",
  "disease": "Dengue",
  "cases": 12,
  "deaths": 0,
  "is_test": false,
  "client_uuid": "9f1c2a…-…"
}
```

Response adds: `id`, `is_zero_report`, `duplicate_flag`,
`implausible_flag`, `implausible_reason`, `review_status`,
`review_reason`, `duplicate`.

## Rules (enforced in `clinic.py`, same in both stores)

* **Exactly-once sync.** `client_uuid` is UNIQUE in the DB.
  A retry with the same uuid returns the original row (200).
  A retry with a *different* uuid but the same
  facility + disease + date is stored but flagged
  (`duplicate_flag='same-key'`, `review_status='review'`).
* **Implausible jump — flagged, never dropped.** `cases > 1000`,
  or `cases > 10x` the facility's recent median (last 8 weeks,
  same disease, non-zero reports) → `implausible_flag`,
  `review_status='review'`, with the reason in
  `implausible_reason`. The row is still stored.
* **Zero reports are data.** `cases = 0` is accepted and stored
  with `is_zero_report = true`. "No cases today" is not the
  absence of a report.
* **Deaths > cases is rejected (422).** That is a data-entry
  error, not a judgement call. Negative numbers are rejected
  the same way.
* **Test rows** (`is_test = true`) are excluded from the live
  view `v_clinic_reports_live`, same pattern as
  `v_disease_reports_live`.

## Auth — placeholder, must be replaced

`require_clinic_caller` in `clinic.py` reads `X-Facility-Id`
(must match the body) and `X-Caller-Role`. **That is not real
authentication** — it only stops an obvious cross-facility
mix-up. Before this router is exposed beyond a trusted network,
the coordinator MUST replace it with the real check from
`auth.py` (`require_permission`). Facilities themselves are
registered by a health authority, not by the clinic app.

## Stores

* `MemoryClinicStore` — in-memory, for tests and local demos.
  Same rules as Postgres.
* `PostgresClinicStore(database_url)` — migration 005 tables.
  **Not run live yet**: there is no Postgres in this sandbox,
  so the Postgres store and the migration were not executed
  against a real database. Run `python db/migrate.py` on the
  server/laptop first, then exercise it.

## Wiring (coordinator)

```python
from clinic import PostgresClinicStore, make_clinic_router
from sse import bus
clinic_store = PostgresClinicStore(os.environ["DATABASE_URL"])
app.include_router(make_clinic_router(clinic_store, publish=bus.publish))
```

Every accepted submit publishes an SSE event `clinic.report`
(`{id, facility_id, disease, cases, deaths, report_date,
review_status, implausible_flag}`) when a `publish` callable is
passed. The router is also usable with `publish=None` (no events).

## Offline queue contract (client side)

The clinic app must work with no network. The full spec lives in
`build/backend/clinic_offline_queue.js` (standalone, no framework
dependency). The frontend agent should copy it into
`build/frontend/src/lib/offlineQueue.ts` — it is kept in the
backend folder so Stage 3 does not touch the frontend tree.

1. **UUID at creation.** Every report gets a `client_uuid`
   (`crypto.randomUUID()`) the moment it is created, before it
   is stored. The uuid never changes — not on retry, not after
   a restart. This is what makes exactly-once sync possible.
2. **IndexedDB outbox, not localStorage.** Reports are written
   to an IndexedDB store (`epidemic-tracker` / `clinic-outbox`,
   keyed by `client_uuid`) first, then sent when the network is
   up. localStorage is synchronous, ~5 MB and unindexed — it is
   not the queue. (A localStorage fallback exists only for
   browsers without IndexedDB, marked best-effort.)
3. **Send oldest-first**, with exponential backoff on failure:
   5s, 15s, 45s, 2m, 5m, then every 15m.
4. **Response handling.**
   * `201` → created: delete from the outbox.
   * `200` + `{"duplicate": true}` → the server already has this
     uuid (an earlier attempt *did* go through and the response
     was lost): delete from the outbox. **A retry after a lost
     response never creates a second row.**
   * `4xx` (other than a lost connection) → keep in the outbox,
     mark `needs-review`, do not retry forever.
   * network error / `5xx` → leave queued, back off, retry later.
5. **Durable across restarts.** The queue survives app restarts
   and device reboots (IndexedDB is persistent). On startup the
   app calls `flushOutbox()`, and again on the browser `online`
   event (`startOutboxSync(baseUrl)` does both).
6. **Zero reports queue the same way.** "No cases today" is data
   and must reach the server even if the network was down all day.
7. **Header.** Each send carries `X-Facility-Id` matching the
   report's `facility_id`.

## Tests

`build/backend/test_stage3_live_data.py` (16 passed, 25 Dec 2026,
in the sandbox venv — pure Python, in-memory store):

* same `client_uuid` twice → 1 row, second reply `duplicate: true`
  with the original numbers (not the replayed ones);
* same facility + disease + date, new uuid → stored, flagged
  `same-key`, `review`;
* 150 cases against a recent median of ~10 → flagged implausible
  (>10x median) but stored; 1,500 cases → absolute-limit flag;
* zero report accepted, `is_zero_report: true`;
* deaths > cases → 422;
* full endpoint round-trip (POST 201 → replay 200 → header
  mismatch 403 → list filter → SSE `clinic.report` published);
* `clinic_offline_queue.js` passes `node --check`.

**Not tested live:** the Postgres store and migration 005 (no
Postgres in the sandbox). Run them on the laptop/server before
calling Stage 3 done.
