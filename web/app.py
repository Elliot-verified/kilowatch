"""NYC Energy Bill Check: Streamlit interface.

Run:  streamlit run app.py
All calculations happen in nyc_bill_check/engine.py; this file only collects inputs and shows results.
"""
import altair as alt
import pandas as pd
import streamlit as st

from nyc_bill_check.engine import ELECTRIC, GAS, MONTH_NAMES, Baselines, Bill, Home, compare_bill

st.set_page_config(page_title="NYC Energy Bill Check", page_icon=":material/bolt:", layout="wide")

# Chart colours (validated categorical slots; readable on both light and dark themes)
YOU = "#eb6834"          # the customer's bill
SIMILAR = "#9ec5f4"      # similar-home months
SIMILAR_SEL = "#2a78d6"  # similar home, billing month

HOME_TYPES = {
    "apt5": "Apartment, building with 5+ units",
    "apt24": "Apartment, building with 2–4 units",
    "sfa": "Townhouse or rowhouse",
    "sfd": "Detached house",
}
GAS_COMPANIES = {"coned": "Con Edison", "ngrid": "National Grid"}
PEOPLE = {None: "Not sure", 1: "1", 2: "2", 3: "3", 4: "4", 5: "5", 6: "6 or more"}


@st.cache_resource
def load_baselines() -> Baselines:
    return Baselines.load()


data = load_baselines()


def money(x: float, digits: int = 2) -> str:
    return f"{'−' if x < 0 else ''}${abs(x):,.{digits}f}"


def md(text: str) -> str:
    """Escape dollar signs so Streamlit markdown doesn't read them as math."""
    return text.replace("$", r"\$")


def qty(x: float, unit: str) -> str:
    return f"{x:,.1f} {unit}" if unit == "therms" and x < 20 else f"{x:,.0f} {unit}"


# --------------------------------------------------------------------------- header
st.caption("NEW YORK CITY · ELECTRIC & GAS BILLS")
st.title("How does your bill compare to similar homes?")
st.markdown(
    "Enter one month's bill. The calculator estimates what a similar home in the five boroughs uses that "
    "month, from the U.S. Energy Information Administration's household energy survey adjusted to NYC's "
    "climate, Con Edison and National Grid bills, and Central Park weather.")

left, right = st.columns([1, 1.7], gap="large")

# --------------------------------------------------------------------------- inputs
with left:
    with st.container(border=True):
        st.caption("Filled in with an example bill. Replace it with yours.")
        st.subheader("Your bill")
        kind = st.segmented_control("Bill type", [ELECTRIC, GAS], default=ELECTRIC, required=True,
                                    format_func=str.capitalize, width="stretch", key="kind")
        unit = "kWh" if kind == ELECTRIC else "therms"

        c1, c2 = st.columns(2)
        borough = c1.selectbox("Borough", list(data.boroughs), format_func=lambda b: data.boroughs[b]["label"],
                               key="borough")
        gas_company = None
        if kind == GAS:
            default_co = data.boroughs[borough]["gas"]
            gas_company = c2.selectbox("Gas company", list(GAS_COMPANIES), format_func=GAS_COMPANIES.get,
                                       index=list(GAS_COMPANIES).index(default_co), key=f"gas_co_{borough}")
        if kind == ELECTRIC:
            st.caption("Con Edison supplies electricity in all five boroughs"
                       + (", except the Rockaway Peninsula (PSEG Long Island)." if borough == "queens" else "."))
        elif borough == "queens":
            st.caption("Most of Queens gets gas from National Grid; parts of northern and western Queens "
                       "get it from Con Edison. Check your bill.")

        c1, c2 = st.columns(2)
        month = c1.selectbox("Billing month", range(1, 13), index=6 if kind == ELECTRIC else 0,
                             format_func=lambda m: MONTH_NAMES[m - 1], key=f"month_{kind}")
        amount = c2.number_input("Bill total ($)", min_value=0.0, step=1.0, format="%.2f",
                                 value=238.50 if kind == ELECTRIC else 64.00, key=f"amount_{kind}")
        usage = st.number_input(f"Usage on the bill ({unit}, optional)", min_value=0.0,
                                step=1.0 if kind == ELECTRIC else 0.1, format="%.0f" if kind == ELECTRIC else "%.1f",
                                value=620.0 if kind == ELECTRIC else None, placeholder="Leave blank to estimate",
                                key=f"usage_{kind}",
                                help=("Total kWh used, printed on the bill." if kind == ELECTRIC else
                                      "Printed on the bill in therms (sometimes ccf; 1 ccf ≈ 1.04 therms)."))

        st.subheader("Your home")
        htype = st.selectbox("Type of home", list(HOME_TYPES), format_func=HOME_TYPES.get, key="htype")
        typical = data.types[htype]
        c1, c2 = st.columns(2)
        sqft = c1.number_input("Floor area (sq ft)", min_value=100.0, step=50.0, value=None, format="%.0f",
                               placeholder=f"~{typical.avg_sqft:,.0f}", key=f"sqft_{htype}",
                               help="Leave blank to use the typical size for this type of home.")
        people = c2.selectbox("People at home", list(PEOPLE), index=2, format_func=PEOPLE.get, key="people")

        st.subheader("What this bill pays for")
        is_apt = htype in ("apt5", "apt24")
        if kind == ELECTRIC:
            ac = st.checkbox("Air conditioning", value=True, key="e_ac",
                             help="Window units, wall units or central AC")
            heat = st.checkbox("Electric heat is my main heat", key="e_heat",
                               help="A heat pump or electric baseboard that you pay for")
            water = st.checkbox("Electric water heater", key="e_water",
                                help="Your own tank or heat-pump water heater")
            cooking = False
        else:
            heat = st.checkbox("Gas heat", value=not is_apt, key=f"g_heat_{htype}",
                               help="Your own furnace or boiler, on this bill")
            water = st.checkbox("Gas water heater", value=not is_apt, key=f"g_water_{htype}",
                                help="On this bill, not the building's")
            cooking = st.checkbox("Gas stove or dryer", value=True, key=f"g_cook_{htype}")
            ac = False
        st.caption("In most NYC apartment buildings the landlord pays for heat and hot water, "
                   "so leave those unchecked.")

        util = data.utility_for(kind, borough, gas_company)
        with st.expander("Rates used to price the bill"):
            c1, c2 = st.columns(2)
            fixed = c1.number_input("Fixed charge ($/month)", min_value=0.0, step=0.5, format="%.2f",
                                    value=float(util.fixed_charge), key=f"fixed_{util.key}")
            rate = c2.number_input(f"Price per {'kWh' if kind == ELECTRIC else 'therm'} ($)", min_value=0.0001,
                                   step=0.01, format="%.4f", value=float(util.price_per_unit),
                                   key=f"rate_{util.key}")
            notes = {
                "coned_elec": "From Con Edison's 2025 average NYC residential bills. If you buy supply from an "
                              "energy service company (ESCO), enter your own price.",
                "coned_gas": "From Con Edison's 2025 average NYC heating bill, with an estimated $30 fixed charge.",
                "ngrid_gas": "From National Grid's 2025 typical NYC heating bill (83 therms a month), with its "
                             "$24.50 minimum charge.",
            }
            st.caption(md(notes[util.key]))

# --------------------------------------------------------------------------- results
bill = Bill(kind=kind, month=month, amount=amount, usage=usage, space_heat=heat, water_heat=water,
            air_conditioning=ac, cooking=cooking, gas_company=gas_company, fixed_charge=fixed, price_per_unit=rate)
home = Home(housing_type=htype, borough=borough, sqft=sqft, people=people)

with right:
    try:
        r = compare_bill(bill, home, data)
    except ValueError as e:
        st.info(md(str(e)), icon=":material/info:")
        st.stop()

    month_name = r.month_name
    pct = r.percent_difference or 0.0

    # Verdict
    with st.container(border=True):
        top = st.columns([3, 1.4], vertical_alignment="center")
        top[0].caption(f"{month_name.upper()} {kind.upper()} BILL")
        if r.verdict == "higher":
            top[1].badge(f"{pct:.0%} higher", icon=":material/arrow_upward:", color="red", width="stretch")
        elif r.verdict == "lower":
            top[1].badge(f"{abs(pct):.0%} lower", icon=":material/arrow_downward:", color="green", width="stretch")
        else:
            top[1].badge("Within 10%", icon=":material/check:", color="blue", width="stretch")

        more_less = "more" if r.difference >= 0 else "less"
        if r.verdict == "about the same":
            st.subheader(md(f"About the same as a similar home: {money(abs(r.difference))} {more_less}"))
        else:
            st.subheader(md(f"You paid {money(abs(r.difference))} {more_less} than a similar home"))
        source = ("from your bill" if r.usage_given else
                  f"estimated at {money(r.price_per_unit, 3 if kind == ELECTRIC else 2)} per "
                  f"{'kWh' if kind == ELECTRIC else 'therm'}")
        st.markdown(md(f"A similar home would pay about **{money(r.similar_bill)}** for {month_name} "
                       f"({qty(r.similar_usage, unit)}). You paid **{money(r.amount)}** for "
                       f"{qty(r.user_usage, unit)} {source}."))

        m1, m2, m3 = st.columns(3)
        m1.metric("Your usage", qty(r.user_usage, unit),
                  delta=f"{r.usage_gap:+.0%} vs similar" if r.usage_gap is not None else None,
                  delta_color="inverse", border=True)
        m2.metric("Similar home", qty(r.similar_usage, unit), border=True)
        if r.annual_gap is not None:
            m3.metric("If this held all year", f"{money(abs(r.annual_gap), 0)} {'more' if r.annual_gap >= 0 else 'less'}",
                      help="Your usage gap this month, applied to a similar home's bills for every month of the year.",
                      border=True)

        bars = pd.DataFrame({"who": ["You", "Similar home"], "usage": [r.user_usage, r.similar_usage],
                             "label": [qty(r.user_usage, unit), qty(r.similar_usage, unit)]})
        enc_y = alt.Y("who:N", sort=["You", "Similar home"], title=None,
                      axis=alt.Axis(labelFontSize=13, labelPadding=8, ticks=False, domain=False))
        cmp_chart = (
            alt.Chart(bars).mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, height=22)
            .encode(x=alt.X("usage:Q", title=None, axis=None), y=enc_y,
                    color=alt.Color("who:N", scale=alt.Scale(domain=["You", "Similar home"], range=[YOU, SIMILAR_SEL]),
                                    legend=None),
                    tooltip=[alt.Tooltip("who:N", title=""), alt.Tooltip("label:N", title="Usage")])
            + alt.Chart(bars).mark_text(align="left", dx=6, fontSize=13).encode(
                x="usage:Q", y=enc_y, text="label:N")
        ).properties(height=90)
        st.altair_chart(cmp_chart, width="stretch")
        for w in r.warnings:
            st.warning(md(w), icon=":material/warning:")

    # End uses
    with st.container(border=True):
        st.subheader(f"What a similar home uses in {month_name}")
        st.caption(f"{qty(r.similar_usage, unit)} in total, split by what the energy is used for.")
        total = sum(r.end_uses.values()) or 1
        uses = pd.DataFrame({"Use": list(r.end_uses), unit: [round(v, 1) for v in r.end_uses.values()],
                             "Share": [100 * v / total for v in r.end_uses.values()]})
        st.dataframe(uses, hide_index=True, width="stretch", column_config={
            unit: st.column_config.NumberColumn(format="%.1f"),
            "Share": st.column_config.ProgressColumn(format="%.0f%%", min_value=0, max_value=100)})

    # Month by month
    with st.container(border=True):
        st.subheader("Similar-home bill, month by month")
        st.caption(md((f"Priced at your own rate of {money(r.price_per_unit, 3 if kind == ELECTRIC else 2)} per "
                    f"{'kWh' if kind == ELECTRIC else 'therm'} plus the fixed charge." if r.usage_given
                    else "Priced at the default rate for your utility.")
                   + f" The orange mark is your {month_name} bill."))
        abbr = [m[:3] for m in MONTH_NAMES]
        mdf = pd.DataFrame({
            "Month": [abbr[m.month - 1] for m in r.months], "Month name": [m.name for m in r.months],
            "Bill": [m.bill for m in r.months], "Usage": [m.usage for m in r.months],
            "Billing month": [m.month == r.month for m in r.months]})
        x = alt.X("Month:N", sort=abbr, title=None, axis=alt.Axis(labelAngle=0, ticks=False))
        month_bars = alt.Chart(mdf).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
            x=x, y=alt.Y("Bill:Q", title=None, axis=alt.Axis(format="$,.0f", tickCount=5)),
            color=alt.condition("datum['Billing month']", alt.value(SIMILAR_SEL), alt.value(SIMILAR)),
            tooltip=[alt.Tooltip("Month name:N", title="Month"),
                     alt.Tooltip("Bill:Q", title="Similar-home bill", format="$,.2f"),
                     alt.Tooltip("Usage:Q", title=f"Usage ({unit})", format=",.1f")])
        you_df = pd.DataFrame({"Month": [abbr[r.month - 1]], "Bill": [r.amount],
                               "Label": [f"You {money(r.amount)}"]})
        you_mark = alt.Chart(you_df).mark_point(shape="diamond", filled=True, size=140, color=YOU,
                                                stroke="white", strokeWidth=1.5).encode(
            x=x, y="Bill:Q", tooltip=[alt.Tooltip("Label:N", title="Your bill")])
        you_text = alt.Chart(you_df).mark_text(dy=-14, fontWeight=600, color=YOU).encode(x=x, y="Bill:Q", text="Label:N")
        st.altair_chart((month_bars + you_mark + you_text).properties(height=300), width="stretch")
        with st.expander("Show the numbers"):
            table = mdf[["Month name", "Usage", "Bill"]].rename(
                columns={"Month name": "Month", "Usage": f"Similar-home {unit}", "Bill": "Similar-home bill ($)"})
            st.dataframe(table, hide_index=True, width="stretch", column_config={
                f"Similar-home {unit}": st.column_config.NumberColumn(format="%.1f"),
                "Similar-home bill ($)": st.column_config.NumberColumn(format="$%.2f")})

    with st.container(border=True):
        st.subheader("Who counts as a similar home")
        st.markdown(r.peer_description[0].upper() + r.peer_description[1:] +
                    f" Billing month: {month_name}. Heating and cooling are set for New York City's climate and "
                    f"spread over the year with Central Park weather. Prices: {r.utility}.")

    with st.expander("How the estimate works, and sources"):
        st.markdown("""
The starting point is the EIA's 2020 Residential Energy Consumption Survey (RECS), the latest edition with
consumption data. It reports how much energy households use for space heating, air conditioning, water heating,
refrigerators and everything else, by type of home. The survey only publishes this detail for the Northeast as a
whole, so heating and cooling are adjusted to the survey's mixed-humid climate zone, the zone New York City is in.
Only the uses your bill pays for are kept, scaled for your floor area and household size.

Annual use is spread across months with Central Park heating and cooling degree days. Bills are a fixed monthly
charge plus a per-unit price from 2025 NYC bills: Con Edison for electricity in every borough, and Con Edison or
National Grid for gas. When you enter your usage, the similar home is priced at your own per-unit price, so the
dollar gap reflects how much energy you use, not your supplier.

As a check, a typical NYC apartment in a large building comes out near 300 kWh a month, close to Con Edison's
typical NYC customer at 280 kWh. A gas-heated house comes out near 940 therms a year, against about 1,000 for both
utilities' typical NYC heating customers. Real homes vary widely, so treat a gap under about 10% as normal.

**Sources**
- [EIA RECS 2020, Table CE4.7: end-use consumption](https://www.eia.gov/consumption/residential/data/2020/c&e/pdf/ce4.7.pdf)
- [EIA RECS 2020, Table CE1.2: consumption and floor area](https://www.eia.gov/consumption/residential/data/2020/c&e/pdf/ce1.2.pdf)
- [Con Edison: average monthly electric bills, 2016–2025](https://www.coned.com/-/media/files/coned/documents/rates/electric/average-monthly-electric-bills.pdf)
- [Con Edison: average monthly gas bills, 2016–2025](https://www.coned.com/-/media/files/coned/documents/rates/gas/average-monthly-gas-bills.pdf)
- [Con Edison: typical customer usage](https://www.coned.com/AboutRates)
- [NYS Department of Public Service: National Grid NYC gas rate order, 2024](https://dps.ny.gov/news/psc-dramatically-reduces-gas-utilities-rate-request)
- [National Grid: NYC gas delivery charges, April 2026](https://www.nationalgridus.com/media/pdfs/billing-payments/gas-rates/nym/kedny_gas_delivery_charges.pdf)
- [National Weather Service: Central Park heating degree days](https://www.weather.gov/media/okx/Climate/CentralPark/heatingdegdays.pdf)
""")
