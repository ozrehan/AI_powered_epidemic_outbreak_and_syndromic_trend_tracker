# Dataset — EpiClim (cleaned) for the Epidemic Outbreak & Syndromic Trend Tracker

## Source (primary dataset, fixed)
- **EpiClim: Weekly District-Wise all-India multi-epidemics Climate-Health Dataset**
- Kaur et al., arXiv:2501.18602 (also published in Environmental Research: Health, 2026)
- Downloaded from Zenodo record 14580510 (open access, v1, published 31 Dec 2024)
- Original data: Integrated Disease Surveillance Programme (IDSP), Government of India
  weekly outbreak reports, plus climate variables (precipitation, temperature, LAI)
- Licence: open (Zenodo record); cite the paper and the IDSP source in the PPT references

## Nipah track (PRIMARY focus — guide's direction, 2026-12-20)
- `nipah_outbreaks_india.csv` — every Nipah outbreak in India, event-level
- 11 outbreaks, 2001–2026, 113 cases, 78 deaths, overall CFR 69.0%
- Main source: Govt. of India, Rajya Sabha Unstarred Q. No. 439 (answered 03 Feb 2026),
  Annexure-I, figures as per the IDSP portal; plus WHO Disease Outbreak News
  (19 Dec 2026) for the Telangana outbreak and the June 2026 Kozhikode case
- KEY HONEST LIMIT: Nipah has only ~113 cases in 25 years, so there is NO weekly
  time series to forecast with Prophet/XGBoost. The Nipah track is therefore
  event-based early warning, not forecasting:
  (a) watch Acute Encephalitis Syndrome (AES) clusters in EpiClim — Nipah first
      appears as unexplained encephalitis, and EpiClim has 111 AES rows;
  (b) risk map of past outbreak districts (Kozhikode, Malappuram, Palakkad,
      Ernakulam; Siliguri, Nadia, North 24 Parganas; Jagtial, Karimnagar);
  (c) contact-tracing + isolation-bed readiness workflow on alert
- The Prophet/XGBoost forecasting engine runs on the high-frequency diseases
  (dengue, ADD, cholera, malaria, chikungunya) in epiclim_clean.csv — that is
  the secondary track. Say this two-track design plainly in the PPT; it is
  stronger and more honest than pretending Nipah can be forecast

## Files in this folder
- `epiclim_final_data.csv` — the original file exactly as downloaded (8,985 rows)
- `epiclim_clean.csv` — cleaned, modelling-ready file (8,984 rows). USE THIS ONE.
- `nipah_outbreaks_india.csv` — Nipah outbreak history (11 rows). USE FOR THE NIPAH PANEL.

## What is in epiclim_clean.csv
- 8,984 rows, 2009–2022, weekly, 791 districts, 36 states/UTs
- Columns: date (Monday of the outbreak week), year, week, state_ut, district,
  Latitude, Longitude, disease, cases, deaths, preci, LAI, Temp
- Diseases (10 clean labels): Acute Diarrhoeal Disease (5,127), Dengue (1,634),
  Chikungunya (734), Cholera (668), Malaria (545), Acute Encephalitis Syndrome (111),
  Acute Gastroenteritis (101), Dengue + Chikungunya (60), Dengue + Malaria (3),
  Fever of unknown origin (1)
- Total cases: 796,427. Largest single outbreak: 51,225 cases

## Cleaning done
1. Dropped the stray index column
2. Turned "1st week" … "53rd week" into a week number and a real date
3. Merged duplicate disease spellings (e.g. "Dengue Fever", "Suspected Dengue",
   "Dengue/Chikungunya", "Chikungunya/ Dengue") into 10 canonical labels
4. Converted Cases to numbers; dropped 1 row whose case count was not a number
5. Sorted by date, state, district, disease

## Known gaps — say these honestly in the PPT
- 2020 has only 151 rows (COVID disrupted routine outbreak reporting) — expect a
  visible dip; do not hide it
- Deaths are missing in 71.6% of rows — model cases, not deaths
- This is weekly *outbreak-report* data, not daily hospital admission logs:
  there is no OPD/IPD series and no bed-occupancy series in it
- Bed capacity: use HMIS infrastructure tables (AIKosh) for bed counts and model
  "beds needed" from forecast cases, instead of pretending a bed time-series exists
- Climate columns have some missing values (LAI ~24%, Temp ~10%, precipitation ~1.5%)

## Suggested modelling start
- Pick one disease and one state first — e.g. Dengue in Maharashtra — aggregate to
  a weekly series, then fit Prophet (trend + yearly seasonality), then add
  temperature/precipitation as XGBoost features
- Next step after this file: cleaning is done; the next step is the baseline
  Prophet forecast notebook
