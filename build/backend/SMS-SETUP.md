# SMS alerts — setup guide

SMS is Limit 3 of the tracker: until now an alert only appeared on the
dashboard. `sms.py` adds it. Nothing in `main.py` was changed — the
integrator wires one call into `POST /alerts/check` (see "Wiring it in").

## What you need

| Item | Where it comes from |
|---|---|
| A Twilio account | Sign up at twilio.com/try-twilio (no credit card for the trial) |
| `TWILIO_ACCOUNT_SID` | Twilio Console dashboard — starts with `AC` |
| `TWILIO_AUTH_TOKEN` | Twilio Console dashboard — treat like a password, never share it |
| `TWILIO_FROM_NUMBER` | The phone number Twilio gives you (trial number, or a number you buy after upgrading) |
| Recipient numbers | The officers' mobile numbers, in E.164 format: `+91` + 10 digits, no spaces, e.g. `+91` followed by the officer's 10-digit mobile number |

No other credentials are needed. There is no password in this project
for SMS — the Auth Token is the only secret, and it lives only in `.env`.

## Twilio and TRAI DLT for India — read this first

**Twilio does NOT bypass TRAI DLT.** A Twilio SMS to an Indian
number still needs a DLT-registered sender ID and a DLT-approved
template, and the body must match that template exactly. The code
enforces this: `sms_provider.py` validates every message against
`REGISTERED_TEMPLATES` before sending, and refuses a mismatch
(logged, nothing sent). Until DLT approval exists, keep
`SMS_TEST_MODE=true` — Twilio stays in test mode and nothing is
sent, whatever `SMS_PROVIDER` says.

Trial accounts have two more limits that will bite first:
- **Verified recipients only, maximum 5 numbers.** Every officer
  who should get a trial SMS must be verified first in the Twilio
  Console (Twilio texts them a code). Any other number fails with
  **Twilio error 21608**, which the delivery record now explains
  in plain language ("the recipient number is not verified …
  verify the number in the Twilio Console").
- **30 days, 100 free SMS.** After that the trial expires.

So the order is: (1) create the Twilio account, (2) verify your
own number in the Console, (3) send ONE test SMS to your own
number only (steps below), (4) get DLT sender + template approval
for India, (5) only then set `SMS_TEST_MODE=false`. MSG91 remains
the first choice for India — it is built for DLT from the start;
Twilio is the optional fallback, not a shortcut around DLT.

## Choosing a provider

| `SMS_PROVIDER` | What happens | When to use it |
|---|---|---|
| `mock` (default in `sms.py`) | Records to `sms_outbox.json`, sends nothing | Demos, Review, any test |
| `msg91` (default in `sms_provider.py`) | Sends via MSG91, DLT sender + template ids | Live alerts in India, after DLT approval |
| `twilio` | Sends via Twilio, env credentials only | Optional fallback, after the trial + DLT steps above |

`get_provider()` in both `sms.py` and `sms_provider.py` accepts
`mock` / `msg91` / `twilio` (sms_provider) and `mock` / `twilio`
(sms.py). An unknown name raises `ValueError` instead of silently
falling back to another provider. Test mode is ON unless
`SMS_TEST_MODE` is explicitly `false`/`0` **and** the chosen
provider's credentials are all present — for Twilio that means
SID **and** token **and** from-number; a missing from-number
alone puts it back in test mode.

## Where the credentials go

1. In `build/backend/`, copy the template: `cp .env.example .env`
2. In `.env`, set:
   ```
   SMS_PROVIDER=twilio
   TWILIO_ACCOUNT_SID=AC...   (your real SID)
   TWILIO_AUTH_TOKEN=...      (your real token)
   TWILIO_FROM_NUMBER=+1...   (your Twilio number)
   ALERT_SMS_RECIPIENTS=+91<officer-1-mobile>,+91<officer-2-mobile>
   ```
   Replace the `<...>` placeholders with the real officers'
   numbers (E.164, `+91` + 10 digits). No real phone number
   belongs in this repo — recipients live only in `.env`.
3. `.env` is git-ignored — it is never committed. If you ever paste
   `.env` contents into a chat, screenshot or repo, revoke the Auth
   Token in the Twilio Console immediately and generate a new one.
4. Restart uvicorn so it re-reads `.env`.

## Switching from mock to Twilio

- **Mock (default):** `SMS_PROVIDER=mock` or unset. `send_sms()` writes
  every message to `build/backend/sms_outbox.json` and sends nothing.
  This is what the sandbox tests use, and what you should use for
  every demo and Review — nobody gets a surprise text.
- **Twilio:** `SMS_PROVIDER=twilio` + the three credentials above.
  First send one test: run `python -c` with `send_sms()` to your own
  verified number and check it arrives before wiring it into alerts.
- **Going back:** set `SMS_PROVIDER=mock` again and restart. No code
  change either way.

## Twilio free-trial limits (checked 25 Dec 2026, twilio.com/docs/usage/trials)

- **30 days**, then the trial expires — upgrade in the Console before
  it ends or sending stops. No credit card is needed to start the trial.
- **100 free SMS messages** (plus 100 WhatsApp, 75 voice minutes,
  3,000 emails, 40 verifications — separate pools).
- **Verified recipients only, maximum 5 numbers**, and only in your
  sign-up country (India, for a number registered with an Indian
  phone). Every officer who should get a trial SMS must be verified
  first in the Console (Twilio texts them a code). An unverified
  number fails with error 21608.
- **Shared trial number** — Twilio assigns it; you cannot keep it
  when you upgrade. After upgrading you buy your own number.
- Trial messages may have to use Twilio's templates / carry a trial
  prefix — check the Console if a trial message looks different from
  what `format_alert_sms()` produced. The mock outbox always shows
  the exact text the code produced, so compare the two.

What this means for the project: the trial is enough for a demo and
for Review (100 SMS is far more than a review needs), but it is NOT a
production alert channel — 5 verified recipients, 30 days, and no
guarantee of delivery. A real deployment needs a paid Twilio account
(or an Indian SMS gateway such as the government's NIC SMS gateway /
MSG91 / Gupshup — a decision for the health authority, not this
project), a purchased sender ID, and DLT registration for India.

## Wiring it in (for the integrator — one call)

In `main.py:check_alert`, after the alert is saved (`saved = db.save_alert(...)`):

```python
from sms import send_alert_notifications
delivery = send_alert_notifications(
    alert=dict(saved),                 # AlertItem as a dict
    recipients=None,                   # default: ALERT_SMS_RECIPIENTS from .env
    is_test=False,                     # True for synthetic / ingested test weeks
)
# attach `delivery` to the response, or expose it at POST /alerts/notify
```

`send_alert_notifications` never raises for a failed send — a failure
is a record inside the returned delivery-status object, so a broken
SMS setup can never stop the alert itself being saved.

## The delivery-status object (what the dashboard shows)

```json
{
  "alert_id": 1,
  "is_test": false,
  "channels": {
    "dashboard": {"status": "sent", "note": "Alert row saved; shown on the dashboard."},
    "email": {"status": "not_configured", "note": "Gmail is the connected mailbox; ..."},
    "sms": {"status": "sent" | "not_configured" | "failed",
            "provider": "mock" | "twilio",
            "recipients": [ {"to": "...", "status": "sent", "message_id": "SM..."} ]}
  }
}
```

Status values are exactly `sent` / `not_configured` / `failed`, per
channel. The dashboard must render them honestly:
- `SMS: not configured` — no credentials / no recipients yet (the
  normal state until Twilio is set up).
- `SMS: sent (test mode)` — mock provider; recorded in
  `sms_outbox.json`, nothing really sent.
- `SMS: sent` — Twilio accepted it (with the `SM...` message id).
- `SMS: failed` — Twilio rejected it; the record's `error` says why
  (usually error 21608, unverified recipient, on trial accounts).

## The email path (documented, not sent from the sandbox)

Gmail is the user's connected mailbox. An email alert would be sent
**via Gmail** to the configured recipients
(`ALERT_EMAIL_RECIPIENTS` in `.env`; the test target used so far is
the alert recipient address — **do NOT send to it from the sandbox**).
Rules for the integrator:
- Subject starts `TEST ALERT — ` when the data is synthetic or from
  an ingested test week, otherwise `OUTBREAK ALERT — `.
- The body must state in plain language whether the cases are real
  (EpiClim / IDSP data) or synthetic test data, and which week the
  alert covers.
- Until the Gmail send is wired, the email channel reports
  `not_configured` — the dashboard must show that, not pretend an
  email went out.

## What the SMS says

`format_alert_sms(alert)` produces one short plain-language message
(about 2 SMS segments), e.g. for the synthetic TEST week:

> TEST ALERT: Dengue surge in Maharashtra, week of 2026-12-14.
> 180 cases expected, above the alert level of 20. This is TEST
> data, not a real outbreak. 180 cases in the week of 2026-12-14,
> above the threshold of 20.0 (2x the prior-4-week average of 10.0).
> Check the tracker dashboard for details.

Real alerts start `OUTBREAK ALERT:` instead, and never carry the
"TEST data" line. The word TEST is first so a drill can never be
mistaken for a real outbreak.

## Testing (mock mode — no real SMS, no Twilio call)

```
cd build/backend
python sms.py            # sends 2 mock messages, prints the delivery records
cat sms_outbox.json      # the recorded outbox
```

Expected: provider `mock`, two records with `status: "sent"`,
`mock_id` values like `mock-...`, and the alert SMS starting
`TEST ALERT:`. Nothing leaves the machine.

The same check through the Stage 4 provider (MSG91/Twilio
interface, test mode) is covered by the tests — no network call:

```
cd build/backend
python -m pytest tests/test_twilio.py -v
```

That suite includes the Pune TEST flow: a 60-case Urgent alert
for Pune, Dengue, week of 2026-12-14, sent through the Twilio
adapter with `SMS_TEST_MODE=true` — logged as `test-logged`
with the body starting `TEST ALERT URGENT:`, and the test fails
loudly if any code path touches the network.

## The ONE real Twilio test — only with her go-ahead, to her own number only

Do NOT run this until Vaishnavi says go and gives her own
verified number. One message, to that number only, never to an
unconsented number.

1. In the Twilio Console, verify her number first (Console >
   Phone Numbers > Verified Caller IDs — Twilio texts it a code).
   An unverified number fails with error 21608.
2. On her laptop, in `build/backend/.env` (never committed), set:
   ```
   SMS_PROVIDER=twilio
   SMS_TEST_MODE=false
   TWILIO_ACCOUNT_SID=AC...   (from the Console, starts with AC)
   TWILIO_AUTH_TOKEN=...      (from the Console, treat like a password)
   TWILIO_FROM_NUMBER=+1...   (her Twilio number, E.164)
   ALERT_SMS_RECIPIENTS=+91...  (her own verified number only, E.164)
   ```
3. From `build/backend`, with the project venv active:
   ```
   python -c "from sms_provider import TwilioProvider, InMemoryOutbox, send_alert_sms; from datetime import date; alert={'id':1,'district_id':422,'district_name':'Pune','state_ut':'Maharashtra','disease':'Dengue','period_start':date(2026,12,14),'period_end':date(2026,12,20),'level':'Urgent','plain_reason':'60 cases today vs 10.0 average.','counts_json':{'cases_today':60,'baseline_4w_avg':10.0,'threshold':50},'data_dates':'2026-12-14..2026-12-20','source':'clinic','is_test':True}; print(send_alert_sms(alert,[{'phone':'+91...','email':'officer@example.in','consent':True,'opted_out':False,'verified':True}],'ALERT_URGENT',outbox=InMemoryOutbox()))"
   ```
   Replace `+91...` with her own verified number. Expect one
   outbox record with status `sent` and a `provider_msg_id`
   starting `SM`, and one SMS arriving on her phone starting
   `TEST ALERT URGENT:`.
4. If it fails: read the record's `note`. Error 21608 means the
   number is not verified — verify it in the Console and retry.
   Error 21211 means the number is not valid E.164. After 3
   failed attempts the message falls back to email (see
   `docs/ALERTS.md`).
5. Immediately set `SMS_TEST_MODE=true` again in `.env` until
   DLT approval exists and live sending is approved. A trial
   SMS is a test of the plumbing, not approval to send live alerts.

## Still missing for real deployment

- `main.py` wiring (the one call above) — not done here on purpose.
- Real Twilio credentials + verified recipient numbers + a paid
  account after the 30-day trial.
- The Gmail email send (documented path only so far).
- A recipients list owned by a real admin (currently `.env` only).
- No delivery retries, no rate limiting, no audit log beyond
  `sms_outbox.json` (mock) / Twilio's own logs.
