import sqlite3

import pytest

from nyc_bill_check.engine import DEFAULT_DB, Baselines, Bill, Home, compare_bill


@pytest.fixture(scope="module")
def data():
    return Baselines.load()


def test_example_electric_bill(data):
    r = compare_bill(Bill("electric", 7, 238.50, usage=620, air_conditioning=True),
                     Home("apt5", "manhattan", people=2), data)
    assert r.utility == "Con Edison"
    assert r.similar_usage == pytest.approx(524.6, abs=0.1)
    assert r.difference == pytest.approx(33.61, abs=0.01)
    assert r.verdict == "higher"
    assert r.annual_gap == pytest.approx(232, abs=1)


def test_brooklyn_gas_uses_national_grid(data):
    r = compare_bill(Bill("gas", 1, 310, usage=140, space_heat=True, water_heat=True, cooking=True),
                     Home("sfa", "brooklyn", people=2), data)
    assert r.utility == "National Grid"
    assert r.similar_usage == pytest.approx(108.0, abs=0.1)
    assert r.difference == pytest.approx(65.30, abs=0.01)


def test_queens_gas_company_can_be_overridden(data):
    bill = Bill("gas", 3, 60, cooking=True)
    assert compare_bill(bill, Home("apt5", "queens"), data).utility == "National Grid"
    bill.gas_company = "coned"
    assert compare_bill(bill, Home("apt5", "queens"), data).utility == "Con Edison"


def test_matches_utility_typical_customers(data):
    # Con Edison's typical NYC customer: 280 kWh/month. Typical heating customers: ~1,000 therms/yr.
    apt = sum(data.monthly_use("apt5", "electric", m, air_conditioning=True)[0] for m in range(1, 13)) / 12
    assert apt == pytest.approx(280, rel=0.10)
    house = sum(data.annual_use("sfd", "gas", space_heat=True, water_heat=True, cooking=True).values())
    assert house == pytest.approx(1000, rel=0.10)


def test_months_add_up_to_the_year(data):
    covers = dict(space_heat=True, water_heat=True, air_conditioning=True)
    annual = sum(data.annual_use("sfd", "electric", **covers).values())
    monthly = sum(data.monthly_use("sfd", "electric", m, **covers)[0] for m in range(1, 13))
    assert monthly == pytest.approx(annual, rel=1e-9)


def test_usage_estimated_from_amount_when_missing(data):
    util = data.utilities["coned_elec"]
    r = compare_bill(Bill("electric", 7, 150), Home("apt5", "bronx"), data)
    assert not r.usage_given
    assert r.user_usage == pytest.approx((150 - util.fixed_charge) / util.price_per_unit)


def test_bigger_home_and_household_raise_the_baseline(data):
    small = compare_bill(Bill("electric", 7, 150, air_conditioning=True), Home("apt5", "bronx", 500, 1), data)
    big = compare_bill(Bill("electric", 7, 150, air_conditioning=True), Home("apt5", "bronx", 1500, 4), data)
    assert big.similar_usage > small.similar_usage


def test_engine_matches_database_baselines(data):
    con = sqlite3.connect(DEFAULT_DB)
    rows = con.execute("SELECT housing_type, bill_type, heat_on_bill, water_heat_on_bill, ac, gas_cooking, "
                       "month, usage FROM baseline_monthly").fetchall()
    for t, b, heat, water, ac, cook, m, usage in rows:
        kind = "electric" if b == "elec" else "gas"
        got, _ = data.monthly_use(t, kind, m, space_heat=bool(heat), water_heat=bool(water),
                                  air_conditioning=bool(ac), cooking=bool(cook))
        assert got == pytest.approx(usage, abs=0.051)


@pytest.mark.parametrize("bill, home, message", [
    (Bill("electric", 7, 0), Home("apt5", "manhattan"), "bill total"),
    (Bill("gas", 1, 50, cooking=False), Home("apt5", "manhattan"), "at least one"),
    (Bill("electric", 13, 50), Home("apt5", "manhattan"), "Month"),
    (Bill("electric", 7, 50), Home("apt5", "hoboken"), "borough"),
    (Bill("electric", 7, 50), Home("castle", "manhattan"), "housing type"),
    (Bill("water", 7, 50), Home("apt5", "manhattan"), "Bill type"),
])
def test_bad_input_raises_clear_errors(data, bill, home, message):
    with pytest.raises(ValueError, match=message):
        compare_bill(bill, home, data)
