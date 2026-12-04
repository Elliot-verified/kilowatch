"""Vercel Python function: POST /api/checkout with JSON {"query": "<fee-check inputs>"}.

Starts a Stripe Checkout purchase of the report for those inputs and returns Stripe's payment
page URL. Card details are entered on Stripe's site; they never reach this function.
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
