"""Title-fulfilment tests (26 Dec 2026): syndrome mapping, trend
labels, spike flags, forecast reasons. Pure functions only — no
Postgres needed. Live endpoints are checked by the e2e run and by
curl against the running backend (see docs/TITLE-CHECK.md).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from syndromes import (  # noqa: E402
    CLINIC_SYNDROME_MAP,
    SYNDROME_MAP,
    clinic_syndrome_of,
    spike_flag,
    syndrome_of,
    trend_label,
)


def test_all_ten_epiclim_labels_mapped():
    assert len(SYNDROME_MAP) == 10
    for disease in [
        "Acute Diarrhoeal Disease", "Dengue", "Chikungunya", "Cholera",
        "Malaria", "Acute Encephalitis Syndrome", "Acute Gastroenteritis",
        "Dengue + Chikungunya", "Dengue + Malaria", "Fever of unknown origin",
    ]:
        assert syndrome_of(disease) is not None, disease


def test_mapping_groups():
    assert syndrome_of("Dengue") == "Febrile (vector-borne fever)"
    assert syndrome_of("Cholera") == "Diarrhoeal"
    assert syndrome_of("Acute Encephalitis Syndrome") == (
        "Neurological (AES / brain fever)")
    assert syndrome_of("COVID-19") is None  # not in the data; never invented
    assert syndrome_of("") is None


def test_clinic_syndrome_labels():
    assert len(CLINIC_SYNDROME_MAP) == 3
    assert clinic_syndrome_of("Fever (syndrome)") == (
        "Febrile (vector-borne fever)")
    assert clinic_syndrome_of("Diarrhoea (syndrome)") == "Diarrhoeal"
    assert clinic_syndrome_of("Brain fever / AES (syndrome)") == (
        "Neurological (AES / brain fever)")
    # A plain disease label still maps, so old clinic rows work.
    assert clinic_syndrome_of("Dengue") == "Febrile (vector-borne fever)"
    assert clinic_syndrome_of("Unknown thing") is None


def test_trend_label():
    assert trend_label(20, 10) == "rising"      # 2x
    assert trend_label(4, 10) == "falling"      # 0.4x
    assert trend_label(11, 10) == "stable"
    assert trend_label(2, 1) == "too little data"   # under 10 total
    assert trend_label(12, 0) == "rising"       # nothing before, cases now
    assert trend_label(0, 0) == "too little data"


def test_spike_flag():
    assert spike_flag(25, 10.0) is True    # 2.5x mean, >= 10 cases
    assert spike_flag(15, 10.0) is False   # 1.5x — not a spike
    assert spike_flag(9, 1.0) is False     # under 10 cases — never a spike
    assert spike_flag(10, 0.0) is True     # no prior mean, 10 cases now
