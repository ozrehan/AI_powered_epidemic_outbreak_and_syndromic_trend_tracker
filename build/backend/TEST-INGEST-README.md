# TEST file — SYNTHETIC, NOT REAL CASES

`test_ingest_high_week.csv` is a **TEST / synthetic** input file. It
was made up for one purpose only: to test the `POST /ingest`
endpoint and the alert check with a high week.

- **It is NOT real data.** No 120 dengue cases were reported in
  Maharashtra in the week of 2022-05-23. The real file
  (`data/epiclim_clean.csv`) has **no Maharashtra dengue rows at
  all** for that week — the real data ends 2022-05-16 with 33 cases.
- The 8 rows (Pune 28, Nagpur 22, Thane 18, Nashik 15, Aurangabad
  12, Kolhapur 10, Satara 8, Ahmednagar 7 = **120 cases**) use real
  district names and real district coordinates taken from
  `epiclim_clean.csv`, so the *format* is realistic. The case
  counts, rain and temperature values are invented.
- One week only: Monday **2022-05-23**, Maharashtra, Dengue.
- After `POST /ingest` with this file, the rows live in
  `data/epiclim_ingested.csv` (never in `epiclim_clean.csv`) and
  the weekly series gains a 120-case week. The observed-surge
  check then fires: 120 cases vs a threshold of 21.0 (2x the
  prior-4-week average of 10.5). See `SHAP-NOTES.md` for the exact
  numbers.
- **To reset the data to real only:** stop the server and delete
  `data/epiclim_ingested.csv` (and `alerts.json` if a test alert
  was saved), then restart. The real file is never touched by
  ingest, so nothing else needs undoing.
- Never cite the 120 cases, or anything derived from this file,
  as a real figure — not in any
  report. It is a test input and nothing else.
