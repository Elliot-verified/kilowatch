"""Bill comparison engine for New York City homes.

Compares one month's electric or gas bill with what a similar NYC home would use and pay
that month. All baseline numbers come from the SQLite database in ``data/``, so updating
the database (see ``build/``) updates the calculator. Standard library only.

Method
------
1. Annual energy for a typical home of the same type comes from EIA RECS 2020 averages per
   end use: space heating, water heating, air conditioning, refrigerator, and everything else.
2. Only the end uses the bill pays for are kept (most NYC renters' heat and hot water are
   supplied by the building, so neither shows on their own bills).
3. Heating and cooling are scaled to NYC's climate. Electric main heat uses the RECS ratio for
   homes whose main heat is electric.
4. Floor area and household size, if given, scale end uses with an elasticity:
   ``use * (yours / typical) ** elasticity``, with the ratio held between 0.25 and 4.
5. Annual use is spread over months: heating by Central Park heating degree days, cooling by
   cooling degree days, water heating with a mild winter bump, everything else evenly.
6. Bills are ``fixed charge + price per unit * usage``. When the bill's usage is known, the
   similar home is priced at the customer's own per-unit price, so the dollar gap reflects
   usage rather than supplier.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent / "data" / "nyc_energy_baselines.sqlite"

MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December"]

ELECTRIC, GAS = "electric", "gas"
UNITS = {ELECTRIC: "kWh", GAS: "therms"}

#: Gaps smaller than this (as a fraction of the similar-home bill) count as "about the same".
SAME_BAND = 0.10

#: How each end use is spread across the year.
_SEASON = {"heat": "heat", "cool": "cool", "water": "water", "fridge": "flat", "other": "flat"}

END_USE_LABELS = {
    ELECTRIC: {"cool": "Air conditioning", "heat": "Space heating", "water": "Water heating",
               "base": "Lights, fridge, appliances, electronics"},
    GAS: {"heat": "Space heating", "water": "Water heating", "base": "Cooking and clothes drying"},
}


# --------------------------------------------------------------------------- inputs
@dataclass
class Home:
    """The home the bill is for."""
    housing_type: str                 # 'apt5', 'apt24', 'sfa' or 'sfd'
    borough: str                      # 'manhattan', 'bronx', 'brooklyn', 'queens', 'staten'
    sqft: float | None = None         # floor area; None = typical for the housing type
    people: int | None = None         # household size; None = typical


@dataclass
class Bill:
    """One month's bill and what it pays for."""
    kind: str                         # 'electric' or 'gas'
    month: int                        # 1-12
    amount: float                     # bill total, $
    usage: float | None = None        # kWh or therms from the bill, if known
    # What the bill covers
    space_heat: bool = False          # electric: electric is the MAIN heat; gas: gas heat on this bill
    water_heat: bool = False          # water heater on this bill
    air_conditioning: bool = True     # electric only
    cooking: bool = True              # gas only: gas stove and/or dryer
    # Pricing
    gas_company: str | None = None    # 'coned' or 'ngrid'; None = the borough's usual gas company
    fixed_charge: float | None = None  # override the utility's monthly fixed charge
    price_per_unit: float | None = None  # override the utility's $/kWh or $/therm


# --------------------------------------------------------------------------- outputs
@dataclass
class MonthBaseline:
    month: int
    usage: float
    bill: float

    @property
    def name(self) -> str:
        return MONTH_NAMES[self.month - 1]


@dataclass
class Comparison:
    kind: str
    unit: str
    month: int
    utility: str
    amount: float                     # what the customer paid
    user_usage: float                 # from the bill, or estimated from the amount
    usage_given: bool
    fixed_charge: float
    price_per_unit: float             # customer's own price if usage was given, else the default
    similar_usage: float
    similar_bill: float
    end_uses: dict[str, float]        # label -> similar-home usage this month
    months: list[MonthBaseline]
    annual_gap: float | None          # $/yr if this month's usage gap held all year
    peer_description: str
    warnings: list[str] = field(default_factory=list)

    @property
    def difference(self) -> float:
        """Dollars paid above (+) or below (-) the similar home."""
        return self.amount - self.similar_bill

    @property
    def percent_difference(self) -> float | None:
        return self.difference / self.similar_bill if self.similar_bill > 0 else None

    @property
    def usage_gap(self) -> float | None:
        """Customer usage relative to the similar home, as a fraction (+0.18 = 18% more)."""
        return self.user_usage / self.similar_usage - 1 if self.similar_usage > 0 else None

    @property
    def verdict(self) -> str:
        p = self.percent_difference
        if p is None or abs(p) < SAME_BAND:
            return "about the same"
        return "higher" if p > 0 else "lower"

    @property
    def month_name(self) -> str:
        return MONTH_NAMES[self.month - 1]

    def summary(self) -> str:
        p = self.percent_difference or 0.0
        d = abs(self.difference)
        if self.verdict == "about the same":
            head = f"About the same as a similar home (${d:,.2f} {'more' if p > 0 else 'less'}, {abs(p):.0%})."
        else:
            head = (f"You paid ${d:,.2f} ({abs(p):.0%}) {'more' if p > 0 else 'less'} "
                    f"than a similar home.")
        src = "from your bill" if self.usage_given else "estimated from the bill amount"
        lines = [
            head,
            f"Similar home, {self.month_name}: {self.similar_usage:,.1f} {self.unit}, about ${self.similar_bill:,.2f}.",
            f"You: {self.user_usage:,.1f} {self.unit} ({src}), ${self.amount:,.2f}.",
        ]
        if self.annual_gap is not None:
            lines.append(f"If this usage gap held all year: about ${abs(self.annual_gap):,.0f} "
                         f"{'more' if self.annual_gap >= 0 else 'less'} per year.")
        lines.append(f"Similar home: {self.peer_description}")
        lines += [f"Note: {w}" for w in self.warnings]
        return "\n".join(lines)


# --------------------------------------------------------------------------- data
@dataclass
class HousingType:
    key: str
    label: str
    avg_sqft: float
    avg_people: float
    electric: dict[str, float]        # heat, water, cool, fridge, other (kWh/yr)
    gas: dict[str, float]             # heat, water, other (therms/yr)


@dataclass
class Utility:
    key: str
    name: str
    fixed_charge: float
    price_per_unit: float


class Baselines:
    """Baseline parameters loaded from the NYC energy baselines database."""

    def __init__(self, types, utilities, boroughs, shares, constants, bedroom_sqft=None):
        self.types: dict[str, HousingType] = types
        self.utilities: dict[str, Utility] = utilities
        self.boroughs: dict[str, dict] = boroughs
        self.shares: dict[str, list[float]] = shares
        self.constants: dict[str, float] = constants
        #: Typical apartment floor area by bedroom count (0 = studio, 3 = three or more); fee check only.
        self.bedroom_sqft: dict[int, float] = bedroom_sqft or {}

    @classmethod
    def load(cls, db_path: str | Path = DEFAULT_DB) -> "Baselines":
        con = sqlite3.connect(f"file:{Path(db_path)}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            types = {}
            for r in con.execute("SELECT * FROM housing_type_params"):
                types[r["housing_type"]] = HousingType(
                    key=r["housing_type"], label=r["label"],
                    avg_sqft=r["avg_sqft"], avg_people=r["avg_household_size"],
                    electric={"heat": r["elec_kwh_space_heat"], "water": r["elec_kwh_water_heat"],
                              "cool": r["elec_kwh_ac"], "fridge": r["elec_kwh_refrigerators"],
                              "other": r["elec_kwh_other"]},
                    gas={"heat": r["gas_therms_space_heat"], "water": r["gas_therms_water_heat"],
                         "other": r["gas_therms_other"]})
            utilities = {r["utility_key"]: Utility(r["utility_key"], r["utility"],
                                                   r["fixed_usd_per_month"], r["usd_per_unit"])
                         for r in con.execute("SELECT * FROM utility_rates")}
            boroughs = {}
            for r in con.execute("SELECT * FROM boroughs"):
                boroughs[r["borough"]] = {
                    "label": r["label"],
                    "gas": "coned" if r["gas_utility"] == "Con Edison" else "ngrid",
                    "note": r["note"]}
            rows = con.execute("SELECT heat_share, cool_share, water_share FROM climate_monthly "
                               "ORDER BY month").fetchall()
            shares = {"heat": [r[0] for r in rows], "cool": [r[1] for r in rows],
                      "water": [r[2] for r in rows], "flat": [1 / 12] * 12}
            for k in ("heat", "cool", "water"):          # guard against rounding drift
                total = sum(shares[k])
                shares[k] = [x / total for x in shares[k]]
            constants = dict(con.execute("SELECT name, value FROM model_constants").fetchall())
            has_bedrooms = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                                       "AND name='apartment_sqft_by_bedrooms'").fetchone()
            bedroom_sqft = ({r[0]: r[1] for r in con.execute("SELECT bedrooms, sqft FROM apartment_sqft_by_bedrooms")}
                            if has_bedrooms else {})
        finally:
            con.close()
        return cls(types, utilities, boroughs, shares, constants, bedroom_sqft)

    # ----------------------------------------------------------------- core algorithm
    def annual_use(self, housing_type: str, kind: str, *, space_heat=False, water_heat=False,
                   air_conditioning=False, cooking=False, sqft=None, people=None) -> dict[str, float]:
        """Annual end-use amounts (kWh or therms) for a similar NYC home."""
        t = self._type(housing_type)
        c = self.constants
        rs = _ratio(sqft, t.avg_sqft)
        rp = _ratio(people, t.avg_people)
        out: dict[str, float] = {}
        if kind == ELECTRIC:
            e = t.electric
            out["fridge"] = e["fridge"]
            out["other"] = e["other"] * rs ** c["elasticity_sqft_other"] * rp ** c["elasticity_members_other"]
            if air_conditioning:
                out["cool"] = e["cool"] * c["nyc_cooling_climate_factor"] * rs ** c["elasticity_sqft_cool"]
            if water_heat:
                out["water"] = e["water"] * rp ** c["elasticity_members_water"]
            if space_heat:
                out["heat"] = (e["heat"] * c["main_electric_heat_factor"] * c["nyc_heating_climate_factor"]
                               * rs ** c["elasticity_sqft_heat"])
        elif kind == GAS:
            g = t.gas
            if space_heat:
                out["heat"] = g["heat"] * c["nyc_heating_climate_factor"] * rs ** c["elasticity_sqft_heat"]
            if water_heat:
                out["water"] = g["water"] * rp ** c["elasticity_members_water"]
            if cooking:
                out["other"] = g["other"] * rp ** c["elasticity_members_other"]
        else:
            raise ValueError(f"Bill type must be '{ELECTRIC}' or '{GAS}', not {kind!r}.")
        return out

    def monthly_use(self, housing_type: str, kind: str, month: int, **covers) -> tuple[float, dict[str, float]]:
        """Similar-home usage in one month, and its split by end use."""
        _check_month(month)
        annual = self.annual_use(housing_type, kind, **covers)
        parts = {k: v * self.shares[_SEASON[k]][month - 1] for k, v in annual.items()}
        return sum(parts.values()), parts

    def utility_for(self, kind: str, borough: str, gas_company: str | None = None) -> Utility:
        if kind == ELECTRIC:
            return self.utilities["coned_elec"]
        company = gas_company or self._borough(borough)["gas"]
        if company not in ("coned", "ngrid"):
            raise ValueError("Gas company must be 'coned' (Con Edison) or 'ngrid' (National Grid).")
        return self.utilities[f"{company}_gas"]

    # ----------------------------------------------------------------- lookups
    def _type(self, key: str) -> HousingType:
        try:
            return self.types[key]
        except KeyError:
            raise ValueError(f"Unknown housing type {key!r}. Use one of: {', '.join(self.types)}.") from None

    def _borough(self, key: str) -> dict:
        try:
            return self.boroughs[key]
        except KeyError:
            raise ValueError(f"Unknown borough {key!r}. Use one of: {', '.join(self.boroughs)}.") from None


def _ratio(x, typical):
    if not x:
        return 1.0
    return min(4.0, max(0.25, x / typical))


def _check_month(month):
    if not isinstance(month, int) or not 1 <= month <= 12:
        raise ValueError("Month must be a whole number from 1 to 12.")


def _covers(bill: Bill) -> dict:
    if bill.kind == ELECTRIC:
        return dict(space_heat=bill.space_heat, water_heat=bill.water_heat,
                    air_conditioning=bill.air_conditioning)
    return dict(space_heat=bill.space_heat, water_heat=bill.water_heat, cooking=bill.cooking)


def describe_peer(data: Baselines, bill: Bill, home: Home) -> str:
    t = data._type(home.housing_type)
    kinds = {"apt5": "an apartment in a building with 5+ units", "apt24": "an apartment in a 2-4 unit building",
             "sfa": "a townhouse or rowhouse", "sfd": "a detached house"}
    size = (f"about {home.sqft:,.0f} sq ft" if home.sqft
            else f"typical size (about {t.avg_sqft:,.0f} sq ft)")
    if home.people:
        ppl = "6 or more people" if home.people >= 6 else f"{home.people} {'person' if home.people == 1 else 'people'}"
    else:
        ppl = f"a typical household ({t.avg_people:.1f} people)"
    if bill.kind == ELECTRIC:
        covers = ["lights and appliances"] + (["air conditioning"] if bill.air_conditioning else []) \
            + (["electric heat"] if bill.space_heat else []) + (["an electric water heater"] if bill.water_heat else [])
    else:
        covers = (["heating"] if bill.space_heat else []) + (["water heating"] if bill.water_heat else []) \
            + (["cooking and drying"] if bill.cooking else [])
    listed = covers[0] if len(covers) == 1 else ", ".join(covers[:-1]) + " and " + covers[-1]
    return (f"{kinds.get(home.housing_type, t.label)} in {data._borough(home.borough)['label']}, {size}, with {ppl}, "
            f"whose {bill.kind} bill covers {listed}.")


# --------------------------------------------------------------------------- main entry point
def compare_bill(bill: Bill, home: Home, data: Baselines | None = None) -> Comparison:
    """Compare one bill with a similar NYC home. Raises ValueError for unusable input."""
    data = data or Baselines.load()
    if bill.kind not in UNITS:
        raise ValueError(f"Bill type must be '{ELECTRIC}' or '{GAS}'.")
    _check_month(bill.month)
    if bill.amount is None or bill.amount <= 0:
        raise ValueError("Enter the bill total (a dollar amount above zero).")
    if bill.usage is not None and bill.usage < 0:
        raise ValueError("Usage can't be negative. Leave it blank if you don't know it.")
    covers = _covers(bill)
    if bill.kind == GAS and not any(covers.values()):
        raise ValueError("Tick at least one thing the gas bill pays for (heat, hot water, or stove/dryer).")
    data._type(home.housing_type)
    data._borough(home.borough)

    util = data.utility_for(bill.kind, home.borough, bill.gas_company)
    fixed = util.fixed_charge if bill.fixed_charge is None else bill.fixed_charge
    rate = util.price_per_unit if not bill.price_per_unit else bill.price_per_unit
    unit = UNITS[bill.kind]
    warnings: list[str] = []

    usage_given = bill.usage is not None and bill.usage > 0
    if usage_given:
        user_usage = bill.usage
        if bill.amount > fixed:
            price = (bill.amount - fixed) / bill.usage
        else:
            price = rate
            warnings.append(f"The bill is at or below the fixed charge (${fixed:,.2f}), "
                            f"so the default price per {unit.rstrip('s')} is used.")
    else:
        user_usage = max(0.0, (bill.amount - fixed) / rate)
        price = rate
        if bill.amount <= fixed:
            warnings.append(f"The bill is at or below the fixed charge (${fixed:,.2f}), so there is almost "
                            "no usage to compare. Add the usage from the bill for a closer look.")

    shape = dict(covers, sqft=home.sqft, people=home.people)
    similar_usage, parts = data.monthly_use(home.housing_type, bill.kind, bill.month, **shape)
    similar_bill = fixed + price * similar_usage

    months, variable_year = [], 0.0
    for m in range(1, 13):
        u, _ = data.monthly_use(home.housing_type, bill.kind, m, **shape)
        months.append(MonthBaseline(m, u, fixed + price * u))
        variable_year += price * u
    annual_gap = (user_usage / similar_usage - 1) * variable_year if similar_usage > 0 else None

    labels = END_USE_LABELS[bill.kind]
    grouped = {"heat": parts.get("heat", 0.0), "cool": parts.get("cool", 0.0), "water": parts.get("water", 0.0),
               "base": parts.get("fridge", 0.0) + parts.get("other", 0.0)}
    end_uses = {labels[k]: v for k, v in grouped.items() if k in labels and v > 0.005}

    return Comparison(
        kind=bill.kind, unit=unit, month=bill.month, utility=util.name, amount=bill.amount,
        user_usage=user_usage, usage_given=usage_given, fixed_charge=fixed, price_per_unit=price,
        similar_usage=similar_usage, similar_bill=similar_bill, end_uses=end_uses, months=months,
        annual_gap=annual_gap, peer_description=describe_peer(data, bill, home), warnings=warnings)
