"""Vercel Python function: GET /api/sample-report.

A report for a fixed example home, free to view, with part of it withheld (the page blurs
those sections). It ignores any query string, so it cannot be used to get a report for
someone's own inputs without paying.
"""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nyc_bill_check.vercel_http import respond  # noqa: E402
from nyc_bill_check.web import sample_report_response  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        respond(self, sample_report_response, cache="public, max-age=0, s-maxage=3600")

    def log_message(self, format: str, *args) -> None:
        return
