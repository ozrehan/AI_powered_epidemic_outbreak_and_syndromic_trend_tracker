# Stage 4 — Alert system with SMS and email

**Status: built, tested in TEST MODE only. No real SMS or email has
been sent, and none can be sent from this build as delivered.**

Everything in Stage 4 runs in TEST MODE by default. Test data can
never trigger a real message: test alerts are labelled TEST, the
providers log to the outbox and send nothing, and every message
screen says TEST. Live sending needs an admin to (1) register
TRAI DLT sender + template ids, (2) put credentials in
environment variables, and (3) set `SMS_TEST_MODE=0` /
`EMAIL_TEST_MODE=0` explicitly. The user has NOT supplied
accounts and has NOT said go — so none of that is done.

## Files

| File | What it is |
|---|---|
| `db/migrations/006_alerts_system.sql` | Postgres migration: `alert_rules`, `alerts_v2`, `alert_audit`, `alert_recipients`, `message_outbox`, `alert_escalations`, `sending_config` |
| `db/migrations/009_bed_reports.sql` | Postgres migration: `bed_reports`, `bed_low` / `bed_drop` rules, bed thresholds in `sending_config`, `alerts_v2.hospital_name` + per-hospital open-alert index, forecast-risk rule corrected 0.5 → 0.10 |
| `build/backend/bed_reports.py` | Bed-report validation, Postgres + in-memory stores, FastAPI router (`/api/v2/bed-reports`, `/api/v2/bed-settings`); raises bed alerts and notifies recipients via the shared outbox |
| `build/backend/tests/test_bed_alerts.py` | 25 pytest tests (validation, bed trigger, per-hospital dedup, bed SMS/email text, API incl. is_test exclusion, settings) |
| `build/backend/alerts_engine.py` | Triggers (pure functions), dedup, lifecycle, escalation, role-scope filter, in-memory + Postgres stores |
| `build/backend/sms_provider.py` | MSG91 (first) + Twilio (optional) behind one `send_sms()`; DLT template check, caps, retries, email fallback |
| `build/backend/email_provider.py` | SMTP email provider, same outbox pattern, test mode logs only |
| `build/backend/alerts_api.py` | FastAPI `APIRouter` (`/alerts/v2/...`); coordinator wires it into `main.py` — `main.py` was NOT edited here |
| `build/backend/tests/test_alerts.py` | 28 pytest tests |
| `docs/ALERTS.md` | This file |

Legacy code NOT edited: `build/backend/sms.py` and the alerts in
`main.py` / `database.py` are the Day 3 prototype. The new
modules replace them; the coordinator removes/wires the old
paths. `auth.py`, `database.py`, setup scripts, frontend,
forecasting, clinic and other migrations were not touched.

## Alert rules and thresholds (admin-editable defaults)

These numbers are **defaults, not measured science**. An admin
changes them via `PUT /alerts/v2/rules/{id}` (admin only) or by
editing `alert_rules` — no code change, no redeploy. They are
seeded by migration 006.

**Clinic counts vs recent baseline** (per day, one district + disease;
baseline = mean daily cases over the prior 28 days):

| Level | Rule |
|---|---|
| Watch | ≥ 5 cases/day and ≥ 1.5× baseline |
| Warning | ≥ 10 cases/day and ≥ 2× baseline |
| Urgent | ≥ 50 cases/day and ≥ 5× baseline |

With fewer than 14 days of history the baseline is not trusted,
so the fixed counts (5 / 10 / 50) are used on their own and the
reason says so. Minimum count: an alert never fires below the
rule's `min_count`.

**Forecast risk:** probability ≥ threshold fires. Default
threshold **0.10 is the risk-map "higher" cut** — the Stage 2
model never outputs a probability above ~0.20 (top live
probability 0.19), so the old 0.5 default could never fire and
was corrected to 0.10 in migration 009. 0.10 is an
admin-editable default, NOT a backtest-optimised threshold: the
backtest chose no operating threshold (pooled PR-AUC 0.0476
only). Probability ≥ 0.20 escalates the level to Urgent.
`POST /alerts/v2/check-forecast` (admin only) runs the check
against the cached forecast and raises one alert per district +
disease above the threshold; a repeat check updates the open
alert. Forecast alerts are real-data alerts (is_test False —
the forecast is trained on real EpiClim reports), but sending
stays in test mode unless live SMS/email is configured.

**Bed reports — low beds / sharp drop** (migration 009,
`bed_reports` table; rules `bed_low` / `bed_drop` in
`alert_rules`, thresholds in `sending_config`):

| Level | Rule (ONE clear low-beds rule) |
|---|---|
| Urgent (SMS + email) | Free beds **below 10% of total beds** for the hospital (`bed_free_pct_threshold`, default 10) |
| Warning (email only) | Free beds **down by more than 50%** vs the previous report for the same hospital (`bed_drop_pct`, default 50), when the low rule did not fire |

If both fire, the level is Urgent and the reason says so. The
"< 5 free beds" alternative was considered and NOT used, so a
small hospital with, say, 3 free of 20 total (15%) does not
fire on the low rule — an admin can lower the percentage if
small hospitals must be covered. The 10% boundary is strict:
exactly 10% free does not fire. The drop rule needs an earlier
report for the same hospital (TEST reports compare only against
earlier TEST reports, live only against live); with no earlier
report only the low rule can fire. Minimum count: the rules
carry min_count 1; a bed alert is about a share of beds, not a
case count, so there is no case minimum.

**Case surge (for reference):** the clinic rule above —
Watch ≥ 5 cases/day, Warning ≥ 10, Urgent ≥ 50 (each also
needing its baseline multiple when history is trusted).
Minimum count for any case-surge alert is **5 cases/day**.

**Confirmed IDSP rows:** the alert is labelled with its REPORT
date. Report date older than **14 days → Watch at most, never
Urgent** — an old event is not an emergency now.

**One open alert per district + disease + period:** a repeat
trigger UPDATES the open alert (counts, reason, data dates;
level only ever goes up while open) and never creates a
duplicate. Enforced in the engine (`upsert_alert`) and in the
database (partial unique index `idx_alerts_v2_one_open` on
`alerts_v2`, covering only open statuses). **Bed alerts
(disease `Beds`) are deduped per hospital too:** one open bed
alert per hospital + district + day (`alerts_v2.hospital_name`,
partial unique index `idx_alerts_v2_one_open_beds`, migration
009), so two hospitals in one district on one day get separate
alerts; a repeat report from the same hospital updates its own
open alert (and re-notifies — a repeat low-beds report is a
fresh warning, not a silent update).

## Lifecycle

`new` → `acknowledge` → `investigate` → `close`, or
`false_alarm` from `new` / `acknowledged` / `investigating`.
Every transition writes an `alert_audit` row (actor, action,
note, time). Illegal transitions are rejected (e.g. you cannot
acknowledge a closed alert). Closing or false-alarming frees
the period, so a later trigger can open a fresh alert.

**Escalation:** an Urgent alert still `new` after the
configured window (default **2 hours**,
`sending_config.urgent_escalation_hours`) is escalated to the
state officer: an `alert_escalations` record + an outbox entry
are created. In test mode the outbox entry is logged only —
nothing is sent. Endpoint: `POST /alerts/v2/escalation-check`
(admin / state officer only).

Every alert carries a plain-language reason, the counts behind
it, the data dates, its source (`clinic` / `forecast` / `idsp` /
`test`), and `is_test`.

## Bed reporting — the feed (migration 009)

Hospital bed counts are a feed of their own, separate from the
EpiClim case data. A report carries hospital name, district,
total beds, free beds, ICU free beds (optional), the date/time
of the count, and who reported it. Every row carries its source
(`hospital-reported free beds`) and its date, and every number
shown from it shows that source and date.

- **Validation (never silently fixed):** free ≤ total, free ≥ 0,
  total > 0, ICU free ≤ total, no future timestamps, district
  must exist in the `districts` table — an unknown district is a
  400 ("check the spelling, districts are never guessed").
- **Duplicates:** a second report from the same hospital on the
  same calendar day is stored AND flagged (`duplicate_flag`) for
  review — never silently overwritten, never dropped.
- **No fake data:** no hospital rows are seeded anywhere. The
  only way a row appears is a hospital/state/admin user
  submitting it, or a clearly labelled TEST report.
- **TEST handling:** TEST bed reports (`is_test = true`) NEVER
  appear in live views — `GET /api/v2/beds` and
  `GET /api/v2/bed-reports` exclude them unless
  `?include_test=true` is passed, and the district panel has a
  separate "Show TEST bed reports" toggle that labels every TEST
  row. TEST reports compare only against earlier TEST reports
  for the drop rule, and a TEST alert can never trigger a real
  message (the providers refuse when `is_test` is true).
- **Endpoints** (JWT auth; POST needs hospital / district /
  state / admin role, scoped to the caller's district/state):
  `POST /api/v2/bed-reports` (201, returns the report, the
  alert if one fired, and notification counts),
  `GET /api/v2/bed-reports?state=&district=&include_test=`,
  `GET /api/v2/beds?state=&district=&include_test=` (latest
  report per hospital; honestly empty when nobody has reported),
  `GET /api/v2/bed-settings` and `PUT /api/v2/bed-settings`
  (admin only: `bed_free_pct_threshold`, `bed_drop_pct`,
  `paused`).
- **Alert text:** the reason always carries the numbers —
  e.g. "Only 4 free beds of 100 total beds (4.0%) at E2E Test
  Hospital, Pune, Maharashtra, reported 2026-12-26 09:00 —
  below the 10% low-beds threshold." The SMS uses the
  `ALERT_BED_URGENT` / `ALERT_BED_WARNING` DLT templates
  (placeholders until DLT-approved — register the exact text
  before live use, as with the case templates); the email
  subject carries hospital + free/total beds, e.g. "TEST ALERT —
  Urgent: Beds at E2E Test Hospital, Pune, Maharashtra (4 free
  of 100, reported 2026-12-26)". Bed alerts use the same
  lifecycle (new / acknowledged / investigating / closed /
  false alarm + audit log) and the same 2h Urgent escalation as
  every other alert.
- **Verified live, 26 Dec 2026** (see docs/PROGRESS.md):
  migration 009 applied on fresh Postgres, 8,984 rows loaded,
  TEST bed report (total 100, free 4 = 4%) raised a TEST Urgent
  bed alert with the numbers above, SMS + email test-logged with
  those numbers, acknowledge → close via the API, live beds
  stayed empty while `?include_test=true` showed the TEST rows,
  e2e 38/38 passed.

## SMS

- Providers: **MSG91 first**, Twilio optional, mock for tests —
  one interface `send_sms(to, template_id, sender_id, body)`,
  `get_provider()` accepts `mock` / `msg91` / `twilio` and raises
  for an unknown name instead of silently falling back.
- **Twilio and DLT:** Twilio does NOT bypass TRAI DLT for Indian
  numbers — a DLT-registered sender ID and approved template are
  still needed, and the body must match the template exactly.
  Trial accounts can text only the max 5 verified numbers
  (error 21608, surfaced in plain language in the delivery
  record). Twilio construction fails fast without all three
  credentials, with test credentials, with a SID that does not
  start with `AC`, or with a bad from-number. Test mode needs
  SID + token + from-number all present to switch off.
  See `build/backend/SMS-SETUP.md` and
  `build/backend/tests/test_twilio.py` (24 tests).
- Credentials ONLY from env vars: `MSG91_AUTH_KEY`,
  `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`,
  `TWILIO_FROM_NUMBER`, `SMS_SENDER_ID`, `SMS_TEMPLATE_IDS`.
  Nothing credential-like is in code. No credentials exist in
  this environment, so live sending is impossible right now.
- **TRAI DLT:** sender ID + template ID go with every message.
  The body must match the registered template exactly
  (`REGISTERED_TEMPLATES` in `sms_provider.py`); a mismatch is
  refused and logged — nothing is sent. The two template ids
  currently registered (`ALERT_WARNING`, `ALERT_URGENT`) are
  **placeholders**: replace them with the real DLT-approved ids
  and exact text before live use.
- **Recipients:** registered staff only. A recipient needs
  `consent=True`, `verified=True`, `opted_out=False`. Opt-out
  always wins — opted-out → no send, logged as such. Phone
  numbers are masked in logs (`******3210`).
- **Caps (defaults, admin-editable in `sending_config`):**
  daily spending cap **Rs 500/day** (all SMS),
  **max 5 SMS/day per recipient**, cost estimate **Rs 0.20/message**.
  Breaching a cap queues the message instead of sending it.
- **Pause:** `sending_config.paused=true` → everything queues,
  nothing sends.
- **Retries:** max **3 attempts** (backoff 1s, 5s, 15s), then
  falls back to email.
- **TEST MODE (default ON):** `SMS_TEST_MODE=1` unless explicitly
  `0` AND credentials are present. In test mode every message is
  written to `message_outbox` with status `test-logged` and
  NOTHING is sent to any provider.

## Email

Same outbox pattern. SMTP via env vars only (`SMTP_HOST`,
`SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`,
`SMTP_USE_TLS`). Test mode (`EMAIL_TEST_MODE=1`, default) logs
only. Subject starts `TEST ALERT — ` for test data,
`OUTBREAK ALERT — ` for real data; the body states whether the
cases are real or test data, and what to do next. Email is also
the SMS fallback after 3 failed SMS attempts.

## API

Base: `/alerts/v2`. Router factory:
`create_alerts_router(store, outbox, config)` — the coordinator
includes it in `main.py` (see "Contracts for the coordinator"
below). A default instance `router` (in-memory store) also
exists for simple inclusion.

| Method | Path | Who |
|---|---|---|
| GET | `/alerts/v2?state=&district=&disease=&level=&status=` | any role (scoped, see below) |
| POST | `/alerts/v2/{id}/acknowledge` | officer in scope |
| POST | `/alerts/v2/{id}/investigate` | officer in scope |
| POST | `/alerts/v2/{id}/close` | officer in scope |
| POST | `/alerts/v2/{id}/false-alarm` | officer in scope |
| GET | `/alerts/v2/{id}/deliveries` | officer in scope |
| GET | `/alerts/v2/rules` | any role |
| PUT | `/alerts/v2/rules/{id}` | **admin only** (403 otherwise) |
| POST | `/alerts/v2/escalation-check` | admin / state officer |

**Role scope:** a district officer sees only their district's
alerts; a state officer only their state's; admin sees all.
Implemented as a filter (`apply_role_scope` in
`alerts_engine.py`) on the caller's district/state.

**Auth — PLACEHOLDER, coordinator must wire real auth:**
`get_caller` in `alerts_api.py` currently reads role/district/
state from query parameters ONLY so the router and its
role-scope logic can be tested without a token. It MUST be
replaced with the real auth dependency (`auth.py` JWT — sub,
role, state, district) before this serves real users. **Do not
ship with the query-param caller.**

## Tests — real output

Run from `build/backend` (venv with pytest + fastapi installed
for this run; no Postgres in the sandbox):

```
python -m pytest tests/test_alerts.py -v
```

Actual output from this run (25 Dec 2026, sandbox):

```
tests/test_alerts.py::test_clinic_trigger_warning_above_baseline PASSED  [  3%]
tests/test_alerts.py::test_clinic_trigger_urgent PASSED                  [  7%]
tests/test_alerts.py::test_clinic_trigger_no_alert_below_threshold PASSED [ 10%]
tests/test_alerts.py::test_clinic_trigger_fixed_thresholds_without_history PASSED [ 14%]
tests/test_alerts.py::test_forecast_trigger_threshold_is_risk_map_higher_cut PASSED [ 17%]
tests/test_alerts.py::test_idsp_old_report_never_urgent PASSED           [ 21%]
tests/test_alerts.py::test_idsp_recent_report_keeps_level PASSED         [ 25%]
tests/test_alerts.py::test_duplicate_trigger_creates_one_open_alert PASSED [ 28%]
tests/test_alerts.py::test_repeat_trigger_only_raises_level PASSED       [ 32%]
tests/test_alerts.py::test_lifecycle_and_audit_log PASSED                [ 35%]
tests/test_alerts.py::test_illegal_transition_rejected PASSED            [ 39%]
tests/test_alerts.py::test_false_alarm_closes_and_allows_new_alert PASSED [ 42%]
tests/test_alerts.py::test_escalation_urgent_unacknowledged_past_2h PASSED [ 46%]
tests/test_alerts.py::test_no_escalation_when_acknowledged_or_recent PASSED [ 50%]
tests/test_alerts.py::test_role_scope_district_officer PASSED            [ 53%]
tests/test_alerts.py::test_test_mode_sends_nothing_and_logs PASSED       [ 57%]
tests/test_alerts.py::test_template_mismatch_refused PASSED              [ 60%]
tests/test_alerts.py::test_opt_out_no_send_logged PASSED                 [ 64%]
tests/test_alerts.py::test_daily_cap_blocks_further_sends PASSED         [ 67%]
tests/test_alerts.py::test_per_recipient_limit_blocks_further_sends PASSED [ 71%]
tests/test_alerts.py::test_failed_delivery_retries_then_email_fallback PASSED [ 75%]
tests/test_alerts.py::test_paused_sending_queues_only PASSED             [ 78%]
tests/test_alerts.py::test_email_test_mode_logs_only PASSED              [ 82%]
tests/test_alerts.py::test_api_list_and_role_scope PASSED                [ 85%]
tests/test_alerts.py::test_api_lifecycle_endpoints PASSED                [ 89%]
tests/test_alerts.py::test_api_district_officer_cannot_touch_other_district PASSED [ 92%]
tests/test_alerts.py::test_api_deliveries_and_rules_admin_only PASSED    [ 96%]
tests/test_alerts.py::test_api_escalation_check_logs_only PASSED         [100%]

=============================== 28 passed in 1.16s ================================
```

What the tests prove: duplicates collapse to one open alert;
escalation fires only for Urgent + unacknowledged past 2h;
district scoping blocks other districts (API 403); opt-out
sends nothing; daily cap (Rs 500 default, tested at Rs 0.30)
and per-recipient limit (5/day, tested at 2) block further
sends; a failing provider retries exactly 3 times then falls
back to email; test mode never calls the provider and logs
`test-logged` with TEST in the body; a body that does not match
the registered DLT template is refused.

Two bugs the tests caught and fixed during this build:
a per-recipient rate-limit check compared the raw phone number
against masked outbox records (so it never matched — fixed to
compare masked numbers), and `upsert_alert`'s parameter was
named `counts` while callers pass `counts_json` (renamed to
`counts_json`).

## What is UNVERIFIED (not run live)

- **No Postgres in the sandbox** (`pg_isready` not installed, no
  server). Migration 006 was written, not applied. Its SQL was
  not executed anywhere. The `PostgresAlertStore` in
  `alerts_engine.py` is untested code — the tests use
  `InMemoryAlertStore` and fakes only.
- **No real SMS or email was sent** — by design (test mode).
  MSG91/Twilio live paths (urllib calls) are written but never
  exercised against a real provider; the tests use a fake
  provider. No credentials exist to try with.
- **No DLT approval exists.** Template ids in the code are
  placeholders.
- `alert_recipients.phone_encrypted` is a plain TEXT column:
  phone numbers must be encrypted at rest (pgcrypto or
  application-level) before live use.
- The API's caller dependency is a placeholder (see above).

## Contracts for the coordinator

**Migration:** apply `db/migrations/006_alerts_system.sql` with
`db/migrate.py` (it records `006_alerts_system` in
`schema_migrations`; re-running is a no-op). It seeds 4 default
`alert_rules` and 5 `sending_config` keys
(`paused=false`, `daily_cap=500`, `per_recipient_rate_limit=5`,
`urgent_escalation_hours=2`, `sms_cost_per_message=0.20`).
Note: migrations 004/005 belong to other stages; 006 assumes
the `districts` table from 001 exists.

**Router wiring (in `main.py`, not done here):**

```python
from alerts_api import create_alerts_router
from alerts_engine import PostgresAlertStore  # or InMemoryAlertStore
from sms_provider import InMemoryOutbox, SendingConfig
app.include_router(create_alerts_router(store, outbox, config))
```

and replace `alerts_api.get_caller` with the real auth
dependency from `auth.py` (JWT: sub, role, state, district).
Until that replacement, the router must not serve real users.

**Store contract:** any store passed to the router/engine must
implement `find_open(district_id, disease, period_start)`,
`get(id)`, `insert(data)`, `update(id, patch)`, `list_open()`,
`list_all(filters)`, `audit(alert_id, actor, action, note)`,
`add_escalation(data)`. Alert dicts use the `alerts_v2` column
names (`counts_json`, `plain_reason`, `is_test`, …).

**Outbox contract:** any outbox must implement `add(record)`,
`list(alert_id=None, status=None)`, `sent_today_cost()`,
`sent_today_count(recipient)` (recipient is the MASKED phone).
`send_sms` / `send_alert_sms` / `send_email` return the outbox
record; statuses are `queued` / `sent` / `delivered` / `failed` /
`test-logged`.

**Going live (do NOT do without the user saying go):**
register DLT sender + templates and put the real ids in
`REGISTERED_TEMPLATES`; set credentials as env vars; encrypt
recipient phones; replace the `get_caller` placeholder; set
`SMS_TEST_MODE=0` / `EMAIL_TEST_MODE=0`; note the forecast
threshold is 0.10 (risk-map "higher" cut, migration 009) — the
old 0.5 value could never fire and is no longer used.
