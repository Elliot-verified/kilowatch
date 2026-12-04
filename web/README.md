# Kilowatch Fee Check

Is a flat energy fee fair? This folder is the hosted web app and the Python engine behind it.

- **Web app:** `public/index.html`. One static page, no framework, no build step.
- **Engine:** `nyc_bill_check/`, pure Python (standard library only). It is Team 107's NYC bill-check
  engine with a flat-fee check added in `nyc_bill_check/fee.py`.
- **API:** Vercel Python functions in `api/`: the free check at `/api/fee-check`, and the paid report's
  `/api/report-config`, `/api/checkout` and `/api/report`.
- **Data:** `nyc_bill_check/data/nyc_energy_baselines.sqlite`. The engine reads every number from this
  database. `data/nyc_energy_baselines.xlsx` is the same model as an Excel workbook.

## How the page and the engine fit together

The page draws at once from a small built-in copy of the model, so it never waits on the network.
It then asks the Python engine for the same inputs and redraws from the engine's answer. The engine
is the source of truth. `tests/test_page_parity.py` runs the page's JavaScript against the engine on
300 input combinations, so the redraw never changes what you see. If the engine can't be reached,
the built-in estimate stays on screen and the page says so.

## Run it locally

```bash
python dev_server.py                    # http://localhost:4173, the page plus the API
python dev_server.py --fake-payments    # exercise the Stripe code path, with a stand-in for Stripe
```

With no Stripe key set, the report is sold through the demo checkout, the same as on the hosted
site (see "The paid report"). `--fake-payments` instead swaps Stripe for an in-memory stand-in, so
the real paywall code runs: "checkout" is a local address that marks the purchase paid and sends
you to the report. No Stripe account, no money, no network. That stand-in exists only in
`dev_server.py`.

## Check a fee from the command line

```bash
python -m nyc_bill_check fee --amount 155 --electricity --ac --bedrooms 1 --people 2 --borough manhattan
python -m nyc_bill_check fee --amount 320 --electricity --cooking-gas --heat --hot-water --ac \
    --home apt24 --borough brooklyn --bedrooms 2 --people 3
python -m nyc_bill_check fee --amount 155 --electricity --ac --bedrooms 1 --people 2 --month 7
python -m nyc_bill_check fee --help
```

## Check a fee from Python

```python
from nyc_bill_check import Fee, Home, check_fee

result = check_fee(Fee(amount=155, electricity=True, bedrooms=1), Home("apt5", "manhattan", people=2))
print(result.verdict, round(result.difference))      # well_above 42
print(result.summary())
```

`check_fee` returns a `FeeCheck` with `typical`, `low`, `high`, `difference`, `percent_difference`,
`annual_gap`, `verdict`, `lines` (the itemised typical cost) and `peer_description`. Unusable input
raises `ValueError` with a plain-English message.

## The API

```
GET /api/fee-check?fee=155&electricity=1&bedrooms=1&people=2&borough=manhattan&type=apt5&ac=1
```

Parameters: `fee` (required), `month` (1 to 12; leave out for the whole year), `electricity`,
`cooking_gas`, `heat`, `hot_water`, `ac` (1 or 0),
`heat_fuel` and `water_fuel` (`gas` or `electric`), `borough`, `type` (`apt5`, `apt24`, `sfa`, `sfd`),
`bedrooms` (0 to 3), `sqft`, `people`, `gas_company` (`coned` or `ngrid`). The response is JSON with
`result` (the numbers the page draws), `lines`, `peer` and `engine`. Bad input returns 400 with an
`error` message. Answers depend only on the query string and are cached at the edge for a day.

## How the fee check works

1. **Similar home.** Annual electricity and gas come from the bill engine below: EIA RECS 2020 end
   uses for the home type, NYC climate, scaled for floor area and household size. If the tenant
   doesn't know their floor area, the typical size for their bedroom count is used.
2. **What the fee covers.** Only those services are kept: electricity, cooking gas, heat, hot water.
   Heat and hot water count as gas or electric, whichever the building uses.
3. **Month or year.** A flat fee is the same every month, so by default it is compared with the
   yearly average month. Choose a month and the similar home's usage follows the season instead:
   heating by Central Park heating degree days, cooling by cooling degree days, water heating with
   a mild winter bump. The same fee can read "below typical" in July and "well above" in January,
   so a single-month result always shows the whole-year figure next to it.
4. **Price.** Each utility's fixed charge plus its price per unit, at 2025 rates. These are yearly
   averages. The database has no month-by-month rates, so the month changes how much energy a
   similar home uses, not the price per unit.
5. **Range.** Homes vary, so the page shows where the middle half of similar homes fall. The range
   scales electricity use by the 25th and 75th percentiles of real New York apartments around the
   model. There is no measured spread for gas yet, so a gas-only fee has no range.
6. **Verdict.** Within 10% of typical is "about typical". Higher but inside the range is "above
   typical". Beyond the range is "well above typical".

The range percentiles and the floor area by bedroom count come from Team 107's backtest on RECS 2020
household microdata. They are stored in the database (`fee_spread_p25`, `fee_spread_p75`,
`apartment_sqft_by_bedrooms`) but, unlike the rest of the inputs, cannot be re-derived from the
published tables in `build/source_data.py`.

## The letter, and following up

The page drafts a letter to the landlord. It never sends anything itself:

- **Copy letter** puts the text on the clipboard.
- **Open in my email app** opens a draft in the tenant's own mail app, addressed to the landlord's
  email if they entered one. The tenant presses send.
- **Keep me posted** is optional. It stores the tenant's email, the consent they ticked, and the
  fee check they were looking at, so the team can follow up by hand. No name or address is stored.
  The page posts to `/api/follow-up`, which `vercel.json` forwards to the Kilowatch backend
  (`backend/api/followups.ts`); records land in its Blob store under `followups/`. To read them,
  open the store in the Vercel dashboard. There is no public way to read them back.

## The paid report

A printable report for one fee check: the figures the letter states, the itemised typical cost, the
similar home's cost month by month, the rates and assumptions, the method, and every source
(`nyc_bill_check/report.py`, shown by `public/report.html`).

Anyone can open a sample at `/report.html?sample=1`, linked from the page as "See a sample report".
It is a report for the page's example home, marked as a sample on screen and in print, with part of
it blurred: nine of the twelve months, the rates and assumptions, and the later method steps. Those
values are withheld by the server (`sample_view` in `report.py`), so what sits under the blur is
placeholder text. `/api/sample-report` ignores its query string, so the sample cannot be steered to
someone's own inputs.

The offer on the page is "Send your landlord the full report", for $25. After checkout the report
shows a "Send this report to your landlord" card: it opens a draft in the tenant's own email app,
addressed to the landlord, with the tenant's letter (or a short one built from the report) and a
link to the report. That link ends in `&shared=1`, which leaves the send card off the copy the
landlord opens. Kilowatch sends no email itself, and the landlord's address never leaves the
tenant's browser. Anyone with a report's link can open it.

### The demo checkout (what runs now)

With no `STRIPE_SECRET_KEY` set, the report is sold through a demo checkout, so the whole flow can
be shown without a Stripe account:

1. "Send the full report" posts the inputs to `/api/checkout`, which answers with
   `/pay.html?session_id=demo_...`.
2. `public/pay.html` looks like a payment page and says it is a demo. Its card boxes are prefilled
   with a test card and cannot be edited, so no real card can be typed in. It takes no payment and
   sends nothing anywhere. "Pay $25.00" goes to `/report.html?session_id=demo_...`.
   As a joke for the demo, "Cancel and go back" slips away to another part of the window when the
   pointer comes near or a finger taps it, without end, so a mouse or a finger never catches it
   (`DODGES` in `pay.html`; set a number to make it give up after that many escapes). The ways out
   are the Kilowatch logo, the browser's Back button and the keyboard, which it never dodges. It
   keeps still under "reduce motion". Each escape also makes the Pay button bigger, up to half the
   window's height (`GROW`, `GROW_MAX`), and the link never lands on the button.
3. `/api/report` builds the full report from the inputs encoded in that id. The report is marked
   "Demo purchase".

**This is a stand-in for a paywall, not a paywall.** The demo session id is only the inputs,
encoded, so someone who works out how the link is made can open a report without the checkout page.
Set `REPORT_DEMO=0` to switch the demo off (the offer then shows "Not on sale yet."). Setting a
Stripe key also switches it off, and demo links stop working.

### Stripe Checkout (real payments)

With a Stripe key set, the paywall is enforced on the server:

1. "Send the full report" posts the inputs to `/api/checkout`, which creates a Checkout Session and
   sends the buyer to Stripe's hosted payment page. Card details never touch this site.
2. Stripe sends the buyer back to `/report.html?session_id=...`.
3. `/api/report` asks Stripe whether that session was paid. Only then does it build the report, from
   the inputs stored on the session. An unpaid, unknown or unrelated session gets nothing.

The session id in the address is the buyer's link back to their report. Nothing about the purchase
is stored by Kilowatch.

**Switching real payments on.** Add the key to the `kilowatch` project in Vercel (Settings,
Environment Variables), then redeploy:

| Variable | Value |
|---|---|
| `STRIPE_SECRET_KEY` | Your Stripe secret key. Use the test key (`sk_test_...`) first; no real charges. Unset means the demo checkout. |
| `REPORT_PRICE_CENTS` | Optional. The price in cents. Default `2500` ($25.00). Minimum 50. |
| `REPORT_CURRENCY` | Optional, default `usd`. |
| `REPORT_DEMO` | Optional. `0` switches the demo checkout off. |
| `SITE_URL` | Optional. The site's public address, if it should not be taken from the request. |

A key that is set but malformed, or a price or currency that is not valid, takes the report off
sale ("Not on sale yet.", and the purchase endpoints answer 503) rather than falling back to the
demo. In Stripe's test mode the page says "Test mode. No real charge." and Stripe's test cards work.

## The monthly bill check

The original engine compares one month's electric or gas bill with a similar home that month.

```bash
python -m nyc_bill_check electric --month 7 --amount 238.50 --usage 620 --home apt5 --borough manhattan --ac --people 2
python -m nyc_bill_check gas --month 1 --amount 310 --usage 140 --home sfa --borough brooklyn --heat --hot-water --cooking
```

```python
from nyc_bill_check import Bill, Home, compare_bill

result = compare_bill(
    Bill(kind="electric", month=7, amount=238.50, usage=620, air_conditioning=True),
    Home(housing_type="apt5", borough="manhattan", people=2),
)
print(result.verdict, round(result.difference, 2))   # higher 33.61
```

It also has a Streamlit interface, kept for reference: `pip install -r requirements-app.txt` then
`streamlit run app.py`.

## How the calculation works

1. **Starting point.** Annual energy for a typical home of the same type comes from EIA's 2020 Residential Energy Consumption Survey (RECS). It covers space heating, water heating, air conditioning, the refrigerator, and everything else.
2. **What the bill covers.** Only the uses the bill pays for are kept. Most NYC renters' heat and hot water come from the building, so neither appears on their own bills.
3. **NYC climate.** Heating and cooling are scaled to the RECS mixed-humid climate zone, which includes NYC. Electric main heat uses the RECS ratio for homes heated mainly by electricity.
4. **Size and household.** If floor area or household size is given, each use is scaled as `use × (yours ÷ typical) ^ elasticity`, with the ratio kept between 0.25 and 4.
5. **Seasons.** Annual use is spread across months:
   - heating by Central Park heating degree days
   - cooling by cooling degree days
   - water heating with a mild winter bump
   - everything else evenly
6. **Price.** A bill is `fixed charge + price per unit × usage`, using 2025 NYC rates:
   - electricity: Con Edison in every borough
   - gas: Con Edison in Manhattan and the Bronx, National Grid in Brooklyn and Staten Island; Queens is split, so you choose

   When you enter your usage, the similar home is priced at your own per-unit price. The dollar gap then reflects how much energy you use, not who supplies it.

Gaps under 10% are reported as "about the same", since real homes vary widely.

**Checks.** A typical NYC apartment in a large building comes out near 296 kWh a month. Con Edison's typical NYC customer uses 280. A gas-heated house comes out near 940 therms a year; both utilities' typical NYC heating customer uses about 1,000.

## Project layout

```
public/                        the static site: index.html, report.html, pay.html (demo checkout), icons, web manifest
api/                           Vercel Python functions: fee_check, sample_report, report_config, checkout, report
dev_server.py                  local server: the site plus the API
nyc_bill_check/
  engine.py                    monthly bill comparison and the shared usage model
  fee.py                       flat-fee check, for the whole year or one month
  report.py                    the paid report's content
  payments.py                  Stripe Checkout and the demo checkout (standard library only)
  web.py                       request data in, JSON out (used by the API and the dev server)
  vercel_http.py               HTTP helpers shared by the functions in api/
  cli.py, __main__.py          command line
  data/nyc_energy_baselines.sqlite
build/                         rebuilds the database from the source figures
  source_data.py               every number used, with its source
  parameters.py                derives model parameters
  build_database.py            writes the SQLite database
  build_xlsx.py                optional Excel version of the database (needs openpyxl)
data/nyc_energy_baselines.xlsx the workbook edition of the model, cross-checked by the tests
tests/                         pytest suite
app.py, .streamlit/            the earlier Streamlit interface for the monthly bill check
vercel.json, .vercelignore     hosting config
```

## Updating the data

Edit `build/source_data.py` or the assumptions in `build/parameters.py`, then run:

```bash
cd build && python build_database.py
```

If a rate or constant changes, update the copy in `public/index.html` too. The tests fail until the
page and the database agree.

## Tests

```bash
pip install pytest openpyxl
pytest
```

The suite covers the bill engine, the fee engine (whole year and each month), the report, the
paywall against a stand-in for Stripe, the HTTP layer, page-to-engine parity (needs Node), and the
workbook against the database (needs openpyxl). The Streamlit test is skipped unless
Streamlit is installed.

## Hosting

Deploys on Vercel from this folder (project `kilowatch`, root directory `web`) on every push to `main`. `public/` is served as static files and
each file in `api/` runs as a Python function. Nothing needs installing: the engine uses only the
standard library.

## Limits

- **Northeast end-use detail.** RECS publishes end-use breakdowns for the whole Northeast, not NYC alone. The NYC climate adjustment narrows this, but it isn't NYC-measured data.
- **Rates are 2025 averages.** National Grid's typical bill is rebuilt from the increases in its 2024 rate order. The gas fixed charges ($30 Con Edison, $24.50 National Grid) are estimates. You can override both in the app or with `--fixed` / `--rate`.
- **Not yet included.** NYC Open Data building benchmarking and NYSERDA's ZIP-code usage data.

## Sources

- EIA RECS 2020: [Table CE4.7](https://www.eia.gov/consumption/residential/data/2020/c&e/pdf/ce4.7.pdf), [Table CE1.2](https://www.eia.gov/consumption/residential/data/2020/c&e/pdf/ce1.2.pdf), [Table CE2.7](https://www.eia.gov/consumption/residential/data/2020/c&e/pdf/ce2.7.pdf)
- Con Edison: [average monthly electric bills](https://www.coned.com/-/media/files/coned/documents/rates/electric/average-monthly-electric-bills.pdf), [average monthly gas bills](https://www.coned.com/-/media/files/coned/documents/rates/gas/average-monthly-gas-bills.pdf), [typical usage](https://www.coned.com/AboutRates)
- National Grid NYC: [NYS DPS rate order, Aug 2024](https://dps.ny.gov/news/psc-dramatically-reduces-gas-utilities-rate-request), [Brownstoner coverage of the increases](https://www.brownstoner.com/brooklyn-life/national-grid-rate-hikes-september-2024/), [Rate Case 2023 NYC](https://www.nationalgridus.com/Rate-Case-2023-NYC), [KEDNY delivery charges](https://www.nationalgridus.com/media/pdfs/billing-payments/gas-rates/nym/kedny_gas_delivery_charges.pdf)
- National Weather Service, Central Park: [heating degree days](https://www.weather.gov/media/okx/Climate/CentralPark/heatingdegdays.pdf), [monthly temperatures](https://www.weather.gov/media/okx/Climate/CentralPark/monthlyannualtemp.pdf)
