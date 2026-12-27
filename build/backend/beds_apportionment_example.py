"""District beds — worked example (EXAMPLE shares, not real).

Run:  python beds_apportionment_example.py

Maharashtra has 62,289 beds in total (Health Dynamics of India
2022-23, MoHFW, 31.03.2023). There is no district facility-count
file, so the shares below are EXAMPLES only — made up to show the
formula, not real shares for Pune, Nagpur or Thane. Do not quote
any number printed here as a real district bed count.
"""

from beds import apportion_district_beds

MAHARASHTRA_BEDS = 62289  # Health Dynamics of India 2022-23, 31.03.2023

EXAMPLE_SHARES = {
    # district: EXAMPLE share of the state's facilities (made up)
    "Pune": 0.12,
    "Nagpur": 0.08,
    "Thane": 0.10,
}


def main():
    print("Maharashtra total beds (real):", MAHARASHTRA_BEDS)
    print("Source: Health Dynamics of India 2022-23 (MoHFW), 31.03.2023")
    print("Shares below are EXAMPLES only — not real facility shares.")
    print()
    for district, share in EXAMPLE_SHARES.items():
        beds = apportion_district_beds(MAHARASHTRA_BEDS, share)
        print(f"  {district}: share {share:.2f} -> "
              f"{MAHARASHTRA_BEDS} x {share} = {beds:,} beds (ESTIMATE)")
    print()
    print("Formula: district beds = state beds x district share of "
          "facilities.")
    print("These are estimates apportioned from the state total, "
          "NOT measured district bed counts.")


if __name__ == "__main__":
    main()
