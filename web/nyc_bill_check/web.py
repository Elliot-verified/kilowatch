"""HTTP request handling, kept free of any web framework.

Each ``*_response`` function turns request data into a status code and a JSON-ready dict. The
Vercel functions in ``api/``, the local dev server (``dev_server.py``) and the tests all call
them, so they cannot drift apart.

Fee-check inputs (query parameters)
-----------------------------------
fee            monthly fee in dollars (required)
month          1-12 to compare with that month; leave out (or 0) for the yearly average month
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
from urllib.parse import parse_qs, urlencode

from . import __version__
from .engine import Baselines, Home
from .fee import VERDICT_TITLES, Fee, check_fee
from .payments import PaymentConfig, PaymentError, create_checkout, paid_inputs
from .report import build_report, sample_view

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
        value = float(raw)
    except ValueError:
        raise ValueError(f"'{name}' must be a number.") from None
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"'{name}' must be a number.")
    if kind is int:
        if value != int(value):
            raise ValueError(f"'{name}' must be a whole number.")
        return int(value)
    return value


def parse_inputs(params: Mapping[str, str]) -> tuple[Fee, Home]:
    """Query parameters to engine inputs. Raises ValueError with a plain-English message."""
    month = _number(params, "month", int)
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
        month=month or None,                      # 0 means the whole year
    )
    home = Home(
        housing_type=str(params.get("type", "apt5")).strip().lower() or "apt5",
        borough=str(params.get("borough", "manhattan")).strip().lower() or "manhattan",
        sqft=_number(params, "sqft"),
        people=_number(params, "people", int),
    )
    return fee, home


def canonical_query(fee: Fee, home: Home) -> str:
    """The inputs as one query string, in a fixed order. Stored on a purchase so the paid report
    is built from exactly what was checked out."""
    q: dict[str, str] = {
        "fee": repr(float(fee.amount)),
        "electricity": str(int(fee.electricity)), "cooking_gas": str(int(fee.cooking_gas)),
        "heat": str(int(fee.heat)), "hot_water": str(int(fee.hot_water)),
        "heat_fuel": fee.heat_fuel, "water_fuel": fee.water_fuel,
        "borough": home.borough, "type": home.housing_type, "ac": str(int(fee.air_conditioning)),
    }
    if fee.month:
        q["month"] = str(fee.month)
    if fee.bedrooms is not None:
        q["bedrooms"] = str(fee.bedrooms)
    if home.sqft:
        q["sqft"] = repr(float(home.sqft))
    if home.people:
        q["people"] = str(home.people)
    if fee.gas_company:
        q["gas_company"] = fee.gas_company
    return urlencode(q)


def query_to_params(query: str) -> dict[str, str]:
    return {k: v[-1] for k, v in parse_qs(query or "", keep_blank_values=True).items()}


# --------------------------------------------------------------------------- free fee check
def fee_check_response(params: Mapping[str, str], data: Baselines | None = None) -> tuple[int, dict]:
    """Run the fee check for a set of query parameters. Returns (HTTP status, JSON-ready body)."""
    try:
        fee, home = parse_inputs(params)
        check = check_fee(fee, home, data or _baselines())
    except ValueError as error:
        return 400, {"ok": False, "error": str(error)}
    return 200, {
        "ok": True,
        "engine": f"nyc-bill-check {__version__}",
        "result": check.to_dict(),
        "verdictTitle": VERDICT_TITLES[check.verdict],
        "monthName": check.month_name,
        "peer": check.peer_description,
        "sqft": check.sqft,
        "totalLabel": check.total_label,
        "lines": [{"label": row.label, "quantity": row.quantity, "unit": row.unit, "cost": row.cost}
                  for row in check.lines],
    }


# --------------------------------------------------------------------------- sample report
#: The example home the page opens with. The sample is always for these inputs.
SAMPLE_QUERY = "fee=155&electricity=1&borough=manhattan&type=apt5&bedrooms=1&people=2&ac=1"


def sample_report_response(data: Baselines | None = None) -> tuple[int, dict]:
    """The free sample: a report for the fixed example home, with part of it withheld.

    It takes no inputs on purpose: the sample shows what a report contains without being a way
    to get one's own report without paying. ``sample_view`` removes the sections the page blurs.
    """
    fee, home = parse_inputs(query_to_params(SAMPLE_QUERY))
    return 200, {"ok": True, "sample": True, "report": sample_view(build_report(fee, home, data or _baselines()))}


# --------------------------------------------------------------------------- paid report
NOT_ON = (503, {"ok": False, "error": "Report purchases are not switched on."})


def report_config_response(env: Mapping[str, str] | None = None) -> tuple[int, dict]:
    """Whether the paid report is on sale, for how much, and whether checkout is the demo one.
    The page hides the buy button when it is not on sale."""
    config = PaymentConfig.from_env(env)
    if config is None:
        return 200, {"enabled": False}
    return 200, {"enabled": True, "price": config.price_text, "testMode": config.test_mode, "demo": config.demo}


def checkout_response(params: Mapping[str, str], origin: str, env: Mapping[str, str] | None = None,
                      http=None, data: Baselines | None = None) -> tuple[int, dict]:
    """Start a purchase of the report for these inputs. Returns the payment page URL: Stripe's, or
    the demo checkout page when no Stripe key is set."""
    config = PaymentConfig.from_env(env)
    if config is None:
        return NOT_ON
    try:
        fee, home = parse_inputs(params)
        check_fee(fee, home, data or _baselines())          # refuse to sell a report for unusable input
        url = create_checkout(config, canonical_query(fee, home), origin, http)
    except ValueError as error:
        return 400, {"ok": False, "error": str(error)}
    except PaymentError:
        return 502, {"ok": False, "error": "Could not start checkout. Please try again in a moment."}
    return 200, {"ok": True, "url": url, "demo": config.demo}


def report_response(params: Mapping[str, str], env: Mapping[str, str] | None = None, http=None,
                    data: Baselines | None = None) -> tuple[int, dict]:
    """The report for a paid checkout session. 402 when the session has not been paid for.
    In demo mode the session is a demo one and nothing was paid; the response says so."""
    config = PaymentConfig.from_env(env)
    if config is None:
        return NOT_ON
    try:
        inputs = paid_inputs(config, str(params.get("session_id", "")).strip(), http)
        if inputs is None:
            return 402, {"ok": False, "paid": False, "error": "This report has not been paid for."}
        fee, home = parse_inputs(query_to_params(inputs))
        report = build_report(fee, home, data or _baselines())
    except ValueError as error:
        return 400, {"ok": False, "error": str(error)}
    except PaymentError:
        return 502, {"ok": False, "error": "Could not confirm the purchase. Please try again in a moment."}
    return 200, {"ok": True, "paid": True, "testMode": config.test_mode, "demo": config.demo, "report": report}
