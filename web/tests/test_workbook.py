"""The Excel workbook (data/nyc_energy_baselines.xlsx) and the database hold the same model.

The workbook keeps full precision; the database build rounds a few inputs (floor area to whole
square feet, household size and fixed charges to cents, prices to four places). Skipped when
openpyxl is not installed.
"""
import sqlite3
from pathlib import Path

import pytest

from nyc_bill_check.engine import DEFAULT_DB, Baselines

openpyxl = pytest.importorskip("openpyxl")
WORKBOOK = Path(__file__).resolve().parents[1] / "data" / "nyc_energy_baselines.xlsx"


@pytest.fixture(scope="module")
def book():
    return openpyxl.load_workbook(WORKBOOK, data_only=True, read_only=True)


def rows(sheet):
    return [[c for c in row] for row in sheet.iter_rows(values_only=True)]


def test_model_inputs_match(book):
    data = Baselines.load()
    table = rows(book["Model_Inputs"])
    by_label = {r[0]: r for r in table if r and r[0]}

    constants = {"Main electric heat factor": "main_electric_heat_factor",
                 "NYC heating climate factor": "nyc_heating_climate_factor",
                 "NYC cooling climate factor": "nyc_cooling_climate_factor",
                 "Therms per ccf of gas": "therms_per_ccf",
                 "Floor-area elasticity: heating": "elasticity_sqft_heat",
                 "Floor-area elasticity: cooling": "elasticity_sqft_cool",
                 "Floor-area elasticity: other uses": "elasticity_sqft_other",
                 "Household-size elasticity: water heating": "elasticity_members_water",
                 "Household-size elasticity: other uses": "elasticity_members_other"}
    for label, name in constants.items():
        assert by_label[label][1] == pytest.approx(data.constants[name], rel=1e-12), label

    for key, t in data.types.items():
        r = by_label[key]
        assert r[3] == pytest.approx(t.avg_sqft, abs=0.5)            # rounded to whole sq ft in the database
        assert r[4] == pytest.approx(t.avg_people, abs=0.005)        # rounded to two places
        assert list(r[5:10]) == pytest.approx([t.electric[k] for k in ("heat", "water", "cool", "fridge", "other")])
        assert list(r[10:13]) == pytest.approx([t.gas[k] for k in ("heat", "water", "other")], rel=1e-9)

    for key, u in data.utilities.items():
        r = by_label[key]
        assert r[1] == u.name
        assert r[3] == pytest.approx(u.fixed_charge, abs=0.005)
        assert r[4] == pytest.approx(u.price_per_unit, abs=0.00005)

    for key, b in data.boroughs.items():
        assert by_label[key][3] == ("Con Edison" if b["gas"] == "coned" else "National Grid")


def test_monthly_baselines_match(book):
    """Every row of the workbook's Baseline_Monthly tab equals the database's, to its rounding."""
    table = rows(book["Baseline_Monthly"])[1:]
    con = sqlite3.connect(DEFAULT_DB)
    db = {(t, b, h, w, a, c, m): (usage, coned, ngrid) for t, b, h, w, a, c, m, usage, coned, ngrid in con.execute(
        "SELECT housing_type, bill_type, heat_on_bill, water_heat_on_bill, ac, gas_cooking, month, usage, "
        "bill_coned_usd, bill_national_grid_usd FROM baseline_monthly")}
    con.close()
    assert len(table) == len(db) == 720
    for r in table:
        key = (r[0], r[1], r[2], r[3], r[4] if r[4] != "" else None, r[5] if r[5] != "" else None, r[6])
        usage, coned, ngrid = db[key]
        assert r[8] == pytest.approx(usage, abs=0.051), key
        # The workbook prices with unrounded rates, so allow the build's rounding of the rate.
        assert r[10] == pytest.approx(coned, rel=2e-4, abs=0.02), key
        if ngrid is not None:
            assert r[11] == pytest.approx(ngrid, rel=2e-4, abs=0.02), key
