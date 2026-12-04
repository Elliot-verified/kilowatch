"""Stripe Checkout for the paid fee report. Standard library only.

How the paywall works
---------------------
1. The page asks ``/api/checkout`` to start a purchase. This module creates a Stripe Checkout
   Session whose metadata carries the fee-check inputs, and returns Stripe's hosted payment page.
   Card details are entered on Stripe's site and never reach this code.
2. After payment Stripe sends the buyer to ``/report.html?session_id=...``.
3. The page asks ``/api/report`` for the report. This module fetches that session from Stripe and
   returns the stored inputs only if Stripe says it was paid. The report is built from those inputs,
   so there is no way to get a report without a paid session.

Configuration (environment variables)
-------------------------------------
STRIPE_SECRET_KEY     the account's secret key (``sk_test_...`` for test mode, ``sk_live_...`` for real charges)
REPORT_PRICE_CENTS    the report's price in the smallest currency unit, for example 500 for $5.00
REPORT_CURRENCY       optional, default ``usd``
SITE_URL              optional; the site's public address. Default: taken from the request.

Without both of the first two, payments are off and the page hides the report offer.
"""
from __future__ import annotations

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
MIN_PRICE_CENTS, MAX_PRICE_CENTS = 50, 100_000      # Stripe's card minimum; a sanity ceiling


class PaymentError(Exception):
    """Stripe could not be reached or refused the request."""


@dataclass(frozen=True)
class PaymentConfig:
    secret_key: str
    price_cents: int
    currency: str = "usd"
    site_url: str | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "PaymentConfig | None":
        """The payment settings, or None when payments are not switched on."""
        env = os.environ if env is None else env
        key = (env.get("STRIPE_SECRET_KEY") or "").strip()
        raw_price = (env.get("REPORT_PRICE_CENTS") or "").strip()
        if not key.startswith(("sk_test_", "sk_live_", "rk_test_", "rk_live_")) or not raw_price.isdigit():
            return None
        price = int(raw_price)
        if not MIN_PRICE_CENTS <= price <= MAX_PRICE_CENTS:
            return None
        currency = (env.get("REPORT_CURRENCY") or "usd").strip().lower()
        if not re.fullmatch(r"[a-z]{3}", currency):
            return None
        return cls(key, price, currency, (env.get("SITE_URL") or "").strip().rstrip("/") or None)

    @property
    def test_mode(self) -> bool:
        return "_test_" in self.secret_key[:9]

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
    """Start a purchase of the report for one set of fee-check inputs. Returns Stripe's payment page URL."""
    if len(inputs_query) > 500:                      # Stripe's limit for one metadata value
        raise ValueError("These inputs are too long to check out.")
    base = config.site_url or origin.rstrip("/")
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
    malformed, unknown, or not a Kilowatch report purchase.
    """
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
