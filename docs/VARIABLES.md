# Variable definitions — EpiClim (checked 25 December 2026)

Source: Zenodo record 14580510
(https://doi.org/10.5281/zenodo.14580510, published 31 Dec 2024, v1)
and Kaur et al., "EpiClim: Weekly District-Wise all-India
multi-epidemics Climate-Health Dataset", arXiv:2501.18602,
published in *Environmental Research: Health* (IOP, 2026),
DOI 10.1088/2752-5309/ae30f6.

| Column | Zenodo says | Paper says | What the loader does |
|---|---|---|---|
| `preci` | "Daily precipitation in mm" | "weekly cumulative precipitation" | Stored as given, in mm. Aggregation **UNCONFIRMED** — Zenodo calls it daily, the paper calls it weekly cumulative. Do not combine with live weather data until the aggregation is confirmed from the source scripts (companion repo Climate_Health_Nexus). |
| `LAI` | "Proxy for vegetation health" / "indicating vegetation density" | Leaf Area Index | Stored as given, unitless. Range in file: 0–62, with 3,995 rows above 7 — inconsistent with the usual 0–7 LAI scale, so its scale is **UNCONFIRMED** too. No flag rule in Phase 1; recorded here as a known gap. |
| `Temp` | "Average temperature in Kelvin" | "weekly mean temperature" | Stored as Kelvin in `temp_k`. Flagged implausible outside 0–45 °C (282 rows in this file; file range −13.5 °C to 54.6 °C). Never dropped. |
| `cases` / `deaths` | Number of reported cases / deaths per district per week | Same | Reported outbreaks only — not a complete case count. A missing week means unknown, never zero. Deaths missing in 71.6% of rows. |
| `Latitude` / `Longitude` | District coordinates | Same | Stored as given; used for the district record, not for matching. |

## Aggregation status: UNCONFIRMED

The two sources disagree on the time aggregation of the climate
columns (daily vs weekly cumulative / weekly mean). The paper's
Table 1 reports mean daily precipitation 0.46 mm and mean
temperature ~304.5 K, which matches the file's preci mean
(0.46 mm) — consistent with Zenodo's "daily" wording, but the
paper's text says weekly. Until the companion GitHub scripts are
checked, treat `preci` and `Temp` as **weekly values of unconfirmed
aggregation** and do not merge them with live daily weather data.
This note must be resolved before Phase 2 uses climate features.
