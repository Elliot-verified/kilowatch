"""Vercel Python function: GET /api/fee-check (rewritten to /api/fee_check in vercel.json).

The free fee check. Answers depend only on the query string, so they are cached at the edge
for a day; a new deployment clears that cache.
"""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nyc_bill_check.vercel_http import query_params, respond  # noqa: E402
from nyc_bill_check.web import fee_check_response  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (http.server naming)
        respond(self, lambda: fee_check_response(query_params(self)),
                cache="public, max-age=0, s-maxage=86400", cors=True)

    do_HEAD = do_GET

    def log_message(self, format: str, *args) -> None:  # keep function logs quiet
        return
