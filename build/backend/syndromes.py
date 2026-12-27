"""Syndrome groupings for the "Syndromic" word of the title.

The EpiClim file stores *disease labels* (reported diagnoses), not
symptoms. Syndromic surveillance watches *symptom patterns before a
diagnosis* — so this module groups the 10 disease labels into the
syndrome they present as, using only what the label itself says.
Nothing is invented: a label goes in exactly one syndrome, and the
mapping is documented here and in docs/SYNDROMES.md.

Mapping (from the label, not from a symptom questionnaire):

* Diarrhoeal — Acute Diarrhoeal Disease, Acute Gastroenteritis,
  Cholera. Presenting symptom: diarrhoea / vomiting.
* Febrile (vector-borne fever) — Dengue, Chikungunya, Malaria,
  Dengue + Chikungunya, Dengue + Malaria, Fever of unknown origin.
  Presenting symptom: fever. These are fever illnesses spread by
  mosquitoes (or fever with no diagnosis yet); they are grouped
  together because a clinic sees "fever" before it knows which one.
* Neurological (AES / brain fever) — Acute Encephalitis Syndrome.
  Presenting syndrome: acute brain fever. This is the Nipah
  early-warning signal: an AES cluster is flagged "investigate",
  never "confirmed Nipah".

What is NOT here, and why:
* There is NO respiratory syndrome in this data. No disease label
  in EpiClim 2009–2022 is a respiratory illness, and COVID is not
  in the file at all. A respiratory trend line would be invented,
  so there is none — the API and the UI say so plainly.
* A syndrome trend is a trend of *reported* cases grouped by
  syndrome. A missing week means unknown, never zero — the weekly
  series here lists only weeks with a report (unlike the legacy
  zero-filled series in database.py, which is a modelling-time
  transform for the old forecaster only).

Clinic reports are a separate stream (clinic.py): a clinic may
file a syndrome count before any diagnosis — "Fever (syndrome)",
"Diarrhoea (syndrome)", "Brain fever / AES (syndrome)". Those
strings are mapped back to the same three syndromes here, so the
syndromic-trends endpoint can show the clinic stream alongside
the EpiClim stream, labelled by source, never mixed.
"""

from __future__ import annotations

# Disease label -> syndrome. Every one of the 10 EpiClim labels is
# listed; an unlisted label maps to None (unknown syndrome).
SYNDROME_MAP: dict[str, str] = {
    "Acute Diarrhoeal Disease": "Diarrhoeal",
    "Acute Gastroenteritis": "Diarrhoeal",
    "Cholera": "Diarrhoeal",
    "Dengue": "Febrile (vector-borne fever)",
    "Chikungunya": "Febrile (vector-borne fever)",
    "Malaria": "Febrile (vector-borne fever)",
    "Dengue + Chikungunya": "Febrile (vector-borne fever)",
    "Dengue + Malaria": "Febrile (vector-borne fever)",
    "Fever of unknown origin": "Febrile (vector-borne fever)",
    "Acute Encephalitis Syndrome": "Neurological (AES / brain fever)",
}

# Clinic syndrome labels (filed before diagnosis) -> syndrome.
CLINIC_SYNDROME_MAP: dict[str, str] = {
    "Fever (syndrome)": "Febrile (vector-borne fever)",
    "Diarrhoea (syndrome)": "Diarrhoeal",
    "Brain fever / AES (syndrome)": "Neurological (AES / brain fever)",
}

SYNDROMES: list[dict] = [
    {
        "name": "Diarrhoeal",
        "presenting_symptom": "Diarrhoea / vomiting",
        "diseases": ["Acute Diarrhoeal Disease", "Acute Gastroenteritis", "Cholera"],
        "note": "Water- and food-borne illness; a spike can precede a cholera confirmation.",
    },
    {
        "name": "Febrile (vector-borne fever)",
        "presenting_symptom": "Fever",
        "diseases": ["Dengue", "Chikungunya", "Malaria", "Dengue + Chikungunya",
                     "Dengue + Malaria", "Fever of unknown origin"],
        "note": "A clinic sees fever before it knows which mosquito-borne disease it is.",
    },
    {
        "name": "Neurological (AES / brain fever)",
        "presenting_symptom": "Acute brain fever (AES)",
        "diseases": ["Acute Encephalitis Syndrome"],
        "note": "The Nipah early-warning signal. A cluster is flagged 'investigate', never 'confirmed Nipah'.",
    },
]

# The syndrome a respiratory trend would need — absent from the data.
MISSING_SYNDROMES: list[dict] = [
    {
        "name": "Respiratory",
        "presenting_symptom": "Cough / breathlessness",
        "reason": "No respiratory disease label exists in EpiClim 2009–2022, "
                  "and COVID is not in the file. A respiratory trend line "
                  "would be invented, so there is none.",
    },
]


def syndrome_of(disease: str) -> str | None:
    """Syndrome for an EpiClim disease label, or None if unmapped."""
    if not disease:
        return None
    return SYNDROME_MAP.get(disease.strip())


def clinic_syndrome_of(disease: str) -> str | None:
    """Syndrome for a clinic report's disease/syndrome string.

    Accepts a clinic syndrome label ("Fever (syndrome)") or a plain
    disease label ("Dengue"); anything else is None.
    """
    if not disease:
        return None
    key = disease.strip()
    if key in CLINIC_SYNDROME_MAP:
        return CLINIC_SYNDROME_MAP[key]
    return SYNDROME_MAP.get(key)


def trend_label(recent_4w: int, prior_4w: int) -> str:
    """Rising / falling / stable from the last 4 weeks vs the prior 4.

    Thresholds are documented, not measured science: rising needs
    >= 1.5x the prior 4 weeks and >= 10 recent cases; falling needs
    <= 0.5x. Under 10 cases in both windows the label is
    "too little data" — a 2-case jump is not a trend.
    """
    if recent_4w + prior_4w < 10:
        return "too little data"
    if prior_4w == 0:
        return "rising" if recent_4w >= 10 else "too little data"
    ratio = recent_4w / prior_4w
    if ratio >= 1.5:
        return "rising"
    if ratio <= 0.5:
        return "falling"
    return "stable"


def spike_flag(last_week_cases: int, prior_4w_mean: float) -> bool:
    """Unusual spike in the latest week: > 2x the prior 4-week mean
    and at least 10 cases that week. A spike is a signal to
    investigate, not a confirmed outbreak."""
    if last_week_cases < 10:
        return False
    if prior_4w_mean <= 0:
        return last_week_cases >= 10
    return last_week_cases > 2 * prior_4w_mean
