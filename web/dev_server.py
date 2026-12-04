"""Local development server: the static site in public/ plus the API functions in api/.

    python dev_server.py                       # http://localhost:4173
    python dev_server.py 8000
    python dev_server.py --fake-payments       # exercise the Stripe code path without a Stripe account

Production runs on Vercel (public/ as static files, api/*.py as functions). This server runs the
same function handlers, so what works here works there.

With no Stripe key set, here or in production, the report is sold through the demo checkout
(``public/pay.html``), which takes no payment. Nothing extra is needed to try it.

Two things exist only here, never in production:

- ``--fake-payments`` swaps Stripe for an in-memory stand-in, to exercise the real Stripe code path
  (unpaid sessions are refused, paid ones release the report). "Checkout" is a local address that
  marks the purchase paid and sends you to the report. No money, no Stripe account, no network.
- ``/api/follow-up`` is answered by a stub that keeps submissions in memory. In production that path
  is forwarded to the Kilowatch backend, which stores them.
"""
from __future__ import annotations

import importlib.util
import os
import re
import secrets
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from nyc_bill_check import payments  # noqa: E402
from nyc_bill_check.vercel_http import json_body, respond, send_json  # noqa: E402

ROUTES = {"/api/fee-check": "fee_check", "/api/fee_check": "fee_check", "/api/checkout": "checkout",
          "/api/report": "report", "/api/report-config": "report_config", "/api/report_config": "report_config",
          "/api/sample-report": "sample_report", "/api/sample_report": "sample_report"}


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"api_{name}", ROOT / "api" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


FUNCTIONS = {name: _load(name) for name in set(ROUTES.values())}
FOLLOW_UPS: list[dict] = []          # the dev stub's memory


class FakeStripe:
    """Just enough of Stripe Checkout to exercise the paywall locally."""

    def __init__(self) -> None:
        self.sessions: dict[str, dict] = {}

    def http(self, method: str, url: str, secret_key: str, form=None) -> tuple[int, dict]:
        if method == "POST" and url.endswith("/checkout/sessions"):
            session_id = "cs_test_" + secrets.token_hex(12)
            success = form["success_url"]
            base = "{0.scheme}://{0.netloc}".format(urlparse(success))
            self.sessions[session_id] = {
                "id": session_id, "payment_status": "unpaid", "status": "open",
                "amount_total": int(form["line_items[0][price_data][unit_amount]"]),
                "currency": form["line_items[0][price_data][currency]"],
                "metadata": {k[9:-1]: v for k, v in form.items() if k.startswith("metadata[")},
                "success_url": success.replace("{CHECKOUT_SESSION_ID}", session_id),
            }
            return 200, {"id": session_id, "url": f"{base}/dev-pay?session={session_id}"}
        found = re.search(r"/checkout/sessions/(cs_[A-Za-z0-9_]+)$", url)
        if method == "GET" and found:
            session = self.sessions.get(found.group(1))
            return (200, session) if session else (404, {"error": {"message": "No such checkout session"}})
        return 400, {"error": {"message": "Not supported by the local stand-in"}}

    def pay(self, session_id: str) -> str | None:
        session = self.sessions.get(session_id)
        if not session:
            return None
        session.update(payment_status="paid", status="complete")
        return session["success_url"]


FAKE: FakeStripe | None = None


def enable_fake_payments(price_cents: str = "500") -> FakeStripe:
    global FAKE
    FAKE = FakeStripe()
    os.environ["STRIPE_SECRET_KEY"] = "sk_test_local_stand_in_not_a_real_key"
    os.environ.setdefault("REPORT_PRICE_CENTS", price_cents)
    payments._http = FAKE.http
    return FAKE


def _follow_up(handler) -> tuple[int, dict]:
    body = json_body(handler)
    email = str(body.get("email", "")).strip()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]{2,}", email) or len(email) > 254:
        return 400, {"ok": False, "error": "Enter a valid email address."}
    if body.get("consent") is not True:
        return 400, {"ok": False, "error": "Tick the box to agree to be emailed."}
    FOLLOW_UPS.append(body)
    return 200, {"ok": True}


class Handler(SimpleHTTPRequestHandler):
    def _api(self, method: str) -> bool:
        path = urlparse(self.path).path
        if path in ROUTES:
            function = getattr(FUNCTIONS[ROUTES[path]].handler, method, None)
            if function is None:
                send_json(self, 405, {"ok": False, "error": "Method not allowed."})
            else:
                function(self)
            return True
        if path == "/api/follow-up":
            if method == "do_POST":
                respond(self, lambda: _follow_up(self))
            else:
                send_json(self, 405, {"ok": False, "error": "Method not allowed."})
            return True
        if path == "/dev-pay" and FAKE is not None and method == "do_GET":
            target = FAKE.pay(parse_qs(urlparse(self.path).query).get("session", [""])[-1])
            if target is None:
                send_json(self, 404, {"ok": False, "error": "Unknown stand-in session."})
            else:
                self.send_response(302)
                self.send_header("Location", target)
                self.end_headers()
            return True
        return False

    def do_GET(self):  # noqa: N802
        if not self._api("do_GET"):
            super().do_GET()

    def do_POST(self):  # noqa: N802
        if not self._api("do_POST"):
            send_json(self, 404, {"ok": False, "error": "Not found."})

    def log_message(self, format: str, *args) -> None:
        return


def make_server(port: int = 4173) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(ROOT / "public")))


def main(argv: list[str]) -> None:
    fake = "--fake-payments" in argv or os.environ.get("KILOWATCH_FAKE_PAYMENTS") == "1"
    ports = [a for a in argv if a.isdigit()]
    port = int(ports[0]) if ports else 4173
    if fake:
        enable_fake_payments()
    server = make_server(port)
    print(f"Kilowatch Fee Check on http://localhost:{port}" + ("  (stand-in payments: no real charges)" if fake else ""))
    server.serve_forever()


if __name__ == "__main__":
    main(sys.argv[1:])
