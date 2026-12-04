"""The fee report: everything behind one fee check, in a form that can be printed and attached
to a letter.

It adds what the free check does not show: the similar home's cost month by month, the rates and
assumptions used, the method, and every source. ``build_report`` returns a JSON-ready dict; the
web page ``public/report.html`` lays it out.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

from . import engine
from .engine import DEFAULT_DB, ELECTRIC, GAS, MONTH_NAMES, Baselines, Home
from .fee import (ELECTRIC_LABELS, GAS_LABELS, VERDICT_TITLES, Fee, check_fee, covered_keys,
                  describe_coverage, floor_area)

METHOD = [
    "Similar home. Annual electricity and gas come from the U.S. Energy Information Administration's 2020 "
    "Residential Energy Consumption Survey, by end use, for the same type of home.",
    "What the fee covers. Only the services the fee pays for are kept. Heat and hot water count as gas or "
    "electric, whichever the building uses.",
    "New York climate. Heating and cooling are scaled to the survey's mixed-humid climate zone, which "
    "includes New York City.",
    "Size and household. Each use is scaled for floor area and household size, with the ratio to a typical "
    "home held between 0.25 and 4.",
    "Month or year. A flat fee is the same every month, so by default it is compared with the yearly "
    "average month. When a month is chosen, heating follows Central Park heating degree days, cooling "
    "follows cooling degree days, and water heating rises slightly in winter. The month-by-month table "
    "shows the whole year either way.",
    "Price. Each utility's fixed monthly charge plus its price per unit, at 2025 New York City rates. "
    "These are yearly averages: the month changes how much energy a similar home uses, not the price "
    "per unit.",
    "Range. Homes vary, so the report shows where the middle half of similar homes fall. There is no "
    "measured spread for gas yet, so a gas-only fee has no range.",
    "Verdict. Within 10% of typical counts as about typical. Higher but inside the range is above typical. "
    "Beyond the range is well above typical.",
]
CAVEAT = ("A gap is a reason to ask, not proof of an overcharge. This report estimates what a similar home "
          "would pay; it is not a utility bill and not legal advice.")


def _money0(x: float) -> str:
    return f"${abs(x):,.0f}"


def _reference_rows(db_path: str | Path, utility_keys: list[str]) -> tuple[list[dict], list[dict]]:
    """Rates used and all sources, read straight from the baselines database."""
    con = sqlite3.connect(f"file:{Path(db_path)}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rates = [dict(utility=r["utility"], fuel=r["fuel"], fixed=r["fixed_usd_per_month"], rate=r["usd_per_unit"],
                      unit=r["unit"], basis=r["basis"])
                 for r in con.execute("SELECT * FROM utility_rates") if r["utility_key"] in utility_keys]
        sources = [dict(title=r["title"], publisher=r["publisher"], year=r["data_year"], url=r["url"])
                   for r in con.execute("SELECT * FROM sources ORDER BY rowid")]
    finally:
        con.close()
    return rates, sources


def monthly_costs(fee: Fee, home: Home, data: Baselines) -> list[dict]:
    """The similar home's usage and cost for the covered services, month by month."""
    check = check_fee(fee, home, data)
    sqft, _ = floor_area(fee, home, data)
    e_keys, g_keys = covered_keys(fee)
    shape = dict(sqft=sqft, people=home.people)
    ue, ug = check.electric_utility, check.gas_utility
    rows = []
    for month in range(1, 13):
        _, e_parts = data.monthly_use(home.housing_type, ELECTRIC, month, space_heat=fee.heat_fuel == "electric",
                                      water_heat=fee.water_fuel == "electric",
                                      air_conditioning=fee.air_conditioning, **shape)
        _, g_parts = data.monthly_use(home.housing_type, GAS, month, space_heat=fee.heat_fuel == "gas",
                                      water_heat=fee.water_fuel == "gas", cooking=True, **shape)
        kwh = sum(e_parts.get(k, 0.0) for k in e_keys)
        therms = sum(g_parts.get(k, 0.0) for k in g_keys)
        typical = check.electric_fixed + ue.price_per_unit * kwh + check.gas_fixed + ug.price_per_unit * therms
        rows.append(dict(month=MONTH_NAMES[month - 1], kwh=kwh, therms=therms, typical=typical,
                         fee=fee.amount, difference=fee.amount - typical))
    return rows


def build_report(fee: Fee, home: Home, data: Baselines | None = None, today: date | None = None,
                 db_path: str | Path = DEFAULT_DB) -> dict:
    """Everything in the fee report, as a JSON-ready dict. Raises ValueError for unusable input."""
    data = data or Baselines.load(db_path)
    check = check_fee(fee, home, data)
    months = monthly_costs(fee, home, data)
    sqft, sqft_given = floor_area(fee, home, data)
    t = data._type(home.housing_type)

    used = ([("coned_elec")] if check.electric_parts else []) + ([check.gas_utility.key] if check.gas_parts else [])
    rates, sources = _reference_rows(db_path, used)

    usage = []
    if check.kwh > 0:
        usage.append(f"about {check.kwh:,.0f} kWh of electricity")
    if check.therms > 0:
        usage.append(f"about {check.therms:,.1f} therms of gas")
    companies = []
    if check.kwh > 0:
        companies.append(check.electric_utility.name)
    if check.therms > 0 and check.gas_utility.name not in companies:
        companies.append(check.gas_utility.name)
    direction = "above" if check.difference >= 0 else "below"

    # The figures the landlord letter states, so the report and the letter can be read side by side.
    when = f" in {check.month_name}" if check.month else ""
    per = "" if check.month else " a month"
    rates_text = f"{' and '.join(companies)}'s 2025 residential rates"
    year_more = "more" if check.annual_gap >= 0 else "less"
    letter_points = [
        f"Flat energy fee: {_money0(fee.amount)} a month, covering {describe_coverage(fee)}.",
        f"Similar home: {check.peer_description}",
        f"Typical use{when}: {' and '.join(usage)}{per}.",
        f"Typical cost{when} at {rates_text}: about {_money0(check.typical)}{per}.",
    ]
    if check.has_range:
        letter_points.append(f"Most similar homes pay between {_money0(check.low)} and {_money0(check.high)}{when or per}.")
    if check.month:
        letter_points.append(f"In {check.month_name} the fee is about {_money0(check.difference)} {direction} the typical cost.")
        letter_points.append(f"Over a whole year a similar home averages about {_money0(check.yearly_typical)} a month, "
                             f"so the fee comes to about {_money0(check.annual_gap)} {year_more} a year.")
    else:
        letter_points.append(f"The fee is about {_money0(check.difference)} a month {direction} the typical cost, "
                             f"or about {_money0(check.annual_gap)} {year_more} a year.")

    if sqft is None:
        size = f"{t.avg_sqft:,.0f} sq ft, typical for this type of home"
    elif sqft_given:
        size = f"{sqft:,.0f} sq ft, as entered"
    else:
        size = f"{sqft:,.0f} sq ft, typical for the bedroom count"
    assumptions = [
        f"Floor area: {size}.",
        f"Household: {home.people} {'person' if home.people == 1 else 'people'}." if home.people
        else f"Household: typical for this type of home ({t.avg_people:.1f} people).",
        f"Air conditioning: {'yes' if fee.air_conditioning else 'no'}.",
        "Gaps under 10% count as about typical.",
    ]
    if check.has_range:
        assumptions.append(
            f"Range: electricity use scaled by {data.constants['fee_spread_p25']:g} and "
            f"{data.constants['fee_spread_p75']:g}, the 25th and 75th percentiles of real New York apartments "
            "around the model's estimate.")

    year_typical = sum(m["typical"] for m in months)
    return {
        "title": "Energy fee report",
        "generated": (today or date.today()).isoformat(),
        "engine": f"nyc-bill-check {engine_version()}",
        "verdict": check.verdict,
        "verdictTitle": VERDICT_TITLES[check.verdict],
        "fee": fee.amount,
        "month": check.month or 0,
        "monthName": check.month_name,
        "yearlyTypical": check.yearly_typical,
        "totalLabel": check.total_label,
        "typical": check.typical,
        "low": check.low,
        "high": check.high,
        "hasRange": check.has_range,
        "difference": check.difference,
        "annualGap": check.annual_gap,
        "percent": check.percent_difference,
        "covers": describe_coverage(fee),
        "peer": check.peer_description,
        "usage": {"kwh": check.kwh, "therms": check.therms},
        "lines": [{"label": row.label, "quantity": row.quantity, "unit": row.unit, "cost": row.cost}
                  for row in check.lines],
        "months": months,
        "year": {"typical": year_typical, "fee": fee.amount * 12, "difference": fee.amount * 12 - year_typical},
        "rates": rates,
        "assumptions": assumptions,
        "letterPoints": letter_points,
        "method": METHOD,
        "sources": sources,
        "caveat": CAVEAT,
    }


#: How much of the sample is shown in full. The rest is withheld, and the page blurs placeholders.
SAMPLE_VISIBLE_MONTHS = 3
SAMPLE_VISIBLE_METHOD_STEPS = 2


def sample_view(report: dict) -> dict:
    """The free sample of a report: the summary, the letter's figures, the itemised cost and the
    sources in full; most of the month-by-month table, the rates and assumptions, and the later
    method steps withheld.

    Withheld values are removed here, on the server, not just hidden by the page. ``locked`` says
    how much was held back so the page can show blurred placeholders of the right size.
    """
    months = [m if i < SAMPLE_VISIBLE_MONTHS else {"month": m["month"], "locked": True}
              for i, m in enumerate(report["months"])]
    sample = dict(report)
    sample.update(
        months=months,
        rates=[],
        assumptions=[],
        method=report["method"][:SAMPLE_VISIBLE_METHOD_STEPS],
        locked={
            "months": len(report["months"]) - SAMPLE_VISIBLE_MONTHS,
            "rates": len(report["rates"]),
            "assumptions": len(report["assumptions"]),
            "methodSteps": len(report["method"]) - SAMPLE_VISIBLE_METHOD_STEPS,
        },
    )
    return sample


def engine_version() -> str:
    from . import __version__
    return __version__


__all__ = ["build_report", "sample_view", "monthly_costs", "METHOD", "CAVEAT", "ELECTRIC_LABELS", "GAS_LABELS", "engine"]
