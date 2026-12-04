"""Vercel Python function: GET /api/report?session_id=cs_...

Returns the fee report for a Stripe Checkout session, only if Stripe confirms it was paid.
In demo mode (no Stripe key) it takes a demo session id (demo_...) instead and nothing was paid.
"""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nyc_bill_check.vercel_http import query_params, respond  # noqa: E402
from nyc_bill_check.web import report_response  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        respond(self, lambda: report_response(query_params(self)))

    def log_message(self, format: str, *args) -> None:
        return
