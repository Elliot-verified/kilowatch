"""Command-line bill check and flat-fee check.

Examples
--------
  python -m nyc_bill_check electric --month 7 --amount 238.50 --usage 620 --home apt5 --borough manhattan --ac
  python -m nyc_bill_check gas --month 1 --amount 310 --usage 140 --home sfa --borough brooklyn --heat --hot-water --cooking
  python -m nyc_bill_check fee --amount 155 --electricity --ac --bedrooms 1 --people 2 --borough manhattan
"""
import argparse
import json
import sys

from .engine import Baselines, Bill, Home, compare_bill, DEFAULT_DB
from .fee import FUELS, Fee, check_fee

HOME_TYPES = {"apt5": "apartment, building with 5+ units", "apt24": "apartment, building with 2-4 units",
              "sfa": "townhouse or rowhouse", "sfd": "detached house"}
BOROUGHS = ["manhattan", "bronx", "brooklyn", "queens", "staten"]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m nyc_bill_check",
                                description="Compare an NYC electric or gas bill with a similar home.")
    p.add_argument("kind", choices=["electric", "gas"], help="which bill")
    p.add_argument("--month", type=int, required=True, help="billing month, 1-12")
    p.add_argument("--amount", type=float, required=True, help="bill total in dollars")
    p.add_argument("--usage", type=float, help="kWh or therms from the bill (optional)")
    p.add_argument("--home", choices=HOME_TYPES, default="apt5", help="type of home (default apt5)")
    p.add_argument("--borough", choices=BOROUGHS, default="manhattan")
    p.add_argument("--sqft", type=float, help="floor area (default: typical for the home type)")
    p.add_argument("--people", type=int, help="people in the household")
    p.add_argument("--heat", action="store_true", help="bill pays for space heat (electric: electric is the main heat)")
    p.add_argument("--hot-water", action="store_true", help="bill pays for the water heater")
    p.add_argument("--ac", action="store_true", help="electric: home has air conditioning")
    p.add_argument("--cooking", action="store_true", help="gas: gas stove or dryer")
    p.add_argument("--gas-company", choices=["coned", "ngrid"], help="override the borough's usual gas company")
    p.add_argument("--fixed", type=float, help="override the monthly fixed charge ($)")
    p.add_argument("--rate", type=float, help="override the price per kWh or therm ($)")
    p.add_argument("--db", default=str(DEFAULT_DB), help="path to the baselines database")
    return p


def build_fee_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m nyc_bill_check fee",
                                description="Compare a flat monthly energy fee with a similar NYC home.")
    p.add_argument("--amount", type=float, required=True, help="the flat fee in dollars per month")
    p.add_argument("--month", type=int, help="1-12 to compare with that month; leave out for the yearly average")
    p.add_argument("--electricity", action="store_true", help="the fee covers electricity")
    p.add_argument("--cooking-gas", action="store_true", help="the fee covers cooking gas")
    p.add_argument("--heat", action="store_true", help="the fee covers heat")
    p.add_argument("--hot-water", action="store_true", help="the fee covers hot water")
    p.add_argument("--heat-fuel", choices=FUELS, default="gas", help="fuel for heat (default gas)")
    p.add_argument("--water-fuel", choices=FUELS, default="gas", help="fuel for hot water (default gas)")
    p.add_argument("--ac", action="store_true", help="the home uses air conditioning")
    p.add_argument("--home", choices=HOME_TYPES, default="apt5", help="type of home (default apt5)")
    p.add_argument("--borough", choices=BOROUGHS, default="manhattan")
    p.add_argument("--bedrooms", type=int, help="0 for a studio, up to 3 for three or more; sets a typical floor area")
    p.add_argument("--sqft", type=float, help="floor area, if known")
    p.add_argument("--people", type=int, help="people in the household")
    p.add_argument("--gas-company", choices=["coned", "ngrid"], help="override the borough's usual gas company")
    p.add_argument("--db", default=str(DEFAULT_DB), help="path to the baselines database")
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    return p


def fee_main(argv) -> int:
    a = build_fee_parser().parse_args(argv)
    fee = Fee(amount=a.amount, electricity=a.electricity, cooking_gas=a.cooking_gas, heat=a.heat,
              hot_water=a.hot_water, heat_fuel=a.heat_fuel, water_fuel=a.water_fuel, air_conditioning=a.ac,
              bedrooms=a.bedrooms, gas_company=a.gas_company, month=a.month)
    home = Home(housing_type=a.home, borough=a.borough, sqft=a.sqft, people=a.people)
    try:
        result = check_fee(fee, home, Baselines.load(a.db))
    except ValueError as e:
        print(f"Can't check this fee: {e}", file=sys.stderr)
        return 2
    print(json.dumps(result.to_dict(), indent=2) if a.json else result.summary())
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] == "fee":
        return fee_main(argv[1:])
    a = build_parser().parse_args(argv)
    bill = Bill(kind=a.kind, month=a.month, amount=a.amount, usage=a.usage, space_heat=a.heat,
                water_heat=a.hot_water, air_conditioning=a.ac, cooking=a.cooking,
                gas_company=a.gas_company, fixed_charge=a.fixed, price_per_unit=a.rate)
    home = Home(housing_type=a.home, borough=a.borough, sqft=a.sqft, people=a.people)
    try:
        result = compare_bill(bill, home, Baselines.load(a.db))
    except ValueError as e:
        print(f"Can't compare this bill: {e}", file=sys.stderr)
        return 2
    print(result.summary())
    print()
    print(f"{'Month':<10}{'Similar-home ' + result.unit:>22}{'Similar-home bill':>20}")
    for m in result.months:
        mark = "  <- your bill: ${:,.2f}".format(result.amount) if m.month == result.month else ""
        print(f"{m.name:<10}{m.usage:>22,.1f}{m.bill:>20,.2f}{mark}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
