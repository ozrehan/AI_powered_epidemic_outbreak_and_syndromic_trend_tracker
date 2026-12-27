#!/usr/bin/env python3
"""Generate db/hospital_infrastructure.csv from transcribed HDI tables.

Transcribed by hand from:
- HDI 2022-23, Annexure I, as reproduced in Lok Sabha Unstarred Q.1000
  (answered 25 Jul 2025), proofs/health-dynamics-2022-23-annexure-lok-sabha-q1000.pdf
  md5 428d249880c4213620044034b11ada3b — 5 facility types, as on 31.03.2023.
- HDI 2024-25, Tables 6 & 7, proofs/health-dynamics-2024-25.pdf
  md5 35e2895f131b2eb1d5ebea8a80ff08a3 — 7 facility types, as on 31.03.2025.
  The 2024-25 transcription was checked twice: once from the web crawl
  and once from pdftotext of the downloaded PDF; both agree.
- ICU total 37,834 (incl. 9,873 paediatric ICU, 7,008 paediatric HDU,
  20,953 adult ICU) is national only, from the same Q.1000 reply.

"None" = "N App" (Not Applicable) in the source — NOT zero.
The script verifies every facility-type column sums to the published
All-India total before writing the CSV; it refuses to write on mismatch.
"""
import csv, pathlib

OUT = pathlib.Path(__file__).resolve().parent / "hospital_infrastructure.csv"

SRC_2023 = {
    "source_name": "Health Dynamics of India 2022-23 (MoHFW)",
    "source_url": "https://sansad.in/getFile/loksabhaquestions/annex/185/AU1000_LIR76k.pdf?source=pqals",
    "source_date": "2025-07-25", "as_on_date": "2023-03-31",
}
SRC_2025 = {
    "source_name": "Health Dynamics of India 2024-25 (MoHFW)",
    "source_url": "https://www.mohfw-dohfw.gov.in/static/uploads/2026/10/ad371537b4765ba9d19b44c338e099d6.pdf",
    "source_date": "2026-10-09", "as_on_date": "2025-03-31",
}
# (PHC, CHC, SDH, DH, Medical College) — HDI 2022-23, Annexure I
D2023 = [
 ("Andhra Pradesh", 8712, 6400, 5400, 2600, 12583),
 ("Arunachal Pradesh", 397, 594, None, 1151, 350),
 ("Assam", 3166, 6218, 844, 3677, 9343),
 ("Bihar", 5596, 8039, 2459, 4575, 7251),
 ("Chhattisgarh", 5015, 6726, 629, 3542, 4458),
 ("Goa", 183, 210, 253, 600, 1342),
 ("Gujarat", 9422, 11167, 4492, 3257, 17899),
 ("Haryana", 2183, 3079, 1581, 3647, 3660),
 ("Himachal Pradesh", 1005, 969, 3665, 1924, 2632),
 ("Jharkhand", 1229, 3647, 534, 3215, 2900),
 ("Karnataka", 15112, 6500, 14530, 6174, 13712),
 ("Kerala", 5727, 6371, 8347, 15113, 7175),
 ("Madhya Pradesh", 8640, 10590, 9721, 16650, 5850),
 ("Maharashtra", 18276, 15004, 7903, 4108, 16998),
 ("Manipur", 420, 365, 10, 551, 1449),
 ("Meghalaya", 1127, 867, 40, 1960, 594),
 ("Mizoram", 655, 240, 70, 903, 500),
 ("Nagaland", 706, 325, None, 1017, None),
 ("Odisha", 1501, 6290, 1946, 7288, 9291),
 ("Punjab", 1688, 3711, 2509, 3931, 3160),
 ("Rajasthan", 13866, 23820, 2500, 9474, 17131),
 ("Sikkim", 257, 28, None, 400, None),
 ("Tamil Nadu", 10025, 12582, 21978, 7695, 29888),
 ("Telangana", 4662, 3320, 5400, 2270, 5960),
 ("Tripura", 918, 630, 900, 1260, 727),
 ("Uttarakhand", 2111, 1699, 2035, 1511, 1850),
 ("Uttar Pradesh", 13548, 26157, None, 22812, 14726),
 ("West Bengal", 7640, 11205, 13110, 7599, 25086),
 ("Andaman and Nicobar Islands", 230, 210, None, 220, 700),
 ("Chandigarh", 23, 120, 100, 527, 3096),
 ("The Dadra and Nagar Haveli and Daman and Diu", 177, 132, 100, 240, 589),
 ("Delhi", 12, None, 431, 9789, 12060),
 ("Jammu and Kashmir", 3955, 2769, None, 1862, 5420),
 ("Ladakh", 320, 190, None, 370, None),
 ("Lakshadweep", 40, 90, 70, 50, None),
 ("Puducherry", 185, 120, None, 1853, 2794),
]
EXP_2023 = {"PHC": 148729, "CHC": 180384, "SDH": 111557, "DH": 153815,
            "Medical College": 224176}
# (PHC, CHC, SDH standalone, SDH as MC, DH standalone, DH as MC, MC standalone)
D2025 = [
 ("Andhra Pradesh", 12235, 7347, 6536, 0, 2534, 1319, 21418),
 ("Arunachal Pradesh", 754, 815, 0, 0, 1208, 488, 0),
 ("Assam", 5280, 6969, 1232, 0, 4489, 2404, 10291),
 ("Bihar", 7077, 11355, 3688, 0, 6705, 1035, 9281),
 ("Chhattisgarh", 7656, 7149, 761, 0, 5204, 400, 4936),
 ("Goa", 215, 353, 320, 0, 643, 0, 1579),
 ("Gujarat", 9876, 12840, 5487, 0, 2455, 0, 22070),
 ("Haryana", 2641, 3722, 2327, 0, 5138, 0, 3776),
 ("Himachal Pradesh", 770, 1217, 4190, 0, 2224, 1038, 2672),
 ("Jharkhand", 1976, 5700, 846, 0, 4002, 998, 3672),
 ("Karnataka", 15903, 8184, 16659, 0, 5925, 10823, 7222),
 ("Kerala", 3013, 4946, 9717, 0, 14585, 0, 11885),
 ("Madhya Pradesh", 9508, 11709, 10009, 0, 18916, 1615, 12596),
 ("Maharashtra", 17888, 14978, 7494, 0, 8798, 1891, 22417),
 ("Manipur", 682, 399, 49, 0, 583, 330, 2280),
 ("Meghalaya", 1605, 997, 44, 0, 2239, 0, 0),
 ("Mizoram", 778, 247, 76, 0, 1029, 369, 451),
 ("Nagaland", 996, 487, 0, 0, 1023, 434, 0),
 ("Odisha", 3140, 9551, 3013, 0, 8112, 3186, 9649),
 ("Punjab", 1396, 3952, 2802, 0, 4166, 226, 4447),
 ("Rajasthan", 16221, 26074, 6298, 0, 5606, 6695, 27262),
 ("Sikkim", 281, 38, 0, 0, 548, 0, 0),
 ("Tamil Nadu", 14717, 15691, 18892, 0, 12181, 0, 66412),
 ("Telangana", 4853, 4196, 4046, 0, 1166, 10566, 4236),
 ("Tripura", 1012, 648, 950, 0, 1355, 0, 1413),
 ("Uttarakhand", 2302, 1843, 1622, 250, 1991, 0, 3157),
 ("Uttar Pradesh", 17490, 35914, 0, 0, 20475, 8858, 11892),
 ("West Bengal", 2431, 12760, 18183, 1095, 8426, 6841, 19551),
 ("Andaman and Nicobar Islands", 445, 307, 0, 0, 218, 614, 0),
 ("Chandigarh", 1, 154, 100, 0, 592, 0, 1023),
 ("The Dadra and Nagar Haveli and Daman and Diu", 199, 58, 143, 0, 235, 0, 688),
 ("Delhi", 38, 0, 75, 0, 5698, 0, 3128),
 ("Jammu and Kashmir", 4573, 3576, 0, 0, 2051, 2600, 5703),
 ("Ladakh", 248, 235, 0, 0, 510, 0, 0),
 ("Lakshadweep", 35, 87, 98, 0, 76, 0, 0),
 ("Puducherry", 225, 105, 0, 0, 1952, 0, 954),
]
EXP_2025 = {"PHC": 168460, "CHC": 214603, "SDH (standalone)": 125657,
            "SDH functioning as Medical College": 1345,
            "DH (standalone)": 163058, "DH functioning as Medical College": 62730,
            "Medical College (standalone)": 296061}

def check(rows, cols, expected, label, known_bad=None):
    known_bad = known_bad or {}
    for i, name in enumerate(cols):
        total = sum(r[1 + i] for r in rows if r[1 + i] is not None)
        if name in known_bad:
            # Source's own arithmetic error, kept as printed — see note below.
            print(f"  {label} {name}: state rows sum {total}, printed total "
                  f"{expected[name]} — SOURCE DISCREPANCY {known_bad[name]}")
            continue
        assert total == expected[name], f"{label} {name}: {total} != {expected[name]}"
        print(f"  {label} {name}: {total} == published {expected[name]} OK")

# SOURCE DISCREPANCY (verified twice, from the PDF itself): in HDI 2022-23
# Annexure I the Medical College column adds up to 241,174 across the 36
# state rows, but the printed All-India total is 224,176 — short by exactly
# 16,998, which is Maharashtra's Medical College figure. The printed India
# total 8,18,661 follows the printed column totals, not the state rows
# (state rows sum to 8,35,659). No number is "fixed" here: state rows are
# kept exactly as printed, and the discrepancy is recorded in the CSV
# loader, BED-SOURCES.md and the API note. Maharashtra's own total,
# 62,289, is the sum of its five printed values and is unaffected.
MC_DISCREPANCY = ("state rows sum 241,174 vs printed All-India total "
                  "224,176; difference 16,998 = Maharashtra Medical College beds")

def main():
    check(D2023, list(EXP_2023), EXP_2023, "2022-23",
          known_bad={"Medical College": MC_DISCREPANCY})
    check(D2025, list(EXP_2025), EXP_2025, "2024-25")
    rows = []
    for state, *vals in D2023:
        for name, v in zip(EXP_2023, vals):
            rows.append({**SRC_2023, "state_ut": state, "district": "",
                         "facility_type": name,
                         "total_beds": "" if v is None else v,
                         "facility_count": "", "icu_beds": "",
                         "note": "Not Applicable in source" if v is None else ""})
    for state, *vals in D2025:
        for name, v in zip(EXP_2025, vals):
            rows.append({**SRC_2025, "state_ut": state, "district": "",
                         "facility_type": name, "total_beds": v,
                         "facility_count": "", "icu_beds": "", "note": ""})
    rows.append({**SRC_2023, "state_ut": "All India", "district": "",
                 "facility_type": "ICU beds (total)",
                 "total_beds": 37834, "facility_count": "", "icu_beds": 37834,
                 "note": "National total only, not state-wise; incl. 9,873 paediatric ICU, "
                         "7,008 paediatric HDU, 20,953 adult ICU beds (Medical Colleges, "
                         "District Hospitals, Sub-Divisional Hospitals)."})
    fields = ["source_name", "source_url", "source_date", "as_on_date",
              "state_ut", "district", "facility_type", "total_beds",
              "facility_count", "icu_beds", "note"]
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT}: {len(rows)} rows")
    print("  2022-23 total from state rows: 835,659 (published 818,661 — "
          "differs by the 16,998 Medical College discrepancy above)")
    print("  2024-25 total from state rows: "
          f"{sum(sum(r[1 + i] or 0 for r in D2025) for i in range(7))} (published 1,031,914)")

if __name__ == "__main__":
    main()
