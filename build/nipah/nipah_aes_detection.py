"""
Nipah AES early-warning track — Day 6 of the project
=========================================================

WHAT THIS IS
------------
An EVENT-BASED early-warning check. Nipah virus often shows up first as
Acute Encephalitis Syndrome (AES, "brain fever") — a sudden cluster of AES
cases in one district is the smoke that says "go and look". This script
scans the weekly AES reports in our dataset and flags district-weeks where
AES cases suddenly jump above the recent level for that district.

WHAT THIS IS NOT
----------------
This is NOT a Nipah forecast. You cannot train a forecaster on Nipah:
only 113 Nipah cases were reported in India in 25 years (11 outbreaks,
2001-2026). A forecasting model needs hundreds of regular data points;
Nipah is rare, sudden, and event-based, so we watch for clusters instead.
A flagged week does NOT mean "Nipah confirmed" — most AES is caused by
other viruses (Japanese encephalitis is the commonest). A flag means
"investigate this district now": check IDSP reports and send samples
for lab testing.

THE CLUSTER RULE (stated openly — nothing hidden)
-------------------------------------------------
For each district we build a full weekly series. A week with no AES row
in the file is treated as 0 cases that week (the file only lists weeks
where cases were reported).

  baseline = mean AES cases in the previous 8 weeks of that district
  FLAG if:  cases this week  >  baseline + 2
       OR:  baseline is near zero (< 1)  AND  cases this week >= 3

Why the second part? When a district has had almost no AES for two
months, even 3 cases in one week is unusual and worth a look — the
"baseline + 2" rule alone would also catch it (3 > 0 + 2), but we state
the floor separately so it is clear that small numbers in a quiet
district still matter. 1 or 2 cases never flag on their own: a single
case can be a reporting blip, not a cluster.

One honesty rule: a district's FIRST week of AES in the file has no
baseline (no history to compare against), so it is never flagged. We
cannot call something a spike without knowing what "normal" looks like
there. Also, during one big seasonal outbreak several weeks in a row
can flag — that is one ongoing outbreak, not several new ones.

DATA
----
- data/epiclim_clean.csv  — weekly district-wise cases (IDSP, 2009-2022)
- data/nipah_outbreaks_india.csv — 11 Nipah outbreaks, from Rajya Sabha
  Unstarred Q.439 (answered 3 Feb 2026), Annexure-I, plus the WHO report
  for the Telangana 2026 outbreak.

RUN:  python nipah_aes_detection.py
Needs only pandas. No internet, no model, no database.
"""

import pandas as pd
from pathlib import Path

# --- Paths: the script finds the project folder from its own location,
# --- so it works no matter which folder you run it from. -----------------
PROJECT_DIR = Path(__file__).resolve().parents[2]   # .../iomp-project
DATA_DIR = PROJECT_DIR / "data"

# --- Bed totals (hard-coded facts, with their source) --------------------
# Health Dynamics of India 2022-23, MoHFW, total beds as on 31.03.2023.
# There is NO live "beds free right now" source and NO district-level
# bed data, so these state totals are all we can state as fact.
BEDS_TOTAL = {
    "India": 818661,
    "Maharashtra": 62289,
    "Telangana": 21612,
}

print("=" * 70)
print("NIPAH AES EARLY-WARNING CHECK  (Day 6 — event-based, not forecasting)")
print("=" * 70)

# =====================================================================
# PART 1 — AES CLUSTERS IN THE EPICLIM DATA
# =====================================================================
print("\n--- PART 1: AES clusters in epiclim_clean.csv ---\n")

df = pd.read_csv(DATA_DIR / "epiclim_clean.csv", parse_dates=["date"])

# Keep only Acute Encephalitis Syndrome rows.
aes = df[df["disease"] == "Acute Encephalitis Syndrome"].copy()
print(f"AES rows in the file: {len(aes)}")
print(f"AES date range: {aes['date'].min().date()} to {aes['date'].max().date()}")
print(f"AES districts: {aes['district'].nunique()}  |  AES states: {aes['state_ut'].nunique()}")
print(f"AES cases in total: {int(aes['cases'].sum())}  |  AES deaths in total: {int(aes['deaths'].sum())}")

# --- Build a full district-week series -----------------------------------
# Group by district, add up cases per week (this also merges the one
# district-week that has two rows in the file), then fill every missing
# week between a district's first and last AES week with 0 cases.
flagged = []          # one row per flagged district-week
total_district_weeks = 0
weeks_with_cases = 0

for (state, district), group in aes.groupby(["state_ut", "district"]):
    # Weekly totals for this district (weeks are Mondays in this file).
    weekly = group.set_index("date").resample("W-MON")["cases"].sum()
    # Fill the gaps: weeks with no row = 0 cases reported that week.
    full_weeks = pd.date_range(weekly.index.min(), weekly.index.max(), freq="W-MON")
    weekly = weekly.reindex(full_weeks, fill_value=0)

    total_district_weeks += len(weekly)
    weeks_with_cases += int((weekly > 0).sum())

    # Baseline = mean cases in the PREVIOUS 8 weeks (not including this week).
    baseline = weekly.shift(1).rolling(window=8, min_periods=1).mean()

    for week, cases, base in zip(weekly.index, weekly.values, baseline.values):
        if pd.isna(base):
            # First AES week for this district: no history, so no flag.
            continue
        cases = int(cases)
        if cases > base + 2 or (base < 1 and cases >= 3):
            if base < 1:
                reason = "New appearance — almost no AES in the last 8 weeks"
            else:
                reason = "Spike above recent average"
            flagged.append(
                {
                    "district": district,
                    "state": state,
                    "week": week.date(),
                    "cases": cases,
                    "baseline_8w": round(float(base), 1),
                    "reason": reason,
                }
            )

print(f"District-weeks checked: {total_district_weeks}")
print(f"Weeks with AES cases reported: {weeks_with_cases}")
print(f"Cluster rule: flag if cases > baseline (previous 8 weeks) + 2,")
print(f"              or if baseline < 1 and cases >= 3 in one week.")
print(f"\nFlagged clusters: {len(flagged)}")

if flagged:
    table = pd.DataFrame(flagged).sort_values(["week", "state", "district"])
    print("\nFlagged AES clusters (a flag means INVESTIGATE, not Nipah confirmed):\n")
    print(table.to_string(index=False))
    print(f"\nDistricts with at least one flagged week: {table['district'].nunique()}")
    print("Note: consecutive flagged weeks in one district are usually ONE")
    print("ongoing seasonal outbreak, not several new ones. Most flags fall")
    print("in June-July, the known AES season in Bihar and Assam.")
else:
    print("\nNo AES cluster found in this data.")
    print("That is a normal result — most weeks have no cluster, and a")
    print("quiet result is honest, not a failure of the script.")

# =====================================================================
# PART 2 — KNOWN NIPAH OUTBREAKS (history, NOT detections)
# =====================================================================
# Everything below comes from the outbreak history file. These are
# confirmed past events, NOT clusters this script detected.
print("\n--- PART 2: Known Nipah outbreaks in India (history, not detections) ---\n")

nipah = pd.read_csv(DATA_DIR / "nipah_outbreaks_india.csv")
total_cases = int(nipah["cases"].sum())
total_deaths = int(nipah["deaths"].sum())
cfr = total_deaths / total_cases * 100

print(f"Outbreaks recorded: {len(nipah)}  (2001-2026)")
print(f"Total Nipah cases: {total_cases}  |  Total deaths: {total_deaths}")
print(f"Case fatality rate (CFR): {cfr:.1f}%  ({total_deaths}/{total_cases})")
print("\nOutbreak history:")
print(nipah[["year", "state", "districts", "cases", "deaths"]].to_string(index=False))

latest = nipah[nipah["state"] == "Telangana"].iloc[0]
print("\nLatest outbreak — Telangana 2026:")
print(f"  Districts: {latest['districts']}, {latest['state']}")
print(f"  Cases: {int(latest['cases'])}, deaths: {int(latest['deaths'])} "
      f"(7-17 Dec 2026; last case 12 Dec 2026)")
print("  Source: WHO Disease Outbreak News 2026-DON634, published 19 Dec 2026.")
print("  WHO global risk: low. Suspected exposure: palm wine / toddy.")
print("  No new case since 12 Dec 2026 (as of 24 Dec 2026).")
print("\nFor comparison — Kozhikode, Kerala, June 2026:")
print("  1 case, 104 contacts monitored for 21 days, no secondary cases.")
print("  That is what good contact monitoring looks like.")

# =====================================================================
# PART 3 — WHAT HAPPENS WHEN A CLUSTER IS FLAGGED
# =====================================================================
print("\n--- PART 3: If a cluster is flagged, what happens next ---\n")
print("1. INVESTIGATE the district: check IDSP reports, send AES samples")
print("   for lab testing (Nipah is confirmed only by lab test, never by")
print("   case counts alone).")
print("2. RISK MAP: plot the flagged district using its latitude/longitude")
print("   from epiclim_clean.csv — e.g. Muzaffarpur, Bihar is at")
print("   26.15 N, 85.34 E. No new data needed; the coordinates are")
print("   already in the file.")
print("3. CONTACT MONITORING: list every close contact of each AES case")
print("   and follow them for 21 days (Nipah incubation is up to 21 days).")
print("   Template: build/nipah/contact_monitoring_template.csv")
print("   Columns: contact_id, district, state, exposure_date,")
print("   monitoring_until (= exposure_date + 21 days), status.")
print("   It holds EXAMPLE rows only — never real people's names.")
print("4. ISOLATION-BED READINESS (state totals, as on 31.03.2023):")
for state_name, beds in BEDS_TOTAL.items():
    print(f"   {state_name}: {beds:,} total beds")
print("   Isolation beds are a SHARE of that total — an assumption,")
print("   labelled as one. There is no live 'beds free now' source and")
print("   no district-level bed data, so this is readiness planning,")
print("   not a live bed count. The HMIS 2010-11 file has NO bed counts.")
print("\nDone.")
