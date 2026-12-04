"""The HTTP layer: query parsing, error messages, and the deployed function's handler."""
import importlib.util
import json
import threading
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

import pytest

from nyc_bill_check.report import build_report
from nyc_bill_check.web import (SAMPLE_QUERY, fee_check_response, parse_inputs, query_to_params,
                                sample_report_response)

ROOT = Path(__file__).resolve().parents[1]


def test_default_example():
    status, body = fee_check_response({"fee": "155", "bedrooms": "1", "people": "2"})
    assert status == 200 and body["ok"]
    assert body["result"]["typical"] == pytest.approx(112.8935, abs=1e-4)
    assert body["result"]["verdict"] == "well_above" and body["verdictTitle"] == "Well above typical"
    assert body["engine"].startswith("nyc-bill-check ")
    assert body["peer"].startswith("A 1-bedroom apartment in a building with 5+ units in Manhattan")
    assert sum(row["cost"] for row in body["lines"]) == pytest.approx(body["result"]["typical"])
    json.dumps(body)   # everything is JSON-serialisable


def test_all_parameters():
    status, body = fee_check_response({
        "fee": "320", "electricity": "1", "cooking_gas": "true", "heat": "1", "hot_water": "yes",
        "heat_fuel": "gas", "water_fuel": "gas", "borough": "Brooklyn", "type": "apt24",
        "bedrooms": "2", "people": "3", "ac": "1"})
    assert status == 200
    assert body["result"]["typical"] == pytest.approx(275.1185, abs=1e-4)
    assert body["result"]["ug"]["name"] == "National Grid"


def test_month_parameter():
    _, year = fee_check_response({"fee": "155", "bedrooms": "1", "people": "2"})
    _, zero = fee_check_response({"fee": "155", "bedrooms": "1", "people": "2", "month": "0"})
    _, july = fee_check_response({"fee": "155", "bedrooms": "1", "people": "2", "month": "7"})
    assert year["result"] == zero["result"] and year["monthName"] is None and year["result"]["month"] == 0
    assert july["monthName"] == "July" and july["result"]["verdict"] == "below"
    assert july["result"]["yearTypical"] == pytest.approx(year["result"]["typical"])
    assert july["totalLabel"] == "Typical cost in July, same services"
    assert fee_check_response({"fee": "155", "month": "13"})[0] == 400
    assert fee_check_response({"fee": "155", "month": "1.5"})[0] == 400


def test_sqft_overrides_bedrooms():
    _, by_bedrooms = fee_check_response({"fee": "155", "bedrooms": "1"})
    _, by_sqft = fee_check_response({"fee": "155", "bedrooms": "1", "sqft": "1200"})
    assert by_bedrooms["sqft"] == 700 and by_sqft["sqft"] == 1200
    assert by_sqft["result"]["typical"] > by_bedrooms["result"]["typical"]


@pytest.mark.parametrize("params, message", [
    ({}, "'fee' is required"),
    ({"fee": "abc"}, "'fee' must be a number"),
    ({"fee": "nan"}, "'fee' must be a number"),
    ({"fee": "0"}, "monthly fee"),
    ({"fee": "100", "electricity": "0"}, "at least one"),
    ({"fee": "100", "ac": "maybe"}, "'ac' must be 1 or 0"),
    ({"fee": "100", "borough": "hoboken"}, "borough"),
    ({"fee": "100", "type": "castle"}, "housing type"),
    ({"fee": "100", "heat": "1", "heat_fuel": "oil"}, "fuel"),
])
def test_bad_requests_get_plain_english_400s(params, message):
    status, body = fee_check_response(params)
    assert status == 400 and not body["ok"] and message in body["error"]


@pytest.fixture(scope="module")
def server():
    spec = importlib.util.spec_from_file_location("fee_check_function", ROOT / "api" / "fee_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    httpd = HTTPServer(("127.0.0.1", 0), module.handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_deployed_handler_over_http(server):
    with urllib.request.urlopen(f"{server}/api/fee_check?fee=155&bedrooms=1&people=2") as res:
        assert res.status == 200
        assert res.headers["Content-Type"].startswith("application/json")
        assert "s-maxage" in res.headers["Cache-Control"]
        assert res.headers["Access-Control-Allow-Origin"] == "*"
        body = json.loads(res.read())
    assert body["ok"] and body["result"]["verdict"] == "well_above"

    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(f"{server}/api/fee_check?fee=0")
    assert error.value.code == 400
    assert error.value.headers["Cache-Control"] == "no-store"
    assert "monthly fee" in json.loads(error.value.read())["error"]


def test_vercelignore_keeps_what_the_function_needs():
    """Loose ignore patterns match at any depth; a bare "data" once dropped the engine's database."""
    patterns = [line.strip() for line in (ROOT / ".vercelignore").read_text().splitlines()
                if line.strip() and not line.startswith("#")]
    # Vercel applies the file relative to the repository root, so patterns are full paths under web/.
    assert patterns and all(p.startswith("web/") for p in patterns), "write every pattern as a path from the repo root"
    needed = ["web/api/fee_check.py", "web/nyc_bill_check/engine.py", "web/nyc_bill_check/fee.py",
              "web/nyc_bill_check/data/nyc_energy_baselines.sqlite", "web/public/index.html", "web/vercel.json"]
    for path in needed:
        assert (ROOT.parent / path).exists(), path
        for pattern in patterns:
            assert not (path == pattern or path.startswith(pattern.rstrip("/") + "/")), (pattern, path)
    for pattern in patterns:
        assert (ROOT.parent / pattern.rstrip("/")).exists(), f"{pattern} matches nothing"


def test_sample_report_shows_part_and_withholds_the_rest():
    status, body = sample_report_response()
    assert status == 200 and body["ok"] and body["sample"] is True
    report = body["report"]
    # Shown in full: the summary, the letter's figures, the itemised cost, the sources.
    assert report["fee"] == 155 and report["month"] == 0 and report["verdict"] == "well_above"
    assert report["typical"] == pytest.approx(112.8935, abs=1e-4)
    assert report["letterPoints"] and len(report["sources"]) == 12
    assert sum(row["cost"] for row in report["lines"]) == pytest.approx(report["typical"])
    # Withheld: nine months of figures, the rates and assumptions, the later method steps.
    months = report["months"]
    assert [m["month"] for m in months[:3]] == ["January", "February", "March"]
    assert all("typical" in m and "kwh" in m for m in months[:3])
    assert len(months) == 12 and all(m == {"month": m["month"], "locked": True} for m in months[3:])
    assert report["rates"] == [] and report["assumptions"] == [] and len(report["method"]) == 2
    assert report["locked"] == {"months": 9, "rates": 1, "assumptions": 5, "methodSteps": 6}
    # None of the withheld text or numbers appears anywhere in the response.
    text = json.dumps(body)
    full = build_report(*parse_inputs(query_to_params(SAMPLE_QUERY)))
    for hidden_month in full["months"][3:]:
        assert f"{hidden_month['typical']}" not in text
    assert full["rates"][0]["basis"] not in text
    assert all(step not in text for step in full["method"][2:])
    assert all(line not in text for line in full["assumptions"])


def test_paid_report_is_never_blurred():
    full = build_report(*parse_inputs(query_to_params(SAMPLE_QUERY)))
    assert "locked" not in full and len(full["method"]) == 8 and full["rates"] and full["assumptions"]
    assert all("typical" in m for m in full["months"])


def test_sample_report_cannot_be_steered_to_other_inputs(server):
    """The sample ignores the query string, so it is not a way around the paywall."""
    spec = importlib.util.spec_from_file_location("sample_report_function", ROOT / "api" / "sample_report.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    httpd = HTTPServer(("127.0.0.1", 0), module.handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{httpd.server_address[1]}/api/sample_report"
        with urllib.request.urlopen(base) as res:
            plain = json.loads(res.read())
            assert "s-maxage" in res.headers["Cache-Control"]
        with urllib.request.urlopen(base + "?fee=999&borough=brooklyn&month=7&type=sfd") as res:
            steered = json.loads(res.read())
    finally:
        httpd.shutdown()
    assert steered == plain and steered["report"]["fee"] == 155
