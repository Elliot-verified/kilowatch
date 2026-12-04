"""HTTP request handling for the fee check, kept free of any web framework.

``fee_check_response`` turns query parameters into a status code and a JSON-ready dict. The
Vercel function (``api/fee_check.py``), the local dev server (``dev_server.py``) and the tests
all call it, so they cannot drift apart.

Query parameters
----------------
fee            monthly fee in dollars (required)
electricity    1 or 0: the fee covers electricity            (default 1)
cooking_gas    1 or 0: the fee covers cooking gas            (default 0)
heat           1 or 0: the fee covers heat                   (default 0)
hot_water      1 or 0: the fee covers hot water              (default 0)
heat_fuel      gas or electric                               (default gas)
water_fuel     gas or electric                               (default gas)
borough        manhattan, bronx, brooklyn, queens or staten  (default manhattan)
type           apt5, apt24, sfa or sfd                       (default apt5)
bedrooms       0 (studio) to 3 (three or more); optional
sqft           floor area; optional, overrides the bedroom-count size
people         household size; optional
ac             1 or 0: the home uses air conditioning        (default 1)
gas_company    coned or ngrid; optional, overrides the borough's usual gas company
"""
from __future__ import annotations

from functools import lru_cache
from typing import Mapping

from . import __version__
from .engine import Baselines, Home
from .fee import VERDICT_TITLES, Fee, check_fee

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off", ""}


@lru_cache(maxsize=1)
def _baselines() -> Baselines:
    return Baselines.load()


def _flag(params: Mapping[str, str], name: str, default: bool) -> bool:
    if name not in params:
        return default
    value = str(params[name]).strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise ValueError(f"'{name}' must be 1 or 0.")


def _number(params: Mapping[str, str], name: str, kind=float, required=False):
    raw = str(params.get(name, "")).strip()
    if not raw:
        if required:
            raise ValueError(f"'{name}' is required.")
        return None
    try:
        value = kind(float(raw)) if kind is int else float(raw)
    except ValueError:
        raise ValueError(f"'{name}' must be a number.") from None
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"'{name}' must be a number.")
    return value


def fee_check_response(params: Mapping[str, str], data: Baselines | None = None) -> tuple[int, dict]:
    """Run the fee check for a set of query parameters. Returns (HTTP status, JSON-ready body)."""
    try:
        fee = Fee(
            amount=_number(params, "fee", required=True),
            electricity=_flag(params, "electricity", True),
            cooking_gas=_flag(params, "cooking_gas", False),
            heat=_flag(params, "heat", False),
            hot_water=_flag(params, "hot_water", False),
            heat_fuel=str(params.get("heat_fuel", "gas")).strip().lower() or "gas",
            water_fuel=str(params.get("water_fuel", "gas")).strip().lower() or "gas",
            air_conditioning=_flag(params, "ac", True),
            bedrooms=_number(params, "bedrooms", int),
            gas_company=(str(params.get("gas_company", "")).strip().lower() or None),
        )
        home = Home(
            housing_type=str(params.get("type", "apt5")).strip().lower() or "apt5",
            borough=str(params.get("borough", "manhattan")).strip().lower() or "manhattan",
            sqft=_number(params, "sqft"),
            people=_number(params, "people", int),
        )
        check = check_fee(fee, home, data or _baselines())
    except ValueError as error:
        return 400, {"ok": False, "error": str(error)}
    return 200, {
        "ok": True,
        "engine": f"nyc-bill-check {__version__}",
        "result": check.to_dict(),
        "verdictTitle": VERDICT_TITLES[check.verdict],
        "peer": check.peer_description,
        "sqft": check.sqft,
        "lines": [{"label": row.label, "quantity": row.quantity, "unit": row.unit, "cost": row.cost}
                  for row in check.lines],
    }
