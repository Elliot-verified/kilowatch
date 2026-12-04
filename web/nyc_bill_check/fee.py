"""Flat-fee check: is a landlord's flat monthly energy fee in line with a similar NYC home?

Some New York tenants pay their landlord one flat monthly fee for energy instead of a metered
utility bill. This module prices the same services for a similar home, so the tenant can see
whether the fee is in line.

It builds on the bill engine in ``engine.py`` and reads every number from the same database:

1. Annual electricity and gas for a similar home come from ``Baselines.annual_use`` (EIA RECS
   2020 end uses, NYC climate, scaled for floor area and household size).
2. Only the services the fee covers are kept: electricity, cooking gas, heat, hot water. Heat
   and hot water count as gas or electric depending on the fuel.
3. A flat fee is the same every month, so usage is averaged over the year (annual / 12).
4. The typical cost is each utility's ``fixed charge + price per unit x usage`` at 2025 rates.
5. Homes vary. The range where most similar homes fall scales the electricity use by the 25th
   and 75th percentiles of real New York apartments around the model (``fee_spread_p25`` and
   ``fee_spread_p75`` in the database). There is no measured spread for gas yet, so a fee that
   covers gas only has no range.
6. Within 10% of typical is "typical". Above that but inside the range is "above"; beyond the
   range is "well above".

Standard library only.
"""
from __future__ import annotations

from dataclasses import dataclass

from .engine import ELECTRIC, GAS, SAME_BAND, Baselines, Home, Utility

FUELS = ("gas", "electric")

#: Verdicts, from lowest fee to highest.
BELOW, TYPICAL, ABOVE, WELL_ABOVE = "below", "typical", "above", "well_above"
VERDICT_TITLES = {WELL_ABOVE: "Well above typical", ABOVE: "Above typical",
                  TYPICAL: "About typical", BELOW: "Below typical"}

HOME_LABELS = {"apt5": "apartment in a building with 5+ units", "apt24": "apartment in a 2–4 unit building",
               "sfa": "townhouse", "sfd": "detached house"}
ELECTRIC_LABELS = {"fridge": "Refrigerator", "other": "Lights, appliances, electronics",
                   "cool": "Air conditioning (yearly average)", "heat": "Electric heat (yearly average)",
                   "water": "Electric water heater"}
GAS_LABELS = {"other": "Cooking gas", "heat": "Gas heat (yearly average)", "water": "Gas water heater"}


# --------------------------------------------------------------------------- input
@dataclass
class Fee:
    """A flat monthly energy fee and what it pays for."""
    amount: float                      # dollars per month
    electricity: bool = True           # lights, appliances, and air conditioning if the home has it
    cooking_gas: bool = False          # gas stove
    heat: bool = False                 # space heating
    hot_water: bool = False            # water heater
    heat_fuel: str = "gas"             # 'gas' or 'electric'; only matters when heat is covered
    water_fuel: str = "gas"            # 'gas' or 'electric'; only matters when hot water is covered
    air_conditioning: bool = True      # the home uses air conditioning
    bedrooms: int | None = None        # 0 = studio, 3 = three or more; sets floor area when sqft is unknown
    gas_company: str | None = None     # 'coned' or 'ngrid'; None = the borough's usual gas company

    @property
    def covers_anything(self) -> bool:
        return self.electricity or self.cooking_gas or self.heat or self.hot_water


# --------------------------------------------------------------------------- output
@dataclass
class FeeLine:
    """One row of the typical-cost breakdown."""
    label: str
    quantity: float | None             # kWh or therms a month; None for fixed charges
    unit: str
    cost: float


@dataclass
class FeeCheck:
    fee: float
    kwh: float                         # similar home's electricity for the covered services, per month
    therms: float                      # similar home's gas for the covered services, per month
    electric_parts: dict[str, float]   # end use -> kWh a month, in display order
    gas_parts: dict[str, float]        # end use -> therms a month, in display order
    electric_utility: Utility
    gas_utility: Utility
    electric_fixed: float
    gas_fixed: float
    typical: float                     # what a typical similar home pays for the same services
    low: float                         # bottom of the middle half of similar homes
    high: float                        # top of the middle half
    has_range: bool                    # False when only gas is covered
    sqft: float | None                 # floor area used; None = typical for the housing type
    sqft_given: bool
    peer_description: str

    @property
    def electric_cost(self) -> float:
        return self.electric_fixed + self.electric_utility.price_per_unit * self.kwh

    @property
    def gas_cost(self) -> float:
        return self.gas_fixed + self.gas_utility.price_per_unit * self.therms

    @property
    def difference(self) -> float:
        """Dollars a month above (+) or below (-) the typical similar home."""
        return self.fee - self.typical

    @property
    def percent_difference(self) -> float:
        return self.fee / self.typical - 1 if self.typical > 0 else 0.0

    @property
    def annual_gap(self) -> float:
        return self.difference * 12

    @property
    def verdict(self) -> str:
        p = self.percent_difference
        if p < -SAME_BAND:
            return BELOW
        if p <= SAME_BAND:
            return TYPICAL
        return ABOVE if self.fee <= self.high else WELL_ABOVE

    @property
    def is_high(self) -> bool:
        return self.verdict in (ABOVE, WELL_ABOVE)

    @property
    def lines(self) -> list[FeeLine]:
        """The typical monthly cost, itemised."""
        out = [FeeLine(ELECTRIC_LABELS[k], v, "kWh", self.electric_utility.price_per_unit * v)
               for k, v in self.electric_parts.items()]
        if self.electric_fixed:
            out.append(FeeLine(f"{self.electric_utility.name} monthly customer charge", None, "", self.electric_fixed))
        out += [FeeLine(GAS_LABELS[k], v, "therms", self.gas_utility.price_per_unit * v)
                for k, v in self.gas_parts.items()]
        if self.gas_fixed:
            out.append(FeeLine(f"{self.gas_utility.name} gas customer charge", None, "", self.gas_fixed))
        return out

    def summary(self) -> str:
        d, p = abs(self.difference), self.percent_difference
        if self.is_high:
            head = (f"{VERDICT_TITLES[self.verdict]}: the fee is ${d:,.0f} a month above a typical similar home "
                    f"(about ${abs(self.annual_gap):,.0f} a year, {p:.0%} more).")
        elif self.verdict == TYPICAL:
            head = (f"About typical: within 10% of a similar home "
                    f"(${d:,.0f} {'more' if self.difference >= 0 else 'less'} a month).")
        else:
            head = f"Below typical: the fee is ${d:,.0f} a month below a typical similar home."
        rng = (f"Most similar homes pay ${self.low:,.0f} to ${self.high:,.0f}." if self.has_range
               else "Gas only, so there is no range yet.")
        lines = [head, f"Fee: ${self.fee:,.2f} a month. Typical similar home: ${self.typical:,.2f}. {rng}", ""]
        for row in self.lines:
            qty = "" if row.quantity is None else (f"{row.quantity:,.0f} kWh" if row.unit == "kWh"
                                                   else f"{row.quantity:,.1f} therms")
            lines.append(f"  {row.label:<42}{qty:>14}{row.cost:>12,.2f}")
        lines.append(f"  {'Typical monthly cost, same services':<42}{'':>14}{self.typical:>12,.2f}")
        lines += ["", f"Similar home: {self.peer_description}",
                  "A gap is a reason to ask, not proof of an overcharge."]
        return "\n".join(lines)

    def to_dict(self) -> dict:
        """JSON-ready result. Keys match what the Fee Check web page draws from."""
        def util(u: Utility) -> dict:
            return {"name": u.name, "fixed": u.fixed_charge, "rate": u.price_per_unit}
        return {
            "kwh": self.kwh, "therms": self.therms,
            "eParts": dict(self.electric_parts), "gParts": dict(self.gas_parts),
            "eFixed": self.electric_fixed, "gFixed": self.gas_fixed,
            "ue": util(self.electric_utility), "ug": util(self.gas_utility),
            "eCost": self.electric_cost, "gCost": self.gas_cost,
            "typical": self.typical, "lo": self.low, "hi": self.high,
            "pct": self.percent_difference, "diff": self.difference, "annualGap": self.annual_gap,
            "verdict": self.verdict, "hasRange": self.has_range,
        }


# --------------------------------------------------------------------------- helpers
def _bedrooms_text(bedrooms: int) -> str:
    return "studio" if bedrooms == 0 else ("3-bedroom" if bedrooms >= 3 else f"{bedrooms}-bedroom")


def describe_fee_peer(data: Baselines, fee: Fee, home: Home, sqft: float | None, sqft_given: bool) -> str:
    t = data._type(home.housing_type)
    label = HOME_LABELS.get(home.housing_type, t.label)
    borough = data._borough(home.borough)["label"]
    where = "the Bronx" if home.borough == "bronx" else borough
    if fee.bedrooms is not None:
        brs = _bedrooms_text(fee.bedrooms)
        what = f"A {brs} {label}"
    else:
        brs = None
        what = f"{'An' if label[0] in 'aeiou' else 'A'} {label}"
    if sqft is None:
        size = f"typical size, about {t.avg_sqft:,.0f} sq ft"
    elif sqft_given or brs is None:
        size = f"about {sqft:,.0f} sq ft"
    else:
        size = f"about {sqft:,.0f} sq ft, typical for a {brs}"
    if home.people:
        ppl = "1 person" if home.people == 1 else ("6 or more people" if home.people >= 6 else f"{home.people} people")
    else:
        ppl = f"a typical household ({t.avg_people:.1f} people)"
    ac = ", using air conditioning." if fee.air_conditioning else ", no air conditioning."
    return f"{what} in {where} ({size}) with {ppl}{ac}"


def _validate(fee: Fee, home: Home, data: Baselines) -> None:
    if fee.amount is None or not fee.amount > 0:
        raise ValueError("Enter the monthly fee (a dollar amount above zero).")
    if not fee.covers_anything:
        raise ValueError("Pick at least one thing the fee covers (electricity, cooking gas, heat or hot water).")
    for name, fuel in (("Heat", fee.heat_fuel), ("Hot water", fee.water_fuel)):
        if fuel not in FUELS:
            raise ValueError(f"{name} fuel must be 'gas' or 'electric', not {fuel!r}.")
    if fee.bedrooms is not None and (not isinstance(fee.bedrooms, int) or fee.bedrooms < 0):
        raise ValueError("Bedrooms must be a whole number: 0 for a studio, up to 3 for three or more.")
    if home.sqft is not None and home.sqft <= 0:
        raise ValueError("Floor area must be above zero. Leave it blank if you don't know it.")
    if home.people is not None and home.people < 1:
        raise ValueError("People at home must be at least 1.")
    data._type(home.housing_type)
    data._borough(home.borough)
    for key in ("fee_spread_p25", "fee_spread_p75"):
        if key not in data.constants:
            raise ValueError(f"The baselines database has no '{key}'. Rebuild it with build/build_database.py.")


# --------------------------------------------------------------------------- main entry point
def check_fee(fee: Fee, home: Home, data: Baselines | None = None) -> FeeCheck:
    """Compare a flat monthly energy fee with a similar NYC home. Raises ValueError for unusable input."""
    data = data or Baselines.load()
    _validate(fee, home, data)

    # Floor area: the tenant's own if known, else typical for the bedroom count, else typical for the type.
    sqft_given = bool(home.sqft)
    sqft = home.sqft if sqft_given else None
    if sqft is None and fee.bedrooms is not None:
        sqft = data.bedroom_sqft.get(min(fee.bedrooms, max(data.bedroom_sqft, default=0)))

    shape = dict(sqft=sqft, people=home.people)
    electric = data.annual_use(home.housing_type, ELECTRIC, space_heat=fee.heat_fuel == "electric",
                               water_heat=fee.water_fuel == "electric",
                               air_conditioning=fee.air_conditioning, **shape)
    gas = data.annual_use(home.housing_type, GAS, space_heat=fee.heat_fuel == "gas",
                          water_heat=fee.water_fuel == "gas", cooking=True, **shape)

    # Which end uses the fee pays for, in display order.
    e_keys: list[str] = []
    g_keys: list[str] = []
    if fee.electricity:
        e_keys += ["fridge", "other"] + (["cool"] if fee.air_conditioning else [])
    if fee.heat:
        (e_keys if fee.heat_fuel == "electric" else g_keys).append("heat")
    if fee.hot_water:
        (e_keys if fee.water_fuel == "electric" else g_keys).append("water")
    if fee.cooking_gas:
        g_keys.append("other")

    # A flat fee is the same every month, so compare it with the yearly average month.
    e_parts = {k: electric[k] / 12 for k in e_keys if k in electric}
    g_parts = {k: gas[k] / 12 for k in g_keys if k in gas}
    kwh, therms = sum(e_parts.values()), sum(g_parts.values())

    ue = data.utility_for(ELECTRIC, home.borough)
    ug = data.utility_for(GAS, home.borough, fee.gas_company)
    e_fixed = ue.fixed_charge if e_keys else 0.0
    g_fixed = ug.fixed_charge if g_keys else 0.0
    gas_cost = g_fixed + ug.price_per_unit * therms
    typical = e_fixed + ue.price_per_unit * kwh + gas_cost
    low = e_fixed + ue.price_per_unit * kwh * data.constants["fee_spread_p25"] + gas_cost
    high = e_fixed + ue.price_per_unit * kwh * data.constants["fee_spread_p75"] + gas_cost

    return FeeCheck(
        fee=fee.amount, kwh=kwh, therms=therms, electric_parts=e_parts, gas_parts=g_parts,
        electric_utility=ue, gas_utility=ug, electric_fixed=e_fixed, gas_fixed=g_fixed,
        typical=typical, low=low, high=high, has_range=kwh > 0, sqft=sqft, sqft_given=sqft_given,
        peer_description=describe_fee_peer(data, fee, home, sqft, sqft_given))
