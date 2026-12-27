# Render feature test — live, 27 December 2026

Tested live on Render, 27 December 2026, 19:21–19:35 IST (13:51–14:05 UTC).
No code was changed, nothing was redeployed, no money was spent, no real
SMS or email was sent, no report was submitted.

- Backend: https://epidemic-backend-istm.onrender.com
- Frontend: https://epidemic-frontend.onrender.com
- Browser: Mozilla Firefox (Playwright) in the sandbox. Chromium in this
  sandbox cannot reach the internet (its proxy CONNECT fails with
  `ERR_TUNNEL_CONNECTION_FAILED`; Firefox proxy auth works), so
  screenshots are Firefox, not Chrome.
- Frontend wiring: **confirmed working**. The live frontend bundle
  (`/assets/index-BB_3HcH9.js`) contains
  `https://epidemic-backend-istm.onrender.com`, and in the browser the
  app called the backend directly: `GET /api/v2/outbreaks` 200,
  `GET /api/v2/syndromes` 200, `GET /api/v2/syndromic-trends` 200,
  `GET /alerts` 200. No relative `/api` 404 was seen in this run.
- A first batch of backend calls at 13:51 UTC all returned 502 from the
  Render proxy; 60 seconds later the same calls returned 200. The
  backend was mid-redeploy / waking at that moment. See also the
  intermittent 502s below.

## Result table

| # | Feature | URL / endpoint | Result | Exact evidence | Shot |
|---|---|---|---|---|---|
| 1 | Home — app loads, nav, AES feed | https://epidemic-frontend.onrender.com | **PASS** (with map limits, see below) | App loads, title "Epidemic Outbreak & Syndromic Trend Tracker", nav Map / Report / Alerts / Outbreaks / Syndromes / Admin / About the data, disease picker Dengue, "36 states & UTs · 786 districts on the map", AES feed lists Bhandara 7 Oct 2019 · 4 cases, Wardha 9 cases, Muzaffarpur 5 cases, Nagaon 48 cases, Dibrugarh 18 cases | 106 |
| 1a | Home — India map, full country, risk colours | Home, "Show whole India" | **NOT TESTED in this browser** | Headless Firefox in this sandbox has no WebGL2 (`webgl2: false`, even with `webgl.force-enabled`), so the map shows "Map not available: WebGL2 is required to display this map". This is a test-environment limit, not proof the map fails in a real browser. Separately, the map's data call fails on Render (see 1b). | 106, 107, 118 |
| 1b | Home — risk-map data | `GET /api/v2/risk-map?disease=Dengue` | **FAIL** | 502 from the Render proxy at 22.3 s (curl, 120 s timeout) and 502 in the browser; console: "CORS header 'Access-Control-Allow-Origin' missing. Status code: 502." Home shows "Loading risk data…", "Connecting…", then "Week — No weeks available". The map therefore has no risk colours on Render in this run. | 106, 118 |
| 2 | Trend — Maharashtra Dengue | `GET /trend?state=Maharashtra&disease=Dengue&weeks=1` | **PASS** | 200, `total_cases: 10548`, `weeks_available: 662`, last week 2022-05-16, 33 cases | — (API) |
| 2a | District trend + uppercase state | `GET /trend?state=MAHARASHTRA&disease=Dengue&district=Pune&weeks=4` | **PASS** | 200, `total_cases: 596`, 4 weeks, last week 2022-05-16, 33 cases. Uppercase state no longer 404s. | — (API) |
| 2b | District panel in the browser | Home map click | **NOT TESTED** | Could not click a district: no map canvas renders in headless Firefox (no WebGL2, see 1a). The trend and forecast-reasons APIs the panel uses both pass (2a, 3a). | 108 |
| 3 | Forecast `/forecast2` | `GET /forecast2?top=5` | **FAIL** | 502 from the Render proxy at 18.4 s (curl, 300 s timeout). Same as the two earlier 502s. The model does not finish on the free tier in this run. | — (API) |
| 3a | Forecast reasons | `GET /api/v2/forecast-reasons?state=Maharashtra&district=Nagpur&disease=Acute Diarrhoeal Disease` | **PASS** | 200, 6 reasons, e.g. "Most recent report: 2022-06-13, 47 case(s)", "Same-season rate: reported in this calendar week in 3 past year(s) (33%)", "Model: hgb_outbreak_prob_v1, pooled PR-AUC 0.048 — low skill: investigate, do not treat as confirmed. These are the model's inputs in words, not SHAP values." | — (API) |
| 4 | Outbreaks screen | `GET /api/v2/outbreaks` + Outbreaks screen | **PASS** | API 200 in 2.6 s, `count: 44`, `as_of_date: 2022-06-13`. Screen (after a 20 s wait — it loads slowly) shows "44 detected signals, 44 AES clusters", Bhandara 2019-10-07 peak 4, Wardha peak 9, Muzaffarpur peak 5, each "investigate, never confirmed Nipah". First 5 s screenshot showed an empty list area; the content appears only after ~20 s. | 109, 119 |
| 5 | Syndromes screen | `GET /api/v2/syndromes`, `GET /api/v2/syndromic-trends?syndrome=Febrile (vector-borne fever)` | **PASS** | API 200: Diarrhoeal 5,896 rows / 383,054 cases; Febrile 2,977 / 409,525; Neurological/AES 111 / 3,848. Screen shows Febrile "rising", "10,992 reported cases in the EpiClim stream · newest data 2022-06-13", trend chart, mapping table, and "Respiratory syndrome: not tracked. No respiratory disease label exists in EpiClim 2009–2022, and COVID is not in the file." | 110, 120 |
| 6 | Alerts screen | `GET /alerts`, `GET /alerts/v2`, Alerts screen | **PARTIAL** | `GET /alerts` 200, `[]` — no alerts exist on the Render database. `GET /alerts/v2` 401 "Login required." (logged out, expected). Screen renders: "No alerts match these filters", "Source: GET /alerts (v2 feed not live yet — delivery status unavailable)", alert-settings form (device-local). No test alert exists on Render, so acknowledge / close could not be exercised without creating one — not done, to avoid polluting live data. | 111, 117 |
| 7 | Report screen | Report screen | **PARTIAL** | Form renders: name, facility/clinic, State (Maharashtra), "Disease or syndrome" (Dengue), hint "No diagnosis yet? Pick a syndrome — fever, diarrhoea or brain fever — and file the symptom count", District, Week (Monday date), Cases, Deaths, Notes. Header: "Works offline — a report that cannot be sent is queued on this device." No report was submitted (would pollute live data). The syndrome dropdown options were not opened in a screenshot in this run. | 112 |
| 8 | Admin + login | Admin screen, Sign in dialog | **PARTIAL** | Admin screen renders: Users ("User management is not available — the server has no user-list endpoint yet"), "Import weekly data" CSV upload, "Data freshness and errors" — Data ends 16 May 2022, Latest Maharashtra dengue week 16 May 2022, Database mode postgres, Live feed not_available. Sign in dialog opens: Username, Password, Sign in button. No login was attempted: the admin account is unconfirmed (create_admin was last seen failing on missing --email/--name), and no password was invented. | 113, 115 |
| 9 | Beds + infrastructure | `GET /api/v2/beds?state=…`, `GET /api/v2/infrastructure?state=…` | **PARTIAL** | Maharashtra: 200, infrastructure total_beds **73,466**, source Health Dynamics of India 2024-25, as on 2025-03-31. Telangana: **29,063**. Hospitals list is empty (`hospitals: []` — "No hospital has reported free-bed counts yet"). **India total FAILS on Render:** `GET /api/v2/infrastructure?state=India` 200 but `infrastructure: null`, note "No verified infrastructure data for this state. Run db/load_infrastructure.py after db/migrate.py." The All-India row (10,31,914) is not in the Render database. | — (API) |
| 10 | About the data | About screen | **PASS with one stale figure** | Sources, dates and limits all shown: EpiClim Zenodo 14580510, 791 districts; forecast model hgb_outbreak_prob_v1; honest Prophet/XGBoost line — "they lost to predicting zero on Maharashtra dengue (2021 MAE: predicting zero 8.94 vs Prophet 14.1 cases/week), so the product no longer uses them for forecasting"; Nipah/AES "investigate, never confirmed"; grey = no data, never safe; duplicates 1,096 rows in 496 groups; data ends 2022. **Stale figure:** About quotes the 2022-23 bed totals (Maharashtra 62,289; Telangana 21,612; India 8,18,661 as on 31 Mar 2023) while the live API serves the 2024-25 edition (73,466 / 29,063 / India row missing). | 114 |
| 11 | Phone 360 px | Home + Alerts at 360×800 | **PARTIAL** | App loads; header shows all 7 nav items (Map, Report, Alerts, Outbreaks, Syndromes, Admin, About) but the row scrolls horizontally — in the screenshot "Syndromes" is cut off at the right edge and Admin/About are off-screen until scrolled. Alerts screen renders and fits at 360 px. Map area shows the same WebGL2 message as desktop (test-env limit). | 116, 117 |
| 12 | IDSP / data-status | `GET /data-status` | **PASS** | 200, `data_ends: 2022-05-16`, `last_maharashtra_dengue_week: 2022-05-16`, `database_mode: postgres`, live feed `not_available` — "No public machine-readable live weekly district feed exists. IHIP … is login-only with no public export/API." Admin screen shows the same dates. | — (API), 113 |

## What failed, in one place

1. **`/forecast2` — FAIL.** 502 at 18.4 s, third time. The forecast model does not complete on the Render free tier.
2. **`/api/v2/risk-map` — FAIL.** 502 at 22.3 s, plus a CORS error in the browser console (the 502 response carries no CORS header). Home shows "No weeks available" and no risk colours.
3. **India infrastructure total — FAIL on Render.** Maharashtra 73,466 and Telangana 29,063 work; India returns `infrastructure: null`. The All-India row was not loaded into the Render database.
4. **Backend 502s intermittently.** At 13:51 UTC every backend endpoint except `/` returned 502; a minute later they returned 200. After the `/forecast2` / `/risk-map` calls, a `/trend` call also 502'd once, then recovered. The free-tier service appears to restart / run out of memory on the heavy endpoints.
5. **About page bed totals are the old edition** (2022-23: 62,289 / 21,612 / 8,18,661) while the API serves 2024-25 (73,466 / 29,063).

## What was not tested

- District panel click (no WebGL2 in headless Firefox; map does not render here).
- Full India map top-to-bottom in a browser (same WebGL2 limit; the map was verified in real Chromium on 27 Dec 2026, shots 103–105, but not in this run).
- Login with a real admin account (account unconfirmed; no password invented).
- Acknowledge / close of an alert (no alert exists on the Render database).
- Submitting a clinic report (deliberately not done — would pollute live data).
- The 3D hero (collapsed by default; not opened in this run).

## Screenshots

106 home desktop · 107 home after "Show whole India" · 108 district click attempt (map unavailable, WebGL2) · 109 outbreaks (early, still loading) · 110 syndromes (early, still loading) · 111 alerts desktop · 112 report · 113 admin · 114 about · 115 sign-in dialog · 116 home phone 360 px · 117 alerts phone 360 px · 118 home retry (WebGL2) · 119 outbreaks after 20 s wait · 120 syndromes after 20 s wait. (121 was a duplicate of 112 and was removed.)
