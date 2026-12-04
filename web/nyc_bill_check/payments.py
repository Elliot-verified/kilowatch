"""Checkout for the paid fee report: Stripe Checkout, or a demo checkout that takes no money.
Standard library only.

How the Stripe paywall works
----------------------------
1. The page asks ``/api/checkout`` to start a purchase. This module creates a Stripe Checkout
   Session whose metadata carries the fee-check inputs, and returns Stripe's hosted payment page.
   Card details are entered on Stripe's site and never reach this code.
2. After payment Stripe sends the buyer to ``/report.html?session_id=...``.
3. The page asks ``/api/report`` for the report. This module fetches that session from Stripe and
   returns the stored inputs only if Stripe says it was paid. The report is built from those inputs,
   so there is no way to get a report without a paid session.

The demo checkout
-----------------
With no Stripe key set, the report is sold through a demo checkout instead, so the whole flow can
be shown without a Stripe account. ``/api/checkout`` returns ``/pay.html?session_id=demo_...``, a
page on this site with a prefilled, read-only test card and a Pay button. It takes no payment and
collects nothing. The "session" is just the fee-check inputs, encoded; ``/api/report`` decodes them
and builds the report. This is a stand-in for a paywall, not a paywall: anyone who knows how the
link is made can open a report for free. Setting a Stripe key switches the demo off, and demo links
stop working.

Configuration (environment variables)
-------------------------------------
STRIPE_SECRET_KEY     the account's secret key (``sk_test_...`` for test mode, ``sk_live_...`` for real
                      charges). Leave unset for the demo checkout.
REPORT_PRICE_CENTS    optional; the report's price in the smallest currency unit. Default 2500 ($25.00).
REPORT_CURRENCY       optional, default ``usd``
REPORT_DEMO           optional; set to ``0`` to switch the demo checkout off, so that with no Stripe
                      key the report is simply not on sale.
SITE_URL              optional; the site's public address. Default: taken from the request.

A Stripe key that is set but malformed, or a price or currency that is not valid, switches the
report offer off altogether rather than falling back to the demo.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Mapping

STRIPE_API = "https://api.stripe.com/v1"
PRODUCT_TAG = "kilowatch_fee_report"
PRODUCT_NAME = "Kilowatch energy fee report"
SESSION_ID = re.compile(r"^cs_(test|live)_[A-Za-z0-9]{8,200}$")
DEMO_PREFIX = "demo_"
DEMO_SESSION_ID = re.compile(r"^demo_[A-Za-z0-9_-]{4,700}$")
DEMO_PAGE = "/pay.html"
MIN_PRICE_CENTS, MAX_PRICE_CENTS = 50, 100_000      # Stripe's card minimum; a sanity ceiling
DEFAULT_PRICE_CENTS = 2_500                          # $25.00
MAX_INPUTS = 500                                     # Stripe's limit for one metadata value
_OFF = {"0", "false", "no", "off"}


class PaymentError(Exception):
    """Stripe could not be reached or refused the request."""


@dataclass(frozen=True)
class PaymentConfig:
    secret_key: str
    price_cents: int
    currency: str = "usd"
    site_url: str | None = None
    demo: bool = False                 # no Stripe key: the demo checkout, which takes no money

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "PaymentConfig | None":
        """The payment settings, or None when the report is not on sale."""
        env = os.environ if env is None else env
        key = (env.get("STRIPE_SECRET_KEY") or "").strip()
        raw_price = (env.get("REPORT_PRICE_CENTS") or "").strip() or str(DEFAULT_PRICE_CENTS)
        if not raw_price.isdigit() or not MIN_PRICE_CENTS <= int(raw_price) <= MAX_PRICE_CENTS:
            return None
        currency = (env.get("REPORT_CURRENCY") or "usd").strip().lower()
        if not re.fullmatch(r"[a-z]{3}", currency):
            return None
        site_url = (env.get("SITE_URL") or "").strip().rstrip("/") or None
        if not key:
            if (env.get("REPORT_DEMO") or "").strip().lower() in _OFF:
                return None
            return cls("", int(raw_price), currency, site_url, demo=True)
        if not key.startswith(("sk_test_", "sk_live_", "rk_test_", "rk_live_")):
            return None                # a wrong key must not quietly turn into free reports
        return cls(key, int(raw_price), currency, site_url)

    @property
    def test_mode(self) -> bool:
        return not self.demo and "_test_" in self.secret_key[:9]

    @property
    def price_text(self) -> str:
        amount = self.price_cents / 100
        text = f"{amount:,.0f}" if self.price_cents % 100 == 0 else f"{amount:,.2f}"
        return f"${text}" if self.currency == "usd" else f"{text} {self.currency.upper()}"


def _http(method: str, url: str, secret_key: str, form: Mapping[str, str] | None = None) -> tuple[int, dict]:
    """One request to Stripe's API. Returns (status, JSON body). Replaced by a fake in tests."""
    data = urllib.parse.urlencode(form).encode("utf-8") if form is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/x-www-form-urlencoded",
    })
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read().decode("utf-8"))
        except ValueError:
            return error.code, {}
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise PaymentError(f"Could not reach Stripe: {error}") from None


def create_checkout(config: PaymentConfig, inputs_query: str, origin: str, http=None) -> str:
    """Start a purchase of the report for one set of fee-check inputs. Returns the payment page URL:
    Stripe's, or this site's demo checkout when no Stripe key is set."""
    if len(inputs_query) > MAX_INPUTS:
        raise ValueError("These inputs are too long to check out.")
    base = config.site_url or origin.rstrip("/")
    if config.demo:
        return f"{base}{DEMO_PAGE}?session_id={demo_session_id(inputs_query)}"
    form = {
        "mode": "payment",
        "success_url": base + "/report.html?session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": base + "/",
        "line_items[0][quantity]": "1",
        "line_items[0][price_data][currency]": config.currency,
        "line_items[0][price_data][unit_amount]": str(config.price_cents),
        "line_items[0][price_data][product_data][name]": PRODUCT_NAME,
        "metadata[product]": PRODUCT_TAG,
        "metadata[inputs]": inputs_query,
    }
    status, body = (http or _http)("POST", f"{STRIPE_API}/checkout/sessions", config.secret_key, form)
    if status != 200 or not isinstance(body.get("url"), str):
        raise PaymentError(f"Stripe did not start a checkout (HTTP {status}).")
    return body["url"]


def paid_inputs(config: PaymentConfig, session_id: str, http=None) -> str | None:
    """The fee-check inputs stored on a checkout session, if and only if it was paid for.

    Returns None when the session exists but is unpaid. Raises ValueError for a session id that is
    malformed, unknown, or not a Kilowatch report purchase. In demo mode nothing is paid for: the
    inputs are read straight from the demo session id. Demo ids are refused once Stripe is on.
    """
    if config.demo:
        return demo_inputs(session_id)
    if not SESSION_ID.match(session_id or ""):
        raise ValueError("That report link is not valid.")
    status, body = (http or _http)("GET", f"{STRIPE_API}/checkout/sessions/{session_id}", config.secret_key)
    if status == 404:
        raise ValueError("That report link is not valid.")
    if status != 200:
        raise PaymentError(f"Stripe could not look up the purchase (HTTP {status}).")
    metadata = body.get("metadata") or {}
    if metadata.get("product") != PRODUCT_TAG or not metadata.get("inputs"):
        raise ValueError("That report link is not valid.")
    if body.get("payment_status") != "paid":
        return None
    return metadata["inputs"]


# --------------------------------------------------------------------------- the demo checkout
def demo_session_id(inputs_query: str) -> str:
    """The fee-check inputs as a demo session id. Encoded, not signed: the demo is not a real lock."""
    return DEMO_PREFIX + base64.urlsafe_b64encode(inputs_query.encode("utf-8")).decode("ascii").rstrip("=")


def demo_inputs(session_id: str) -> str:
    """The fee-check inputs inside a demo session id. Raises ValueError for anything else."""
    if not DEMO_SESSION_ID.match(session_id or ""):
        raise ValueError("That report link is not valid.")
    encoded = session_id[len(DEMO_PREFIX):]
    try:
        inputs = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise ValueError("That report link is not valid.") from None
    if not inputs or len(inputs) > MAX_INPUTS:
        raise ValueError("That report link is not valid.")
    return inputs
