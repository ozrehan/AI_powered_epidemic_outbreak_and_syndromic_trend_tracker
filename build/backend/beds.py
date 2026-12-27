"""District beds — honest apportionment, never measured beds.

We know real bed TOTALS per state (Health Dynamics of India
2022-23, MoHFW, 31.03.2023) but we have NO file that says how many
beds are in any one district. The HMIS 2010-11 file has no bed
counts and no districts at all.

So district beds can only be an ESTIMATE, apportioned from the
state total:

    district beds = state beds x district share of facilities

where "district share of facilities" is the fraction (0-1) of the
state's hospitals/facilities that are in that district. We do NOT
have a district facility-count file, so the caller must supply
the share — and must say where it came from. Without a supplied
share, the API returns the state total only and says plainly that
district beds are not measured.

Never present an apportioned number as measured. Every response
that carries one says so: "estimate, apportioned from state
total, not measured".
"""


def apportion_district_beds(state_total_beds, district_facility_share):
    """Estimate district beds from the state total.

    Plain words: if a district has 12% of the state's hospitals,
    we guess it has about 12% of the state's beds.

    Formula: district beds = state beds x district share.

    Args:
        state_total_beds: real state bed total (int), e.g. 62289
            for Maharashtra (Health Dynamics 2022-23).
        district_facility_share: fraction 0-1 of the state's
            facilities in this district, e.g. 0.12. The caller
            must supply this and say where it came from — we
            have no district facility-count file.

    Returns:
        Estimated district beds, rounded to a whole bed (int).

    Raises:
        ValueError: if the share is missing, not a number, or
            outside 0-1; or if the state total is not positive.
    """
    if district_facility_share is None:
        raise ValueError(
            "No district facility share was supplied, so district "
            "beds cannot be estimated. District beds are not "
            "measured anywhere we have — only the state total is real."
        )
    try:
        share = float(district_facility_share)
    except (TypeError, ValueError):
        raise ValueError(
            "district_facility_share must be a number between 0 and 1, "
            f"got {district_facility_share!r}."
        )
    if not 0 < share <= 1:
        raise ValueError(
            "district_facility_share must be between 0 (exclusive) "
            f"and 1, got {share}."
        )
    if state_total_beds is None or int(state_total_beds) <= 0:
        raise ValueError("State bed total must be a positive number.")
    return int(round(int(state_total_beds) * share))
