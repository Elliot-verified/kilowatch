"""The Stripe paywall, tested against a stand-in for Stripe's API, and the demo checkout that
replaces it when no Stripe key is set. No network, no real keys."""
import json
import threading
import urllib.error
import urllib.request

import pytest

from nyc_bill_check import payments
from nyc_bill_check.payments import (PaymentConfig, PaymentError, create_checkout, demo_inputs,
                                     demo_session_id, paid_inputs)
from nyc_bill_check.web import checkout_response, report_config_response, report_response

ENV = {"STRIPE_SECRET_KEY": "sk_test_stand_in", "REPORT_PRICE_CENTS": "500"}
INPUTS = {"fee": "155", "bedrooms": "1", "people": "2"}


class StandIn:
    """Records what would be sent to Stripe and answers like Stripe does."""

    def __init__(self):
        self.sessions, self.calls = {}, []

    def __call__(self, method, url, secret_key, form=None):
        self.calls.append((method, url, secret_key, form))
        if method == "POST":
            sid = f"cs_test_{len(self.sessions):08d}abcdef"
            self.sessions[sid] = {"id": sid, "payment_status": "unpaid",
                                  "metadata": {k[9:-1]: v for k, v in form.items() if k.startswith("metadata[")}}
            return 200, {"id": sid, "url": f"https://checkout.stripe.test/pay/{sid}"}
        sid = url.rsplit("/", 1)[-1]
        return (200, self.sessions[sid]) if sid in self.sessions else (404, {"error": {"message": "No such session"}})

    def pay(self, sid):
        self.sessions[sid]["payment_status"] = "paid"


# ---- configuration ----
@pytest.mark.parametrize("env", [
    {"REPORT_DEMO": "0"}, {"REPORT_DEMO": "off", "REPORT_PRICE_CENTS": "500"},      # no key, demo switched off
    {"STRIPE_SECRET_KEY": "pk_test_publishable", "REPORT_PRICE_CENTS": "500"},      # not a secret key
    {"STRIPE_SECRET_KEY": "pk_test_publishable"},                                   # ... and no fall back to the demo
    {"STRIPE_SECRET_KEY": "sk_test_x", "REPORT_PRICE_CENTS": "free"},
    {"STRIPE_SECRET_KEY": "sk_test_x", "REPORT_PRICE_CENTS": "10"},                 # below Stripe's minimum
    {"STRIPE_SECRET_KEY": "sk_test_x", "REPORT_PRICE_CENTS": "500", "REPORT_CURRENCY": "dollars"},
    {"REPORT_PRICE_CENTS": "free"}, {"REPORT_CURRENCY": "dollars"},                 # bad settings switch the demo off too
])
def test_the_report_is_not_on_sale_when_misconfigured_or_switched_off(env):
    assert PaymentConfig.from_env(env) is None
    assert report_config_response(env) == (200, {"enabled": False})
    assert checkout_response(INPUTS, "https://site.test", env)[0] == 503
    assert report_response({"session_id": "cs_test_00000000abcdef"}, env)[0] == 503
    assert report_response({"session_id": demo_session_id("fee=155.0")}, env)[0] == 503


def test_config_and_price_text():
    assert report_config_response(ENV) == (200, {"enabled": True, "price": "$5", "testMode": True, "demo": False})
    # The price defaults to $25 when only the key is set.
    assert report_config_response({"STRIPE_SECRET_KEY": "sk_live_x"}) == (
        200, {"enabled": True, "price": "$25", "testMode": False, "demo": False})
    live = PaymentConfig.from_env({"STRIPE_SECRET_KEY": "sk_live_x", "REPORT_PRICE_CENTS": "499"})
    assert live.price_text == "$4.99" and not live.test_mode
    assert PaymentConfig.from_env({**ENV, "REPORT_CURRENCY": "EUR"}).price_text == "5 EUR"


# ---- checkout ----
def test_checkout_sends_the_right_request_to_stripe():
    stripe = StandIn()
    status, body = checkout_response({**INPUTS, "month": "7"}, "https://site.test/", ENV, stripe)
    assert status == 200 and body["url"].startswith("https://checkout.stripe.test/pay/cs_test_")
    method, url, key, form = stripe.calls[0]
    assert (method, url, key) == ("POST", "https://api.stripe.com/v1/checkout/sessions", "sk_test_stand_in")
    assert form["mode"] == "payment" and form["line_items[0][quantity]"] == "1"
    assert form["line_items[0][price_data][unit_amount]"] == "500"
    assert form["line_items[0][price_data][currency]"] == "usd"
    assert form["success_url"] == "https://site.test/report.html?session_id={CHECKOUT_SESSION_ID}"
    assert form["cancel_url"] == "https://site.test/"
    assert form["metadata[product]"] == "kilowatch_fee_report"
    assert "fee=155.0" in form["metadata[inputs]"] and "month=7" in form["metadata[inputs]"]
    assert len(form["metadata[inputs]"]) <= 500
    # Nothing personal and no card data is ever part of the request.
    assert not any(k.startswith(("customer", "payment_method")) for k in form)


def test_site_url_setting_overrides_the_request_origin():
    stripe = StandIn()
    checkout_response(INPUTS, "https://evil.test", {**ENV, "SITE_URL": "https://kilowatch.example/"}, stripe)
    assert stripe.calls[0][3]["cancel_url"] == "https://kilowatch.example/"


def test_checkout_refuses_unusable_inputs_before_contacting_stripe():
    stripe = StandIn()
    assert checkout_response({"fee": "0"}, "https://site.test", ENV, stripe)[0] == 400
    assert checkout_response({"fee": "100", "borough": "hoboken"}, "https://site.test", ENV, stripe)[0] == 400
    assert stripe.calls == []


def test_stripe_trouble_is_a_clean_error():
    def down(*args):
        raise PaymentError("unreachable")
    status, body = checkout_response(INPUTS, "https://site.test", ENV, down)
    assert status == 502 and "try again" in body["error"]
    assert checkout_response(INPUTS, "https://site.test", ENV, lambda *a: (401, {"error": {}}))[0] == 502


# ---- the paywall ----
def test_report_is_only_released_for_a_paid_session():
    stripe = StandIn()
    checkout_response({**INPUTS, "month": "7"}, "https://site.test", ENV, stripe)
    sid = next(iter(stripe.sessions))

    status, body = report_response({"session_id": sid}, ENV, stripe)
    assert status == 402 and body == {"ok": False, "paid": False, "error": "This report has not been paid for."}

    stripe.pay(sid)
    status, body = report_response({"session_id": sid}, ENV, stripe)
    assert status == 200 and body["paid"] and body["testMode"] and body["demo"] is False
    report = body["report"]
    assert report["fee"] == 155 and report["month"] == 7 and report["verdict"] == "below"
    assert len(report["months"]) == 12 and report["sources"]
    json.dumps(body)


@pytest.mark.parametrize("session_id", ["", "abc", "cs_test_", "cs_live_../../etc", "cs_test_00000000zzzzzz", "pi_123456789012"])
def test_invalid_or_unknown_sessions_get_no_report(session_id):
    stripe = StandIn()
    status, body = report_response({"session_id": session_id}, ENV, stripe)
    assert status == 400 and "not valid" in body["error"]
    # Malformed ids never reach Stripe.
    if not payments.SESSION_ID.match(session_id):
        assert stripe.calls == []


def test_a_paid_session_for_something_else_gets_no_report():
    stripe = StandIn()
    stripe.sessions["cs_test_someotherproduct"] = {"payment_status": "paid", "metadata": {"product": "t-shirt"}}
    assert report_response({"session_id": "cs_test_someotherproduct"}, ENV, stripe)[0] == 400
    stripe.sessions["cs_test_nometadataatall0"] = {"payment_status": "paid"}
    assert report_response({"session_id": "cs_test_nometadataatall0"}, ENV, stripe)[0] == 400


def test_library_functions_directly():
    stripe, config = StandIn(), PaymentConfig.from_env(ENV)
    url = create_checkout(config, "fee=155.0", "https://site.test", stripe)
    sid = url.rsplit("/", 1)[-1]
    assert paid_inputs(config, sid, stripe) is None
    stripe.pay(sid)
    assert paid_inputs(config, sid, stripe) == "fee=155.0"
    with pytest.raises(ValueError):
        create_checkout(config, "x" * 501, "https://site.test", stripe)
    with pytest.raises(PaymentError):
        paid_inputs(config, sid, lambda *a: (500, {}))


# ---- the demo checkout: what runs when no Stripe key is set ----
def test_demo_checkout_is_on_at_25_dollars_without_a_stripe_key():
    assert report_config_response({}) == (200, {"enabled": True, "price": "$25", "testMode": False, "demo": True})
    assert report_config_response({"REPORT_PRICE_CENTS": "1999"})[1]["price"] == "$19.99"
    config = PaymentConfig.from_env({})
    assert config.demo and config.secret_key == "" and config.price_cents == 2500 and not config.test_mode


def test_demo_checkout_never_contacts_stripe_and_opens_the_report():
    def stripe(*args):
        raise AssertionError("the demo must not call Stripe")
    status, body = checkout_response({**INPUTS, "month": "7"}, "https://site.test/", {}, stripe)
    assert status == 200 and body["demo"] is True
    page, session = body["url"].split("?session_id=")
    assert page == "https://site.test/pay.html" and payments.DEMO_SESSION_ID.match(session)
    assert "month=7" in demo_inputs(session)

    status, body = report_response({"session_id": session}, {}, stripe)
    assert status == 200 and body["paid"] and body["demo"] is True and body["testMode"] is False
    report = body["report"]
    assert report["fee"] == 155 and report["month"] == 7 and len(report["months"]) == 12
    assert "locked" not in report and report["rates"] and len(report["method"]) == 8      # the whole report
    json.dumps(body)


def test_demo_checkout_refuses_unusable_inputs():
    assert checkout_response({"fee": "0"}, "https://site.test", {})[0] == 400
    assert checkout_response({"fee": "100", "borough": "hoboken"}, "https://site.test", {})[0] == 400


@pytest.mark.parametrize("session_id", [
    "", "demo_", "demo_!!!!", "demo_" + "A" * 701, "cs_test_00000000abcdef",
    "demo_AAAA",                                   # decodes to bytes that are not text
    demo_session_id("fee=0"),                      # well formed, but not a usable fee check
    demo_session_id("borough=hoboken&fee=100"),
    demo_session_id("x" * 501),
])
def test_bad_demo_sessions_get_no_report(session_id):
    status, body = report_response({"session_id": session_id}, {})
    assert status == 400 and body["ok"] is False and "report" not in body


def test_demo_links_stop_working_once_stripe_is_on():
    stripe = StandIn()
    session = demo_session_id("fee=155.0&bedrooms=1")
    assert report_response({"session_id": session}, {}, stripe)[0] == 200
    status, body = report_response({"session_id": session}, ENV, stripe)
    assert status == 400 and "not valid" in body["error"] and stripe.calls == []
    # And with Stripe on, checkout goes to Stripe, not to the demo page.
    assert "pay.html" not in checkout_response(INPUTS, "https://site.test", ENV, stripe)[1]["url"]


def test_demo_session_ids_round_trip():
    for query in ["fee=155.0", "fee=99.5&borough=staten&type=sfd&month=12&sqft=1850.0&gas_company=ngrid"]:
        assert demo_inputs(demo_session_id(query)) == query
        assert "=" not in demo_session_id(query) and "+" not in demo_session_id(query)


def test_demo_flow_over_http(monkeypatch):
    import dev_server
    for name in ("STRIPE_SECRET_KEY", "REPORT_PRICE_CENTS", "REPORT_CURRENCY", "REPORT_DEMO", "SITE_URL"):
        monkeypatch.delenv(name, raising=False)
    server = dev_server.make_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        assert _get(f"{base}/api/report-config")[1] == {"enabled": True, "price": "$25", "testMode": False, "demo": True}
        request = urllib.request.Request(f"{base}/api/checkout", method="POST", headers={"Content-Type": "application/json"},
                                         data=json.dumps({"query": "fee=155&bedrooms=1&people=2"}).encode())
        with urllib.request.urlopen(request) as res:
            pay_url = json.loads(res.read())["url"]
        assert pay_url.startswith(f"{base}/pay.html?session_id=demo_")
        with urllib.request.urlopen(pay_url) as page:
            html = page.read().decode()
        # The demo page says what it is, and its card boxes cannot take a real card.
        assert "Demo checkout." in html and "No payment is taken" in html
        assert html.count("<input") == 3 and html.count(" readonly") == 3
        status, body, res = _get(f"{base}/api/report?session_id={pay_url.split('=', 1)[1]}")
        assert status == 200 and body["demo"] and body["report"]["verdict"] == "well_above"
        assert res.headers["Cache-Control"] == "no-store"
    finally:
        server.shutdown()


# ---- the whole flow over HTTP, through the real function handlers ----
@pytest.fixture()
def site(monkeypatch):
    import dev_server
    monkeypatch.setenv("REPORT_PRICE_CENTS", "500")
    monkeypatch.setattr(payments, "_http", payments._http)       # restored after the test
    monkeypatch.setenv("STRIPE_SECRET_KEY", "placeholder")
    fake = dev_server.enable_fake_payments()
    server = dev_server.make_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", fake
    server.shutdown()
    dev_server.FAKE = None


def _get(url):
    with urllib.request.urlopen(url) as res:
        return res.status, json.loads(res.read()), res


def test_purchase_flow_over_http(site):
    base, fake = site
    assert _get(f"{base}/api/report-config")[1] == {"enabled": True, "price": "$5", "testMode": True, "demo": False}

    request = urllib.request.Request(f"{base}/api/checkout", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"query": "fee=155&bedrooms=1&people=2"}).encode())
    with urllib.request.urlopen(request) as res:
        pay_url = json.loads(res.read())["url"]
    sid = pay_url.rsplit("=", 1)[-1]

    with pytest.raises(urllib.error.HTTPError) as unpaid:
        urllib.request.urlopen(f"{base}/api/report?session_id={sid}")
    assert unpaid.value.code == 402 and unpaid.value.headers["Cache-Control"] == "no-store"

    with urllib.request.urlopen(pay_url) as landed:                       # the stand-in "pays" and redirects
        assert landed.url == f"{base}/report.html?session_id={sid}"
        assert b"Energy fee report" in landed.read()

    status, body, res = _get(f"{base}/api/report?session_id={sid}")
    assert status == 200 and body["report"]["verdict"] == "well_above"
    assert res.headers["Cache-Control"] == "no-store"                     # paid content is never cached

    with pytest.raises(urllib.error.HTTPError) as bad:
        urllib.request.urlopen(urllib.request.Request(f"{base}/api/checkout", method="POST", data=b"not json",
                                                      headers={"Content-Type": "application/json"}))
    assert bad.value.code == 400


def test_follow_up_stub_validates(site):
    base, _ = site
    def post(payload):
        request = urllib.request.Request(f"{base}/api/follow-up", method="POST", data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request) as res:
                return res.status
        except urllib.error.HTTPError as error:
            return error.code
    assert post({"email": "tenant@example.com", "consent": True}) == 200
    assert post({"email": "tenant@example.com", "consent": False}) == 400
    assert post({"email": "not-an-email", "consent": True}) == 400
