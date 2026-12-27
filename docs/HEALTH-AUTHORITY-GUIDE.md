# Health-authority user guide — epidemic tracker

Plain words, for the people who will actually use this system. No
technical background needed. If a sentence here is unclear, that is
the guide's fault, not yours — ask the project team to fix it.

**What this system is, in one line:** a dashboard that watches
weekly disease reports, forecasts next weeks' cases, warns when a
surge is coming, and turns a forecast into "how many hospital beds
we will need".

**Data it uses today:** weekly district disease reports for India,
2009 to May 2022 (EpiClim / IDSP data, 8,984 rows). Maharashtra
dengue is the tested example: 378 rows, 10,548 cases.

---

## 1. Who uses it

| Person | What they do with it |
|---|---|
| **District surveillance officer (DSO)** | Checks their own district every week: cases so far, the forecast, and whether an alert has fired for their district. First to act when an alert fires. |
| **State surveillance officer** | Watches all districts in the state on one screen. Compares districts, decides where to send teams and beds, and passes serious alerts up. |
| **Hospital administrator** | Checks "beds needed" for the next 4 weeks for their state, and prepares beds, staff and supplies before the surge arrives. |

There is **no login yet**. Anyone who can open the dashboard can see
everything. Do not put patient names or any personal details into
this system — it only ever holds weekly case counts per district,
never individual patient records.

---

## 2. What each person sees and does

Open the dashboard at `http://localhost:5173` (on the laptop where
the system is running). Pick the state and disease at the top.
Maharashtra + Dengue is the default, and the one that has been tested.

**District surveillance officer — your screen:**
- **Trend graph:** weekly reported cases (blue line) and the forecast
  for the next 4 weeks (orange, dashed). If the orange line climbs
  steeply, cases are expected to rise.
- **District table:** districts ranked by total cases. Click your
  district to see its last 8 weeks. A district that shows "no data"
  means no cases were reported there for that disease — it does **not**
  mean zero was measured; it means nothing was reported.
- **Surge alerts:** any alert that has fired, newest first. Press
  "Check for alerts" to run the check now.

**State surveillance officer — your screen:**
- Everything the DSO sees, for the whole state.
- **District ranking:** which districts are worst, so you know where
  to send teams first.
- **Models box:** the test scores (Prophet vs XGBoost) and the verdict
  "Prophet is the main forecaster". Use this when someone asks "how
  good is this forecast?" — the honest answer is in the numbers there
  (Prophet 2021 error: 14.1 cases/week on average).

**Hospital administrator — your screen:**
- **Bed capacity box:** total beds in the state vs beds needed for the
  next 4 weeks. Example: Maharashtra has **62,289** total beds;
  Telangana has **21,612** (Health Dynamics of India 2022-23, MoHFW,
  as on 31.03.2023). "Beds needed" = forecast cases × 10%.
- The 10% is an **assumption** (about 1 in 10 dengue cases needs a
  hospital bed), not a measured rate. Say so if anyone asks.
- The box shows **total** beds, not beds free right now. There is no
  live "beds free now" feed. Treat the number as capacity planning,
  not a live bed count.

---

## 3. The daily / weekly routine

**Every Monday morning (weekly check, about 15 minutes):**
1. Open the dashboard. Check the **alerts box** first — any new alert?
2. Look at the **trend graph** for your state and disease. Is the
   forecast rising?
3. Check the **beds box**. If beds needed is climbing, tell your
   hospitals early — beds take time to prepare.
4. If an alert fired, follow Section 4 below. If nothing fired, you
   are done for the week.

**Every day during an active alert (until it is closed):**
1. Check the alerts box for updates.
2. Call the affected district(s) and confirm the numbers (Section 4,
   step 2).
3. Update the state officer on beds prepared and teams sent.

**Once a month:**
- Check the **models box**. If the forecast has been wrong for several
  weeks in a row, tell the project team — the model may need
  re-training on newer data.

---

## 4. What to do when an alert fires

An alert means: **the biggest forecast week is more than 2× the
average of the last 4 real weeks.** Example (Maharashtra dengue):
last 4 weeks averaged 10.5 cases/week, so the alert fires if the
forecast goes above 21 cases in a week. The alert message on the
dashboard shows the exact numbers.

Do these steps in order. Do not skip step 2 — a forecast is a
prediction, not a confirmed outbreak.

1. **Read the alert carefully.** Note the state, disease, the week it
   is about, the forecast cases, and the threshold it crossed. All of
   this is in the alert message on the dashboard.
2. **Verify with the district.** Call the district surveillance
   officer for that district. Ask: are cases actually rising this
   week? Are hospitals seeing more fever cases? Is there a local
   cause (rain, a festival gathering, a water problem)? If the
   district says cases are flat, treat the alert as a watch — keep
   checking daily, but do not declare an outbreak on the forecast
   alone.
3. **If the district confirms a rise:** tell the state surveillance
   officer the same day. Share the alert numbers (forecast, threshold,
   last-4-week average) so the state can compare districts.
4. **Prepare beds.** Tell hospital administrators in the affected
   district(s) the "beds needed" number from the dashboard, and the
   week it is needed by. Ask them to confirm how many beds they can
   free, and by when. Remember: the dashboard shows total beds, not
   free beds — the hospital must confirm what is actually free.
5. **Alert the hospitals.** The system today shows alerts **in the
   dashboard and through its API only**. There is no SMS yet. So a
   person must pass the alert on: phone the hospitals, or send it on
   the official channel your state already uses (email, WhatsApp
   group, or the IDSP reporting chain). Do not assume the hospital
   saw the dashboard.
6. **Send a field team if the state officer agrees.** Standard
   outbreak steps: confirm cases, look for the source (water,
   mosquitoes, contacts), and start control measures.
7. **Close the alert.** When the district reports cases falling for
   2 weeks in a row, note it down and stop the daily checks. Keep the
   alert on record — the dashboard keeps the list, newest first.

---

## 5. What to do when the Nipah track flags a cluster

Nipah is different: **it is not forecast.** Only 113 Nipah cases in
25 years in India is far too few to train a forecaster. Instead the
system watches for clusters of brain-fever (AES — Acute Encephalitis
Syndrome) cases, because Nipah often first appears as AES.

The Nipah box on the dashboard shows the event watch: 44 AES
clusters flagged in 17 districts (in the 2009–2022 data), and the
latest real outbreak — Telangana, December 2026: 7 cases, 5 deaths,
last case 12 December 2026.

**If a new AES cluster is flagged:**
1. **Treat it as urgent.** Nipah kills about 7 in 10 people who get
   it (78 deaths out of 113 cases, 2001–2026). Do not wait for the
   weekly routine — act the same day.
2. **Call the district immediately.** Ask: how many AES cases this
   week, in which villages, and are any patients very sick or dead?
   Ask about the known Nipah clues: contact with bats or date-palm
   sap, or contact with a sick person.
3. **Tell the state officer and the state health department the same
   day.** Nipah is a notifiable, high-risk disease — it goes up the
   chain at once, not at the weekly check.
4. **Send samples for testing.** Nipah can only be confirmed by a
   lab test (NIV Pune is the reference lab). The cluster flag is a
   warning, not a diagnosis — it says "look here now", not "this is
   Nipah".
5. **Start contact tracing while waiting for results.** List everyone
   who was in close contact with each sick person. Ask them to watch
   for fever for 21 days and to report at once if they fall sick.
   The project has a contact-monitoring template for this
   (`build/nipah/contact_monitoring_template.csv`).
6. **Prepare isolation beds.** Any suspected Nipah patient must be
   isolated at once, and staff must use full protective gear (mask,
   gloves, gown). Do not wait for the lab result to isolate.
7. **Do not announce "Nipah" publicly until the lab confirms it.**
   Say "a cluster of brain-fever cases is being investigated". A
   false Nipah announcement causes panic; a late one costs lives —
   so investigate fast, and announce only what is confirmed.

---

## 6. Honest limits — what this system cannot do yet

Say these openly. A system that hides its limits will be trusted
once and then never again.

1. **The data ends in May 2022.** The dashboard's cases, forecasts
   and alerts all come from data that ends 16 May 2022. Until the
   state supplies new weekly IDSP reports, the system cannot see
   anything that happened after that — including the December 2026
   Telangana Nipah outbreak, which is listed separately in the Nipah
   box from news and WHO reports, not from the data. There is no live
   IDSP feed yet.
2. **The forecast is for January 2022, not next week.** The model was
   trained on data up to the end of 2021, so it forecasts the first 4
   weeks of January 2022. It is a tested forecast (Prophet's average
   error was 14.1 cases/week on the full 2021 test), but it is not a
   live "next week from today" forecast. That needs new data first.
3. **Beds are totals, not live availability.** The bed numbers are
   real totals from "Health Dynamics of India 2022-23" (India
   8,18,661; Maharashtra 62,289; Telangana 21,612), but no hospital
   reports live free beds into this system. "Beds needed" is forecast
   cases × 10%, and the 10% is an assumption, not a measured rate.
4. **Nipah is event-based, not forecast.** The system can flag an AES
   cluster and say "look here" — it cannot predict the next Nipah
   case, and it cannot see a cluster until the weekly reports arrive.
5. **No SMS yet.** Alerts appear in the dashboard and through the
   system's API only. Until an SMS gateway is added, a person must
   pass every alert on by phone or on the state's own channel.
6. **No login yet.** Anyone who can open the dashboard sees
   everything. Do not put patient names or personal details into it.
7. **District view is a table, not a map.** Districts are ranked in a
   list (Maharashtra only). There is no map view yet.
8. **No reason is shown for an alert yet.** The system says an alert
   fired and shows the numbers, but does not yet explain which factor
   (rain, temperature, last week's cases) pushed it over the limit.
   That explanation (SHAP) is planned, not built.

---

## 7. Starting the system (for the person who runs it)

One command, in the `iomp-project/build/` folder, after Docker
Desktop is installed and running:

```bat
docker compose up --build
```

Then open `http://localhost:5173`. The first time only, the real data
must be loaded into the database (see `build/docker-compose.yml` for
the one-time load command). If the dashboard says "Backend not
running", the backend container has not finished starting — wait a
minute and reload. The first forecast takes a few extra minutes
because the forecasting engine builds itself once.

To stop it at the end of the day: `docker compose stop`. Your data
stays saved. Next time, `docker compose start` brings it back.

---

## 8. Who to call when something is wrong

| Problem | What to do |
|---|---|
| Dashboard will not open | Check Docker Desktop is running; check `docker compose ps` shows all 3 containers up |
| Dashboard says "Backend not running" | Wait 1 minute and reload; the backend takes longer to start than the dashboard |
| A number looks wrong | Note the state, disease, district and week, and tell the project team — do not edit the data file yourself |
| An alert fired and you are unsure | Verify with the district first (Section 4, step 2) — a forecast is not a confirmed outbreak |
| A suspected Nipah case | Same-day escalation (Section 5) — do not wait for the weekly routine |
