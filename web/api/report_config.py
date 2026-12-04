"""Vercel Python function: GET /api/report-config. Is the paid report on sale, and for how much?"""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nyc_bill_check.vercel_http import respond  # noqa: E402
from nyc_bill_check.web import report_config_response  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        respond(self, report_config_response, cache="public, max-age=0, s-maxage=300")

    def log_message(self, format: str, *args) -> None:
        return
