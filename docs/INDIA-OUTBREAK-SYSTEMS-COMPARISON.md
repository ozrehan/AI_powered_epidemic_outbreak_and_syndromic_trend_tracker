# Current systems used to detect disease outbreaks in India — proofs and images — compared with our system

**Project:** AI-Powered Epidemic Outbreak & Syndromic Trend Tracker
**Date:** 25 December 2026 · **Status of our system:** prototype

## The short answer

India already has a national outbreak-detection system. It is called **IDSP**, and it now runs on a digital platform called **IHIP**. It collects reports from health workers, doctors and laboratories in every district, and a team at the National Centre for Disease Control (NCDC) in Delhi watches for outbreaks and sends Rapid Response Teams to investigate.

Our system **does not replace IDSP or IHIP**. It is a prototype that sits on top of the same kind of data and adds three things the national system does not do in one place: **forecasting** (how many cases next week), **explained alerts** (why the alert fired), and **bed planning** (how many beds the forecast says we may need). It cannot do what IDSP does — live national reporting, a laboratory network, and real response teams — and this document says that openly.

Three lines to remember:

1. **IDSP–IHIP finds outbreaks as they happen, across the whole country, in near real time.** In 2025 it recorded 2,285 outbreaks, about 40 a week.
2. **Our system forecasts them before they happen, on old data.** Prophet predicts next-week dengue cases (Maharashtra 2021 error: 14.1 cases/week), and every alert carries a reason.
3. **Ours is a prototype, not a replacement.** Its data ends in May 2022, it has no live feed, no laboratory link, and no SMS. IDSP has all three.

## 1. How to read this document

- **Sections 2–3** describe the systems India actually uses today, with the official numbers and the source for each number.
- **Section 4** describes our system, with screenshots of it running.
- **Section 5** is the comparison table. Read it first if you are short on time.
- **Section 6** lists our proofs — the files we can show as proof.
- **Section 7** lists every source, with its web address and the date it was checked (25 December 2026).
- Plain words are used throughout. Where a technical word is unavoidable, it is explained in one line.
- Two pictures in this document are **diagrams drawn for this document**, not screenshots. They are labelled as such. No government dashboard screenshot has been faked.

## 2. How India detects an outbreak today

![Diagram: how India detects an outbreak today — IDSP on IHIP (drawn diagram, not a screenshot)](comparison_images/diagram-idsp-flow.png)

*Figure 1 — The national flow, drawn for this document. Health workers, doctors and laboratories report; IHIP carries the reports; the Central Surveillance Unit watches; a Rapid Response Team investigates.*

An outbreak in India is normally found in one of four ways:

1. **A health worker notices symptoms** (syndromic surveillance) and files an **S form**.
2. **A doctor diagnoses a disease** from symptoms and examination (presumptive surveillance) and files a **P form**.
3. **A laboratory confirms it** with a test (laboratory surveillance) and files an **L form**.
4. **Someone in the media or the public reports it** — the Media Scanning and Verification Cell reads newspapers and television every day, and anyone can phone the toll-free number **1075**.

The reports flow upward: sub-centre → district → state → centre. Even when there is nothing to report, a **NIL (zero) report is mandatory every week**, so silence means "nothing happened", not "nobody reported".

## 3. The current systems, one by one

### 3.1 IDSP — Integrated Disease Surveillance Programme

- **What it is:** India's national programme for finding and responding to outbreaks of epidemic-prone diseases.
- **Who runs it:** The National Centre for Disease Control (NCDC), Ministry of Health and Family Welfare, Government of India.
- **Since:** Launched **November 2004** with World Bank assistance; now under the National Health Mission.
- **How it detects an outbreak:** Weekly reports (Monday–Sunday) in three forms — **S** (suspected, by health workers), **P** (presumptive, by clinicians), **L** (laboratory-confirmed, by laboratories). When cases in an area rise above the usual level, the District and State Surveillance Units analyse the trend and a **Rapid Response Team (RRT)** investigates.
- **Scale (2025, from NCDC):** S form — 184,895 reporting units, 142,888 reported (77%). P form — 43,180 units, 35,003 reported (81%). L form — 36,414 units, 29,949 reported (82%). Average reporting over April 2025–March 2026: S 78.31%, P 82.01%, L 83.40%.
- **Outbreaks recorded:** 554 in 2020, 728 in 2021, 1,027 in 2022, 1,862 in 2023, **3,020 in 2024**, 2,285 in 2025. In 2026, 411 outbreaks had been reported by the 10th week (ending 8 March 2026). On average about **40 outbreaks a week** reach the Central Surveillance Unit.
- **Strengths:** Covers the whole country; three levels of proof (symptoms → doctor → lab); trained response teams at district, state and national level; a 24×7 call centre (1075) since 2008; a media-scanning cell since 2008 (5–6 media alerts a day, 14,533 scanned by 31 March 2026).
- **Limits:** Reporting is not complete — about one in five reporting units does not send the weekly S form. It watches for outbreaks that are already rising; it does not forecast next week's cases. It does not plan hospital beds.
- **Source:** NCDC, "IDSP Key Activities & Achievements", https://ncdc.mohfw.gov.in/includes/About/CentresAndDivision/IDSP.php ; IDSP, "About IDSP", https://idsp.mohfw.gov.in/index1.php?lang=1&level=0&linkid=313&lid=1592

![Goa IDSP media bulletin, 27 June 2023 — a real IDSP output: recovery rate, cases, deaths and tests, published by the Directorate of Health Services, Goa](comparison_images/goa-idsp-bulletin.jpg)

*Figure 2 — What IDSP output looks like in public. Goa IDSP media bulletin, 27 June 2023: 263,303 total cases, 4,014 deaths, 19 active cases. Source: https://www.goa9media.com/2023/06/27/daily-covid19-bulletin-53/ (image: https://www.goa9media.com/wp-content/uploads/2023/06/Daily-COVID19-Bulletin_27-06-23-1.jpg). This is a COVID-19 bulletin; IDSP bulletins are published the same way for other diseases.*

### 3.2 IHIP — Integrated Health Information Platform

- **What it is:** The digital platform IDSP now runs on. It is not a separate programme — it is IDSP's new way of reporting.
- **Who runs it:** IDSP / NCDC, Ministry of Health and Family Welfare.
- **Since:** Soft-launched in selected districts of seven states on 26 November 2018; launched nationally on **5 April 2021**.
- **How it detects an outbreak:** The same S, P and L forms, but entered **case by case, in near real time**, instead of weekly paper totals. It covers **33+ health conditions** (up from 18 under the old system), including special surveillance for ILI/SARI, COVID-19 and monkeypox. Every case is **geocoded** (given a map location), so officers can see hotspots on a map. It works on desktop and an Android app.
- **Scale:** All **36 States/UTs have completely migrated** to IHIP.
- **Strengths:** Near-real-time instead of weekly; one case = one record, so trends can be analysed properly; maps built in; public and private hospitals and laboratories report on it.
- **Limits:** It is a reporting and viewing platform. It does not forecast, it does not explain an alert with reasons, and it does not estimate beds needed. Reporting still depends on facilities entering data — the same completeness gap as IDSP.
- **Source:** Lok Sabha Unstarred Q. No. 907, answered 26 July 2024, https://sansad.in/getFile/loksabhaquestions/annex/182/AU907_yZyFEa.pdf?source=pqals ; IHIP vs IDSP guide, https://ihipportal.com/ihip-vs-old-idsp-portal/

![IHIP login page at ihip.mohfw.gov.in/idsp — the real portal health officers sign into (video still; the username visible in the still is the video maker's own)](comparison_images/ihip-login.jpg)

*Figure 3 — The IHIP login page, ihip.mohfw.gov.in/idsp. This is a still from a public video about the portal (source page: https://ceoi.sk/detail/ihip-heat-stroke/ ; image: https://i.ytimg.com/vi/rpbQFc2F3Mg/maxresdefault.jpg). It proves the portal exists and is login-protected; it is not a screenshot taken by us. The IDSP helpdesk number shown is 1-800-180-1104.*

![NCDC–IDSP Central Surveillance Unit, Delhi — the team that watches the national picture (photograph from a public post)](comparison_images/ncdc-csu-meeting.jpg)

*Figure 4 — Inside the NCDC–IDSP Central Surveillance Unit in Delhi. The wall sign reads "NCDC – IDSP Central Surveillance Unit". Source: public post, https://pbs.twimg.com/media/G1NYFvQWoAAfNtx.jpg. Included to show the human team behind the system; it is not an official NCDC photograph.*

### 3.3 NCDC — National Centre for Disease Control, and the response teams

- **What it is:** The nodal agency for disease surveillance in India. The Director of NCDC is the Project Director of IDSP.
- **How it works:** The **Central Surveillance Unit (CSU)** in Delhi receives outbreak reports every week, compiles alerts weekly, and coordinates the national response. **State Surveillance Units** sit in every state/UT headquarters and **District Surveillance Units** in every district. **Rapid Response Teams** at district, state and national level investigate an outbreak on the ground — confirming the case definition, finding the source, tracing contacts and controlling spread.
- **Also at NCDC:** the **Media Scanning and Verification Cell** (since 2008), the **Strategic Health Operations Centre (SHOC)**, and the **Public Health Emergency Operations Centre (PHEOC)**, which was activated for the Nipah outbreak in Telangana in December 2026.
- **Strengths:** A real, staffed chain from village to Delhi, with people who can go to a village the same day. This is the part no software can replace.
- **Limits:** It reacts to reports; it does not predict. Its speed depends on reporting reaching it.
- **A live example — Nipah, Telangana, December 2026:** the first cases were confirmed on 2 December 2026. The same day the Union Health Ministry deployed a **National Joint Outbreak Response Team** (NCDC, ICMR–National Institute of Epidemiology, ICMR–National Institute of Virology Pune, Department of Animal Husbandry and Dairying, Ministry of Environment, Forest and Climate Change) and stationed an ICMR mobile BSL-3 laboratory near Hyderabad. As of 13 December 2026: **7 cases, 5 deaths**. WHO assessed the global risk as low (Disease Outbreak News 2026-DON634, 19 December 2026).
- **Source:** NCDC IDSP page (see §3.1); ECDC, "Nipah virus disease – India – 2026", https://www.ecdc.europa.eu/en/public-health-events/2026-eip-00042/2026-12-14 ; WHO DON634, https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON634

### 3.4 ICMR–VRDL network and NIV Pune — the laboratory backbone

- **What it is:** The laboratory network that confirms what a disease actually is. A suspected case becomes a confirmed case only here.
- **Who runs it:** The Indian Council of Medical Research (ICMR), Department of Health Research.
- **Scale:** **167 Virus Research and Diagnostic Laboratories (VRDLs) sanctioned** — 11 regional, 27 state and 129 medical-college laboratories (Lok Sabha Unstarred Q. No. 5545, answered 27 March 2026; same figure in the Department of Health Research revised guidelines, amended 9 November 2026). An earlier reply (Lok Sabha Unstarred Q. No. 2269, 1 August 2025) gave 165 sanctioned. An ICMR snapshot of 23 December 2025 and a July 2026 press release gave 163 — the count rose as new laboratories were sanctioned, so 163 is out of date as the current figure.
- **The top laboratory:** **ICMR–National Institute of Virology (NIV), Pune** — set up in 1952 as the Virus Research Centre, renamed NIV in 1978. It is the national reference laboratory for Nipah and other high-risk viruses, and runs the **RAMBAAN mobile BSL-3 laboratory** (India's first indigenous mobile BSL-3 lab, inaugurated at Nashik in February 2022; used in Kozhikode 2023 and Malappuram 2024, and stationed near Hyderabad for the Telangana Nipah outbreak in December 2026).
- **How it detects an outbreak:** It does not find outbreaks by itself — it confirms them. A VRDL runs ELISA and RT-PCR tests; NIV confirms the rare and dangerous ones. In West Bengal in January 2026, two suspected Nipah cases were first found by the VRDL at AIIMS Kalyani and sent to NIV Pune for confirmation.
- **Strengths:** Confirmed diagnosis; a network that reaches medical colleges across 27 States and 5 UTs; mobile BSL-3 capacity that can be driven to an outbreak.
- **Limits:** Testing takes time (sample transport, laboratory time). It cannot forecast, and it cannot tell a hospital how many beds to prepare.
- **Source:** ICMR, https://www.icmr.gov.in/ ; Lok Sabha Unstarred Q. No. 2269, answered 1 August 2025; Lok Sabha Unstarred Q. No. 5545, answered 27 March 2026; Press Information Bureau, 21 July 2026, https://www.pib.gov.in/PressReleasePage.aspx?PRID=2286953&reg=48&lang=2 ; ECDC Nipah page (see §3.3).

### 3.5 NVBDCP / NCVBDC — National Vector Borne Disease Control Programme

- **What it is:** The umbrella programme for six mosquito- and vector-borne diseases: **malaria, dengue, chikungunya, Japanese encephalitis, kala-azar and lymphatic filariasis**.
- **Who runs it:** The National Center for Vector Borne Diseases Control (NCVBDC), Ministry of Health and Family Welfare, under the National Health Mission.
- **Since:** Launched in **2003–04** by merging the anti-malaria, filaria, kala-azar and Japanese encephalitis programmes.
- **How it detects an outbreak:** Active, passive and sentinel surveillance, with early case detection and rapid diagnostic tests; states report in real time on the **IHIP–VBD portal**. It also does the control work — indoor residual spraying, long-lasting insecticidal nets, larval control and source reduction — and the treatment (for example, NS1 antigen ELISA for dengue in the first 5 days of fever, IgM ELISA after day 5).
- **Goal:** Malaria elimination (zero indigenous cases) by 2030, under the National Framework for Malaria Elimination 2016–2030.
- **Strengths:** It is the only system that both watches a disease and controls the mosquito that spreads it. It has district officers (DVBDCOs) and field workers in every district.
- **Limits:** It covers only vector-borne diseases. It does not forecast cases, explain alerts, or plan beds. Dengue surveillance in India has been described in the published literature as mostly passive, sentinel and hospital-based.
- **Source:** Lok Sabha Unstarred Q. No. 293, answered 22 July 2025, https://sansad.in/getFile/annex/268/AU293_aPVcG0.pdf?source=pqars ; "The Organization, Implementation, and Functioning of Dengue Surveillance in India", *Int. J. Environ. Res. Public Health* 2019, https://pmc.ncbi.nlm.nih.gov/articles/PMC6407027/

### 3.6 HMIS — Health Management Information System

- **What it is:** The portal on which health facilities report the **services they delivered** each month — deliveries, immunisations, OPD and IPD visits, tests, surgeries, staffing and infrastructure.
- **Who runs it:** Ministry of Health and Family Welfare, for the National Health Mission.
- **Since:** Launched **October 2008**; about **2.25 lakh health facilities** upload data every month.
- **How it detects an outbreak:** **It does not.** HMIS counts services, it does not watch for disease signals. It is included here because it is often confused with a surveillance system, and because our project once made that mistake.
- **What we verified ourselves (Day 3, 23 December 2026):** the HMIS file `hmis-item-rpt-ind-for-2010-11.csv` (16,724 rows) has **no bed counts and no districts** — zero parameters mention beds. It is state-level service volumes only, for 2010–11. So HMIS cannot be used as a source of bed numbers, and "beds needed" in our system is an estimate, never a measured HMIS figure.
- **Source:** HMIS portal, https://hmis.mohfw.gov.in/ (via the HMIS guide, https://ihipportal.com/hmis/); our own Day 3 check, `workspace/iomp-project/docs/FINAL-TEST.md`.

## 4. Our system

![Diagram: our system (drawn diagram, not a screenshot)](comparison_images/diagram-our-system.png)

*Figure 5 — Our system, drawn for this document. EpiClim data and any new weekly file go into the analytics engine; the dashboard shows the forecast, the heatmap, the beds and the alerts.*

- **What it is:** "AI-Powered Epidemic Outbreak & Syndromic Trend Tracker" — a full-stack web application (FastAPI backend, React dashboard, PostgreSQL + TimescaleDB), an epidemic outbreak and syndromic trend tracking system. A prototype tested on real data in a field-like environment.
- **Data:** **EpiClim** — weekly, district-wise epidemic data for India, 2009–2022, built from IDSP weekly outbreak reports. Zenodo record 14580510, version 1, published 31 December 2024, open access. File `Final_data.csv`, MD5 `a6c961b95a454226e4720ae1745f9f16` (verified against Zenodo's published MD5). Cleaned to `epiclim_clean.csv`: **8,984 rows, 791 districts, 36 States/UTs, 10 disease labels, 796,427 cases**. Dengue: **238,353 cases, 1,634 rows**. (The EpiClim paper reports 238,047 dengue cases; the small difference is our cleaning merging the "Dengue + Chikungunya" and "Dengue + Malaria" labels into dengue.)
- **Models:** **Prophet** (main forecaster — it catches the seasonal pattern, like dengue rising every monsoon) and **XGBoost** (second opinion — it catches rain and temperature effects). Verified by backtesting: Maharashtra dengue, train 2009–2021, test 2022 — Prophet **2021 MAE 14.1 / RMSE 20.4, 2022 MAE 5.9 / RMSE 8.6** cases/week; XGBoost **2021 MAE 14.6 / RMSE 21.4, 2022 MAE 17.4 / RMSE 22.5**. Prophet won, so it stays the main forecaster. **SHAP** explains every alert — it shows which factor pushed the alert.
- **Nipah track:** Nipah has too few cases to forecast (113 cases in 25 years), so it is **event-based, not forecast**: an AES (acute encephalitis syndrome) cluster is flagged when a district-week beats its previous 8-week average by 2, or when there are 3 or more cases with almost no baseline. On the real data: **44 flagged clusters in 17 districts** (biggest: Muzaffarpur, Bihar, week of 11 June 2012 — 341 cases against a baseline of 19.1).
- **Beds:** "Beds needed" = forecast cases × 10% hospitalisation rate — **an assumption, stated openly**. Total beds are the verified government figures (Health Dynamics of India 2022–23, as on 31 March 2023): **India 8,18,661; Maharashtra 62,289; Telangana 21,612**. There is no live "beds free now" source anywhere in India; the dashboard shows totals, never live availability.
- **Tested end to end:** a synthetic TEST outbreak week (Monday 14 December 2026, Maharashtra dengue, 180 cases, labelled TEST everywhere) was ingested through `POST /ingest` (12 rows added, 0 rejected), total cases rose from 10,548 to 10,768, and `POST /alerts/check` fired **alert id 1 — 180 cases against a threshold of 20.0** (twice the prior 4-week average of 10.0). The email for that alert was drafted but **not sent** (Gmail was not connected at the time). Full record: `docs/OUTBREAK-TEST.md`.
- **Honest limits:** data ends **May 2022** (last Maharashtra dengue week: 16 May 2022, 33 cases). No live IDSP feed. No laboratory link. No SMS — alerts are shown on the dashboard and through the API only. No login or user roles yet. No district map (a table and a heatmap, not a map — no district shapes exist). Only 5 states have enough data to forecast honestly (Maharashtra, West Bengal, Tamil Nadu, Karnataka, Kerala — at least 100 raw reports each); other states get "Too little data to forecast".

### 4.1 Our system in pictures (screenshots taken while it was running)

![Our dashboard — overview: KPI cards, trend chart, live backend status](screenshots/10-overview-rich.png)

*Figure 6 — Our dashboard, Overview. Total cases 10,548, 662 weeks, Prophet MAE 14.1, Maharashtra beds 62,289, 44 AES clusters. Every number comes from the backend API.*

![Our dashboard — other states: real dengue totals for every state](screenshots/11-other-states.png)

*Figure 7 — Other states, real data. Dengue totals by state from EpiClim: Delhi 80,452, West Bengal 48,498, Maharashtra 10,548, Tamil Nadu 7,224, Karnataka 5,894, Telangana 2,530. States with too little data say so instead of showing a fake forecast.*

![Our dashboard — district-by-week heatmap and Nipah AES cluster table](screenshots/13-heatmap.png)

*Figure 8 — Heatmap and clusters. Top 10 districts × last 12 weeks; red means more cases that week, grey dots mean no report that week. Below it, the flagged AES clusters (44 across 17 districts).*

![Our dashboard — beds and bed-surge chart](screenshots/15b-bed-surge-chart.png)

*Figure 9 — Bed capacity and surge. Beds needed per forecast week (forecast cases × 10%, labelled as an assumption) against total beds. Maharashtra, January 2022: no surge — 0.0 beds needed, 0.00% of 62,289.*

![Our dashboard — surge alerts, with the reason the alert fired](screenshots/05-alerts.png)

*Figure 10 — Surge alerts. The fired TEST alert (id 1) with its reason: 180 cases against a threshold of 20.0. This screenshot is from the synthetic outbreak test of 24 December 2026 — the alert is real, the cases are TEST data, and the screen says so.*

![Our dashboard — Nipah early warning](screenshots/18-nipah.png)

*Figure 11 — Nipah early warning: 44 clusters, 17 districts, about 69% case fatality in the historical record, and the Telangana December 2026 case (7 cases, 5 deaths) shown as a case study, not a live detection.*

## 5. Comparison — the current systems against ours

Read the table row by row. "Yes" means the system does it today; "No" means it does not; "Partly" means it does it in a limited way.

| What is compared | IDSP (on IHIP) — the national system | NVBDCP (vector-borne only) | ICMR–VRDL / NIV (laboratories) | HMIS (service data) | **Our system (prototype)** |
|---|---|---|---|---|---|
| **Who it covers** | All 36 States/UTs, every district | All states, vector-borne districts | 167 sanctioned labs, 27 States + 5 UTs | ~2.25 lakh facilities | 36 States/UTs in the data file, but only 5 states forecastable |
| **Detection speed** | Near real time on IHIP; weekly compilation at CSU | Real time on IHIP–VBD portal | Days (sample + test time) | Monthly — too slow for outbreaks | Instant on the data it has — but the data ends May 2022 |
| **Forecasting (next week's cases)** | No | No | No | No | **Yes — Prophet + XGBoost, backtested (MAE 14.1, Maharashtra 2021)** |
| **Syndromic / event-based detection** | Yes — S form (symptoms) + media scanning | Partly — sentinel + passive surveillance | No — it confirms, it does not find | No | **Yes — AES cluster rule for Nipah (44 clusters found)** |
| **District-level detail** | Yes — district reporting units | Yes — district officers | Partly — labs are in districts, not everywhere | Yes — facility and district totals | Yes — 791 districts, heatmap by district × week |
| **Bed planning** | No | No | No | No (no bed counts in the file we checked) | **Yes — beds needed vs total beds, estimated (×10%, stated)** |
| **Explains its alerts (why it fired)** | No — a person investigates | No | Not applicable | Not applicable | **Yes — SHAP reasons on every alert** |
| **Alert delivery** | Weekly compilation + RRT sent out + phone 1075 | Through programme reviews and field visits | Through lab reports to IDSP | None | Dashboard + API only; **no SMS yet**; TEST email drafted, not sent |
| **Data recency** | Live — today | Live — today | Live — today | Monthly, months behind | **Ends May 2022 — no live feed** |
| **Laboratory confirmation** | Through L form + VRDL network | Through programme labs | **Yes — this is its whole job** | No | **No — no lab link at all** |
| **Real response on the ground** | **Yes — Rapid Response Teams** | **Yes — field teams, spraying, nets** | Through the teams it supports | No | **No — it only shows the alert** |
| **Cost / scale** | National programme, government-funded | National programme | National network | National programme | One laptop; free and open data |

### What each side does that the other does not

**The national systems do, and ours does not:**

- **Live reporting from every district, today.** IDSP–IHIP, NVBDCP and the VRDL network are running right now. Ours stops in May 2022.
- **Laboratory confirmation.** Only a VRDL or NIV can say "this is Nipah". Ours can only say "this AES cluster looks unusual".
- **People who go to the village.** Rapid Response Teams, district surveillance officers and vector-control teams investigate and act. Ours only shows a screen.
- **Disease control itself.** NVBDCP sprays, distributes nets and treats patients. Ours does none of that.

**Ours does, and the national systems do not (in one place):**

- **Forecasting.** None of the national systems predicts next week's cases. Ours does, with a measured error (Prophet MAE 14.1 cases/week, Maharashtra dengue 2021).
- **Explained alerts.** Ours says *why* an alert fired (SHAP: which factor pushed it). The national systems raise an alert and a person investigates.
- **Bed planning from the forecast.** Ours turns a forecast into "beds needed" against total beds. No national system does this from a forecast.
- **One pipeline for all diseases.** Dengue, malaria, cholera, diarrhoeal disease and chikungunya in one dashboard, plus a separate Nipah event track.
- **A test-data field.** A health officer can feed in a new week's file and see the alert fire, without waiting for a real outbreak.

### Conclusion of the comparison

Our system is a **complement, not a competitor**. IDSP–IHIP is the system that finds real outbreaks today and sends real people to deal with them; our prototype adds forecasting, explained alerts and bed planning on top of the same kind of data. The honest next step is to connect the two: feed IHIP's live weekly reports into our forecast engine, and send our alerts back into IDSP's response chain. Until that connection exists, ours is a demonstration that the forecasting works — not a replacement for the national system.

## 6. Proofs — the files we can show as proof

| # | Proof | File / source | What it proves |
|---|---|---|---|
| 1 | Rajya Sabha Unstarred Q. No. 439, answered 3 February 2026 (Annexure-I) | `proofs/rajya-sabha-q439-nipah.pdf` (also https://sansad.in/getFile/annex/270/AU439_IcKp3o.pdf?source=pqars) | The official Nipah history: 11 outbreaks, 2001–2026, 113 cases, 78 deaths. The source of our Nipah numbers. |
| 2 | WHO Disease Outbreak News 2026-DON634, 19 December 2026 | `proofs/who-don634-telangana-nipah.pdf` (also https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON634) | Nipah is a live threat now: Telangana, 7 cases, 5 deaths, 7–17 December 2026, global risk low. The reason Nipah is our lead example. |
| 3 | EpiClim dataset, Zenodo record 14580510, v1, 31 December 2024 | `data/epiclim_clean.csv` (raw `Final_data.csv`, MD5 a6c961b95a454226e4720ae1745f9f16) | Our training data is real IDSP weekly reports, 2009–2022, 8,984 rows, 796,427 cases — verified by MD5 checksum against Zenodo. |
| 4 | EpiClim paper (Kaur et al.) | *Environmental Research: Health* (IOP, 2026), DOI 10.1088/2752-5309/ae30f6 ; arXiv:2501.18602 | The dataset is peer-reviewed and its method (IDSP reports + climate data) is published. |
| 5 | Dengue cases by year, plotted from our cleaned data | `proofs/dengue-cases-by-year.png` | The data shows a real pattern: the 2015 peak of 105,475 dengue cases (the Delhi outbreak year). |
| 6 | HMIS item-wise file, 2010–11 (16,724 rows) | `proofs/hmis-itemwise-2010-11-november.csv` | Proves a negative we state openly: HMIS has **no bed counts and no districts**, so "beds needed" is estimated, never measured. |
| 7 | Government bed totals | Health Dynamics of India 2022–23 (MoHFW), as on 31 March 2023 — see `docs/BED-SOURCES.md` | Maharashtra 62,289 beds, Telangana 21,612, India 8,18,661. The source of every bed total in our dashboard. |
| 8 | Our backtesting results | `docs/RESULTS.md` and `docs/FINAL-TEST.md` | Prophet 2021 MAE 14.1 / RMSE 20.4; XGBoost 14.6 / 21.4. The forecast error, measured honestly, not claimed. |
| 9 | Our outbreak TEST (24 December 2026) | `docs/OUTBREAK-TEST.md` | The system detects a surge and fires an alert: TEST week, 180 cases vs threshold 20.0, alert id 1. Synthetic data, labelled TEST. |
| 10 | Our dashboard, running | `docs/screenshots/` (01–23, especially 10, 11, 13, 15b, 05, 18) | The system works end to end: data → models → database → backend → dashboard → alert. |

![Dengue cases by year in India, from our cleaned EpiClim data — the 2015 peak (105,475 cases) is the Delhi outbreak year](proofs/dengue-cases-by-year.png)

*Figure 12 — Dengue cases by year, plotted from `epiclim_clean.csv`. 2009: 487; 2012: 31,042; **2015: 105,475**; 2021: 8,841; 2022: 700.*

## 7. Sources

All web sources were checked on **25 December 2026**. Government sources are listed first; independent guides are marked as such.

1. NCDC — IDSP Key Activities & Achievements. https://ncdc.mohfw.gov.in/includes/About/CentresAndDivision/IDSP.php
2. IDSP — About IDSP. https://idsp.mohfw.gov.in/index1.php?lang=1&level=0&linkid=313&lid=1592
3. IDSP — Brief History. https://idsp.mohfw.gov.in/WriteReadData/OldSite/about.html
4. Lok Sabha Unstarred Q. No. 907 (Disease Surveillance Platform), answered 26 July 2024. https://sansad.in/getFile/loksabhaquestions/annex/182/AU907_yZyFEa.pdf?source=pqals
5. Lok Sabha Unstarred Q. No. 437 (IDSP / IHIP), answered 6 February 2024. https://sansad.in/getFile/annex/263/AU437.pdf?source=pqars
6. IHIP vs IDSP — what changed (independent guide). https://ihipportal.com/ihip-vs-old-idsp-portal/
7. IHIP Portal guide (independent guide, reviewed December 2026). https://www.clinemo.com/health-portals/ihip-portal
8. ECDC — Nipah virus disease, India, 2026. https://www.ecdc.europa.eu/en/public-health-events/2026-eip-00042/2026-12-14
9. WHO — Disease Outbreak News 2026-DON634 (Nipah, Telangana). https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON634
10. ICMR. https://www.icmr.gov.in/
11. Press Information Bureau — VRDL network expanded to 163 laboratories, 21 July 2026. https://www.pib.gov.in/PressReleasePage.aspx?PRID=2286953&reg=48&lang=2
12. Department of Health Research — Revised guidelines, VRDL network (amended 9 November 2026). https://www.dhr.gov.in/static/uploads/2026/04/2f53efe306ef9ddeb3592c184e1e167e.pdf
13. Lok Sabha Unstarred Q. No. 293 (Monsoon-related health crises / NVBDCP), answered 22 July 2025. https://sansad.in/getFile/annex/268/AU293_aPVcG0.pdf?source=pqars
14. Dengue surveillance in India — systematic scoping review, *Int. J. Environ. Res. Public Health* 2019. https://pmc.ncbi.nlm.nih.gov/articles/PMC6407027/
15. HMIS guide (independent). https://ihipportal.com/hmis/
16. EpiClim dataset, Zenodo record 14580510. https://zenodo.org/records/14580510
17. EpiClim paper, *Environmental Research: Health* (IOP, 2026). https://iopscience.iop.org/article/10.1088/2752-5309/ae30f6
18. EpiClim preprint, arXiv:2501.18602. https://arxiv.org/html/2501.18602v1
19. Rajya Sabha Unstarred Q. No. 439 (Nipah), answered 3 February 2026. https://sansad.in/getFile/annex/270/AU439_IcKp3o.pdf?source=pqars
20. Goa IDSP media bulletin, 27 June 2023 (image). https://www.goa9media.com/2023/06/27/daily-covid19-bulletin-53/
21. IHIP login page (video still). https://ceoi.sk/detail/ihip-heat-stroke/
22. NCDC–IDSP Central Surveillance Unit photograph (public post). https://pbs.twimg.com/media/G1NYFvQWoAAfNtx.jpg
23. Our project records: `docs/FINAL-TEST.md`, `docs/OUTBREAK-TEST.md`, `docs/HEALTH-AUTHORITY-GUIDE.md`, `docs/BED-SOURCES.md`, `docs/RESULTS.md`, `docs/ARCHITECTURE.md` (in `workspace/iomp-project/docs/`).
24. Lok Sabha Unstarred Q. No. 2269 (Zoonotic Disease), answered 1 August 2025 — 165 VRDLs sanctioned across the country, state/UT-wise list in the annexure. Reply text: https://indica.akshara.ink/sansad/ls_questions_18_en/2025/lsq%3Als18%3As5%3A2025-08-01%3AU%3A2269%3Aen
25. Lok Sabha Unstarred Q. No. 5545, answered 27 March 2026 — 167 VRDLs sanctioned under the same scheme.

## 8. What we could not verify or could not show

- **No screenshot of the IHIP dashboard itself.** IHIP is login-protected; no public screenshot of its live dashboard could be downloaded and verified. The login page (Figure 3) and the IDSP bulletin (Figure 2) are shown instead, and the two flow diagrams are drawn, not screenshots. Nothing in this document pretends to be a screenshot of a government dashboard.
- **Two official images could not be downloaded** (the IDSP website header and an NCDC photograph both refused the download, HTTP 403). They are not in this document.
- **VRDL count differs by date:** 163 in an ICMR snapshot of 23 December 2025 and a July 2026 press release; 165 sanctioned in Lok Sabha Q. No. 2269 (1 August 2025); 167 sanctioned in Lok Sabha Q. No. 5545 (27 March 2026) and in the Department of Health Research guidelines (amended 9 November 2026). The document uses 167, the latest sanctioned count.
- **West Bengal's forecast is very uncertain** (range −512 to +278 cases); the dashboard says so, and no backtest score exists for West Bengal — only Maharashtra dengue was ever backtested.
- **The 2026 outbreak figures in §3.1** (411 outbreaks by week 10 of 2026) are as published on the NCDC page; the page does not give a later 2026 total.
- **Our system's TEST alert email was drafted, not sent** (Gmail was not connected at the time). The document does not claim it was sent.

*— End of document. Prepared 25 December 2026. Our system is a prototype; IDSP–IHIP remains India's national outbreak-detection system.*
