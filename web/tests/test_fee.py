"""The flat-fee engine. Expected numbers come from the Fee Check page's own JavaScript model."""
import pytest

from nyc_bill_check import Baselines, Fee, Home, check_fee


@pytest.fixture(scope="module")
def data():
    return Baselines.load()


def test_default_example_electricity_only(data):
    r = check_fee(Fee(155, bedrooms=1), Home("apt5", "manhattan", people=2), data)
    assert r.typical == pytest.approx(112.8935, abs=1e-4)
    assert (r.low, r.high) == (pytest.approx(80.9966, abs=1e-4), pytest.approx(132.2728, abs=1e-4))
    assert r.kwh == pytest.approx(280.4705, abs=1e-4) and r.therms == 0
    assert r.percent_difference == pytest.approx(0.37297, abs=1e-5)
    assert r.verdict == "well_above" and r.is_high and r.has_range
    assert list(r.electric_parts) == ["fridge", "other", "cool"] and not r.gas_parts
    assert r.difference == pytest.approx(42.11, abs=0.01) and r.annual_gap == pytest.approx(505.28, abs=0.01)
    assert r.sqft == 700 and not r.sqft_given


def test_all_services_gas_heat_brooklyn(data):
    fee = Fee(320, electricity=True, cooking_gas=True, heat=True, hot_water=True, bedrooms=2)
    r = check_fee(fee, Home("apt24", "brooklyn", people=3), data)
    assert r.typical == pytest.approx(275.1185, abs=1e-4)
    assert (r.low, r.high) == (pytest.approx(231.407, abs=1e-4), pytest.approx(301.6757, abs=1e-4))
    assert r.kwh == pytest.approx(384.3562, abs=1e-4) and r.therms == pytest.approx(50.9363, abs=1e-4)
    assert r.gas_utility.name == "National Grid"
    assert list(r.gas_parts) == ["heat", "water", "other"]
    assert r.verdict == "well_above"


def test_gas_only_has_no_range(data):
    r = check_fee(Fee(60, electricity=False, cooking_gas=True, air_conditioning=False, bedrooms=0),
                  Home("apt5", "queens", people=1), data)
    assert r.typical == r.low == r.high == pytest.approx(28.7668, abs=1e-4)
    assert r.kwh == 0 and r.therms == pytest.approx(2.1023, abs=1e-4)
    assert not r.has_range and r.electric_fixed == 0


def test_electric_heat_and_hot_water_townhouse(data):
    fee = Fee(400, heat=True, hot_water=True, heat_fuel="electric", water_fuel="electric", air_conditioning=False)
    r = check_fee(fee, Home("sfa", "bronx", sqft=1500, people=4), data)
    assert r.typical == pytest.approx(349.4608, abs=1e-4)
    assert (r.low, r.high) == (pytest.approx(236.1847, abs=1e-4), pytest.approx(418.2825, abs=1e-4))
    assert r.kwh == pytest.approx(996.0398, abs=1e-4)
    assert list(r.electric_parts) == ["fridge", "other", "heat", "water"]
    assert r.verdict == "above" and r.sqft_given


@pytest.mark.parametrize("amount, verdict", [(100, "below"), (115, "typical"), (130, "above"), (155, "well_above")])
def test_verdict_thresholds(data, amount, verdict):
    assert check_fee(Fee(amount, bedrooms=1), Home("apt5", "manhattan", people=2), data).verdict == verdict


def test_queens_gas_company_can_be_overridden(data):
    fee = Fee(90, electricity=False, cooking_gas=True, heat=True)
    assert check_fee(fee, Home("apt5", "queens"), data).gas_utility.name == "National Grid"
    fee.gas_company = "coned"
    assert check_fee(fee, Home("apt5", "queens"), data).gas_utility.name == "Con Edison"


def test_floor_area_falls_back_bedrooms_then_type(data):
    home = Home("apt5", "manhattan", people=2)
    assert check_fee(Fee(100, bedrooms=0), home, data).sqft == 500
    assert check_fee(Fee(100, bedrooms=5), home, data).sqft == 1100          # 3 means three or more
    typical = check_fee(Fee(100), home, data)
    assert typical.sqft is None and "typical size, about 870 sq ft" in typical.peer_description
    bigger = check_fee(Fee(100), Home("apt5", "manhattan", sqft=1400, people=2), data)
    assert bigger.typical > typical.typical and bigger.sqft_given


def test_detached_house_is_supported(data):
    r = check_fee(Fee(500, heat=True, hot_water=True, cooking_gas=True), Home("sfd", "staten", people=4), data)
    assert r.therms > 60 and r.typical > 300
    assert r.peer_description.startswith("A detached house in Staten Island")


def test_breakdown_adds_up_and_wording_matches_the_page(data):
    r = check_fee(Fee(155, bedrooms=1), Home("apt5", "manhattan", people=2), data)
    assert sum(row.cost for row in r.lines) == pytest.approx(r.typical)
    assert [row.label for row in r.lines] == ["Refrigerator", "Lights, appliances, electronics",
                                             "Air conditioning (yearly average)", "Con Edison monthly customer charge"]
    assert r.peer_description == ("A 1-bedroom apartment in a building with 5+ units in Manhattan "
                                  "(about 700 sq ft, typical for a 1-bedroom) with 2 people, using air conditioning.")
    assert "$42 a month above" in r.summary() and "$81 to $132" in r.summary()
    page = r.to_dict()
    assert page["verdict"] == "well_above" and page["hasRange"] and page["ue"]["rate"] == 0.3306
    assert page["annualGap"] == pytest.approx(page["diff"] * 12)


@pytest.mark.parametrize("fee, home, message", [
    (Fee(0), Home("apt5", "manhattan"), "monthly fee"),
    (Fee(-5), Home("apt5", "manhattan"), "monthly fee"),
    (Fee(100, electricity=False), Home("apt5", "manhattan"), "at least one"),
    (Fee(100, heat=True, heat_fuel="oil"), Home("apt5", "manhattan"), "fuel"),
    (Fee(100, bedrooms=-1), Home("apt5", "manhattan"), "Bedrooms"),
    (Fee(100), Home("apt5", "manhattan", sqft=-10), "Floor area"),
    (Fee(100), Home("apt5", "manhattan", people=0), "People"),
    (Fee(100), Home("apt5", "hoboken"), "borough"),
    (Fee(100), Home("castle", "manhattan"), "housing type"),
    (Fee(100, cooking_gas=True, gas_company="acme"), Home("apt5", "manhattan"), "Gas company"),
])
def test_bad_input_raises_clear_errors(data, fee, home, message):
    with pytest.raises(ValueError, match=message):
        check_fee(fee, home, data)
