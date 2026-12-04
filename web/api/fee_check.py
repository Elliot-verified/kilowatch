"""Vercel Python function: GET /api/fee-check (rewritten to /api/fee_check in vercel.json).

All the work happens in nyc_bill_check.web.fee_check_response; this file only speaks HTTP.
Answers depend only on the query string, so they are cached at the edge for a day. A new
deployment clears that cache.
"""
import json
import sys
import traceback
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nyc_bill_check.web import fee_check_response  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "public, max-age=0, s-maxage=86400" if status == 200 else "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 (http.server naming)
        query = parse_qs(urlparse(self.path).query, keep_blank_values=True)
        try:
            status, payload = fee_check_response({k: v[-1] for k, v in query.items()})
        except Exception:  # an engine bug should be a clean 500, not a stack trace in the response
            traceback.print_exc()  # goes to the function's logs
            status, payload = 500, {"ok": False, "error": "The engine could not run this check."}
        self._send(status, payload)

    do_HEAD = do_GET

    def log_message(self, format: str, *args) -> None:  # keep function logs quiet
        return
