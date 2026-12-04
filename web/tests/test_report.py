"""The paid report's content."""
import json
from datetime import date

import pytest

from nyc_bill_check import Baselines, Fee, Home
from nyc_bill_check.report import build_report, monthly_costs


@pytest.fixture(scope="module")
def data():
    return Baselines.load()


def test_report_for_the_default_example(data):
    r = build_report(Fee(155, bedrooms=1), Home("apt5", "manhattan", people=2), data, today=date(2026, 12, 4))
    assert r["generated"] == "2026-12-04" and r["engine"].startswith("nyc-bill-check ")
    assert r["verdict"] == "well_above" and r["verdictTitle"] == "Well above typical"
    assert r["typical"] == pytest.approx(112.8935, abs=1e-4) and r["month"] == 0
    assert r["covers"] == "electricity"
    assert sum(row["cost"] for row in r["lines"]) == pytest.approx(r["typical"])
    # The figures the letter states.
    points = " ".join(r["letterPoints"])
    assert "Flat energy fee: $155 a month, covering electricity." in points
    assert "Typical use: about 280 kWh of electricity a month." in points
    assert "Typical cost at Con Edison's 2025 residential rates: about $113 a month." in points
    assert "Most similar homes pay between $81 and $132 a month." in points
    assert "about $42 a month above the typical cost, or about $505 more a year." in points
    # Reference material comes from the database.
    assert [x["utility"] for x in r["rates"]] == ["Con Edison"] and r["rates"][0]["rate"] == 0.3306
    assert len(r["sources"]) == 12 and all(s["url"].startswith("https://") for s in r["sources"])
    assert len(r["method"]) == 8 and "not proof of an overcharge" in r["caveat"]
    json.dumps(r)


def test_months_add_up_to_the_year(data):
    fee = Fee(320, electricity=True, cooking_gas=True, heat=True, hot_water=True, bedrooms=2)
    home = Home("apt24", "brooklyn", people=3)
    r = build_report(fee, home, data)
    months = r["months"]
    assert [m["month"] for m in months][0::6] == ["January", "July"] and len(months) == 12
    assert r["year"]["typical"] == pytest.approx(12 * r["typical"], rel=1e-9)
    assert r["year"]["fee"] == 3840 and r["year"]["difference"] == pytest.approx(r["annualGap"])
    assert months[0]["therms"] > months[6]["therms"] * 3          # gas heat is a winter cost
    assert months[6]["kwh"] > months[0]["kwh"]                    # air conditioning is a summer cost
    assert monthly_costs(fee, home, data) == months
    assert {x["utility"] for x in r["rates"]} == {"Con Edison", "National Grid"}


def test_report_for_one_month(data):
    r = build_report(Fee(155, bedrooms=1, month=7), Home("apt5", "manhattan", people=2), data)
    assert r["month"] == 7 and r["monthName"] == "July" and r["verdict"] == "below"
    assert r["typical"] == pytest.approx(r["months"][6]["typical"])
    assert r["yearlyTypical"] == pytest.approx(112.8935, abs=1e-4)
    points = " ".join(r["letterPoints"])
    assert "Typical cost in July at Con Edison's 2025 residential rates: about $179." in points
    assert "In July the fee is about $24 below the typical cost." in points
    assert "averages about $113 a month, so the fee comes to about $505 more a year." in points


def test_gas_only_report_has_no_range(data):
    r = build_report(Fee(60, electricity=False, cooking_gas=True, air_conditioning=False, bedrooms=0),
                     Home("apt5", "queens", people=1), data)
    assert not r["hasRange"] and r["usage"]["kwh"] == 0
    assert not any("Most similar homes" in p for p in r["letterPoints"])
    assert [x["utility"] for x in r["rates"]] == ["National Grid"]


def test_bad_input_is_refused(data):
    with pytest.raises(ValueError, match="at least one"):
        build_report(Fee(100, electricity=False), Home("apt5", "manhattan"), data)
