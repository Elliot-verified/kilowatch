"""The web page's built-in model must agree with the Python engine.

The page (public/index.html) draws instantly from a JavaScript copy of the model, then redraws
from the Python engine's answer. This test runs that JavaScript in Node over a grid of inputs and
checks every number against the engine, so the redraw can never visibly change the result.
Skipped when Node is not installed.
"""
import itertools
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from nyc_bill_check import Baselines, Fee, Home, check_fee

PAGE = Path(__file__).resolve().parents[1] / "public" / "index.html"
NODE = shutil.which("node") or next((p for p in ("/opt/homebrew/bin/node", "/usr/local/bin/node") if Path(p).exists()), None)
SQFT_BY_BEDROOMS = {0: 500, 1: 700, 2: 900, 3: 1100}


def cases():
    out = []
    covers = [c for c in itertools.product([False, True], repeat=4) if any(c)]
    homes = [("apt5", "manhattan", 1, 2, None), ("apt24", "brooklyn", 2, 3, None), ("sfa", "bronx", 3, 5, 1650.0),
             ("apt5", "queens", 0, 1, None), ("apt5", "staten", 3, 6, 320.0)]
    for (el, cg, ht, hw), (kind, borough, br, people, sqft) in itertools.product(covers, homes):
        for heat_fuel, water_fuel, ac, fee in (("gas", "gas", True, 155.0), ("electric", "gas", False, 90.0),
                                               ("gas", "electric", True, 410.0), ("electric", "electric", False, 35.5)):
            out.append(dict(fee=fee, covers=dict(electricity=el, cookingGas=cg, heat=ht, hotWater=hw),
                            heatFuel=heat_fuel, waterFuel=water_fuel, borough=borough, type=kind, br=br,
                            sqft=sqft if sqft else SQFT_BY_BEDROOMS[br], sqftGiven=bool(sqft), people=people, ac=ac,
                            month=len(out) % 13))          # 0 is the whole year, then every month in turn
    return out


def run_page_model(inputs):
    src = PAGE.read_text()
    model = src[src.index("var TYPES = {"):src.index("window.Kilowatch = {feeCheck:feeCheck};")]
    script = ('"use strict";\n' + model +
              "\nvar inputs = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              "\nprocess.stdout.write(JSON.stringify(inputs.map(function(i){ return feeCheck(i); })));")
    done = subprocess.run([NODE, "-e", script], input=json.dumps(inputs), capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


@pytest.mark.skipif(NODE is None, reason="Node is not installed")
def test_page_model_matches_python_engine():
    data = Baselines.load()
    inputs = cases()
    assert len(inputs) == 300
    for i, js in zip(inputs, run_page_model(inputs)):
        c = i["covers"]
        fee = Fee(i["fee"], electricity=c["electricity"], cooking_gas=c["cookingGas"], heat=c["heat"],
                  hot_water=c["hotWater"], heat_fuel=i["heatFuel"], water_fuel=i["waterFuel"],
                  air_conditioning=i["ac"], bedrooms=i["br"], month=i["month"] or None)
        home = Home(i["type"], i["borough"], sqft=i["sqft"] if i["sqftGiven"] else None, people=i["people"])
        py = check_fee(fee, home, data).to_dict()
        assert py["month"] == js["month"] == i["month"], i
        for key in ("kwh", "therms", "eFixed", "gFixed", "eCost", "gCost", "typical", "lo", "hi", "yearTypical",
                    "pct", "diff", "annualGap"):
            assert py[key] == pytest.approx(js[key], rel=1e-9, abs=1e-9), (key, i)
        assert py["verdict"] == js["verdict"] and py["hasRange"] == js["hasRange"], i
        assert list(py["eParts"]) == list(js["eParts"]) and list(py["gParts"]) == list(js["gParts"]), i
        for part in ("eParts", "gParts"):
            for name, value in js[part].items():
                assert py[part][name] == pytest.approx(value, rel=1e-9), (part, name, i)
        assert py["ue"] == js["ue"] | {} and py["ug"]["name"] == js["ug"]["name"] and py["ug"]["rate"] == js["ug"]["rate"], i


def test_page_constants_match_the_database():
    """The numbers written into the page are the database's numbers."""
    src = PAGE.read_text()
    data = Baselines.load()
    import re
    for key in ("coned_elec", "coned_gas", "ngrid_gas"):
        u = data.utilities[key]
        found = re.search(key + r':\{name:"([^"]+)",fixed:([0-9.]+),rate:([0-9.]+)\}', src)
        assert found, key
        assert found.group(1) == u.name
        assert float(found.group(2)) == u.fixed_charge and float(found.group(3)) == u.price_per_unit, key
    for season in ("heat", "cool", "water"):          # the page's monthly shares are the engine's, digit for digit
        found = re.search(season + r": \[([^\]]+)\]", src)
        assert found, season
        assert [float(x) for x in found.group(1).split(",")] == data.shares[season], season
    assert f"var RQ = [{data.constants['fee_spread_p25']}, {data.constants['fee_spread_p75']}]" in src
    assert "var SQFT_BY_BR = {0:500, 1:700, 2:900, 3:1100}" in src
    assert data.bedroom_sqft == {0: 500, 1: 700, 2: 900, 3: 1100}
