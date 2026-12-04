"""Vercel Python function: POST /api/checkout with JSON {"query": "<fee-check inputs>"}.

Starts a purchase of the report for those inputs and returns the payment page URL. With a Stripe
key set that is Stripe's hosted page: card details are entered on Stripe's site and never reach
this function. With no key it is this site's demo checkout (/pay.html), which takes no payment.
"""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nyc_bill_check.vercel_http import json_body, origin, respond  # noqa: E402
from nyc_bill_check.web import checkout_response, query_to_params  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        respond(self, lambda: checkout_response(query_to_params(str(json_body(self).get("query", ""))), origin(self)))

    def log_message(self, format: str, *args) -> None:
        return
