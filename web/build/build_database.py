"""Build the NYC baseline database that the calculator engine reads.

Run from this folder:  python build_database.py
"""
import sqlite3, itertools, os, sys
import source_data as S
import parameters as M

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DB = os.path.join(ROOT, "nyc_bill_check", "data", "nyc_energy_baselines.sqlite")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

ELEC_CONFIGS = [dict(heat=h, water=w, ac=a) for h, w, a in itertools.product([0, 1], [0, 1], [1, 0])]
GAS_CONFIGS = [dict(heat=h, water=w, cook=c) for h, w, c in itertools.product([1, 0], [1, 0], [1, 0]) if h or w or c]


def config_label(bill, f):
    if bill == "elec":
        parts = ["electric heat" if f["heat"] else "non-electric heat",
                 "electric water heater" if f["water"] else "no electric water heater",
                 "AC" if f["ac"] else "no AC"]
        return "; ".join(parts)
    parts = [p for p, k in (("space heat", "heat"), ("water heat", "water"), ("cooking/dryer", "cook")) if f[k]]
    return "gas for " + ", ".join(parts)


def recs_keys():
    keys = list(S.CE4_7.keys()) + [k for k in S.CE1_2 if k not in S.CE4_7]
    return [k for k in keys if k not in M.NOT_NYC]


def baseline_rows():
    """Typical-size baselines for every housing type and bill setup, computed by the engine."""
    sys.path.insert(0, ROOT)
    from nyc_bill_check.engine import Baselines
    data = Baselines.load(DB)
    U = data.utilities
    rows = []
    for t in M.TYPES:
        for bill, configs in (("elec", ELEC_CONFIGS), ("gas", GAS_CONFIGS)):
            kind = "electric" if bill == "elec" else "gas"
            for f in configs:
                covers = dict(space_heat=bool(f.get("heat")), water_heat=bool(f.get("water")),
                              air_conditioning=bool(f.get("ac")), cooking=bool(f.get("cook")))
                for m in range(1, 13):
                    use, parts = data.monthly_use(t, kind, m, **covers)
                    if bill == "elec":
                        b_con = U["coned_elec"].fixed_charge + U["coned_elec"].price_per_unit * use
                        b_ng = None
                    else:
                        b_con = U["coned_gas"].fixed_charge + U["coned_gas"].price_per_unit * use
                        b_ng = U["ngrid_gas"].fixed_charge + U["ngrid_gas"].price_per_unit * use
                    rows.append(dict(
                        housing_type=t, bill_type=bill,
                        heat_on_bill=f.get("heat", 0), water_heat_on_bill=f.get("water", 0),
                        ac=f.get("ac"), gas_cooking=f.get("cook"),
                        config=config_label(bill, f), month=m, month_name=MONTHS[m - 1],
                        usage=round(use, 1), unit="kWh" if bill == "elec" else "therms",
                        heat=round(parts.get("heat", 0), 1), cool=round(parts.get("cool", 0), 1),
                        water=round(parts.get("water", 0), 1),
                        base=round(parts.get("fridge", 0) + parts.get("other", 0), 1),
                        bill_coned_usd=round(b_con, 2), bill_national_grid_usd=round(b_ng, 2) if b_ng else None))
    return rows


def main():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    if os.path.exists(DB):
        os.remove(DB)
    con = sqlite3.connect(DB)
    cur = con.cursor()
    cur.executescript("""
    CREATE TABLE sources (source_id TEXT PRIMARY KEY, title TEXT, publisher TEXT, data_year TEXT, url TEXT, provides TEXT);
    CREATE TABLE recs_peer_basis (segment_group TEXT, segment TEXT, housing_units_m REAL,
        site_mmbtu_per_hh REAL, site_kbtu_per_sqft REAL, total_usd_per_hh REAL,
        elec_usd_per_hh REAL, gas_usd_per_gas_hh REAL,
        elec_kwh_total REAL, elec_kwh_space_heat REAL, elec_kwh_water_heat REAL, elec_kwh_ac REAL,
        elec_kwh_refrigerators REAL, elec_kwh_other REAL,
        gas_ccf_total REAL, gas_ccf_space_heat REAL, gas_ccf_water_heat REAL, gas_ccf_other REAL,
        PRIMARY KEY (segment_group, segment));
    CREATE TABLE nyc_reference (metric TEXT, value REAL, unit TEXT, data_year TEXT, source_id TEXT);
    CREATE TABLE coned_average_bills (service TEXT, usage_level TEXT, year INTEGER,
        delivery_usd REAL, supply_usd REAL, surcharges_usd REAL, total_usd REAL);
    CREATE TABLE national_grid_nyc_bills (period TEXT, typical_therms_per_month REAL, typical_bill_usd REAL, basis TEXT);
    CREATE TABLE climate_monthly (month INTEGER PRIMARY KEY, month_name TEXT, mean_temp_f REAL,
        hdd REAL, cdd_est REAL, heat_share REAL, cool_share REAL, water_share REAL);
    CREATE TABLE housing_type_params (housing_type TEXT PRIMARY KEY, label TEXT, recs_segment TEXT,
        avg_sqft REAL, avg_household_size REAL,
        elec_kwh_space_heat REAL, elec_kwh_water_heat REAL, elec_kwh_ac REAL, elec_kwh_refrigerators REAL, elec_kwh_other REAL,
        gas_therms_space_heat REAL, gas_therms_water_heat REAL, gas_therms_other REAL);
    CREATE TABLE boroughs (borough TEXT PRIMARY KEY, label TEXT, electric_utility TEXT, gas_utility TEXT, note TEXT);
    CREATE TABLE utility_rates (utility_key TEXT PRIMARY KEY, utility TEXT, fuel TEXT, fixed_usd_per_month REAL,
        usd_per_unit REAL, unit TEXT, basis TEXT);
    CREATE TABLE model_constants (name TEXT PRIMARY KEY, value REAL, basis TEXT);
    CREATE TABLE apartment_sqft_by_bedrooms (bedrooms INTEGER PRIMARY KEY, label TEXT, sqft REAL, basis TEXT);
    CREATE TABLE baseline_monthly (housing_type TEXT, bill_type TEXT,
        heat_on_bill INTEGER, water_heat_on_bill INTEGER, ac INTEGER, gas_cooking INTEGER, config TEXT,
        month INTEGER, month_name TEXT, usage REAL, unit TEXT,
        heat REAL, cool REAL, water REAL, base REAL, bill_coned_usd REAL, bill_national_grid_usd REAL);
    """)
    cur.executemany("INSERT INTO sources VALUES (?,?,?,?,?,?)", S.SOURCES)

    for key in recs_keys():
        a = S.CE1_2.get(key, (None,) * 4)
        b = S.CE2_7.get(key, (None,) * 2)
        c = S.CE4_7.get(key, (None,) * 10)
        cur.execute("INSERT INTO recs_peer_basis VALUES (" + ",".join("?" * 18) + ")", (*key, *a, *b, *c))

    cur.executemany("INSERT INTO nyc_reference VALUES (?,?,?,?,?)", S.NYC_REFERENCE)
    for (svc, area, lvl), years in S.CONED_BILLS.items():
        for y, v in years.items():
            cur.execute("INSERT INTO coned_average_bills VALUES (?,?,?,?,?,?,?)", (svc, lvl, y, *v))
    for period, bill in S.NGRID_BILLS.items():
        cur.execute("INSERT INTO national_grid_nyc_bills VALUES (?,?,?,?)",
                    (period, S.NGRID_TYPICAL_THERMS, bill,
                     "Pre-Sep 2024 bill = $30.18 / 19.4%; later periods add each reported dollar increase"))
    cur.execute("INSERT INTO national_grid_nyc_bills VALUES (?,?,?,?)",
                ("Calendar 2025 average", S.NGRID_TYPICAL_THERMS, S.NGRID_2025_AVG,
                 "3 months at the Sep 2024 level + 9 months at the Apr 2025 level"))

    sh = M.monthly_shares()
    for m in range(12):
        cur.execute("INSERT INTO climate_monthly VALUES (?,?,?,?,?,?,?,?)",
                    (m + 1, MONTHS[m], S.CP_MEAN_TEMP_F[m], S.CP_HDD_ACTUAL[m], round(sh["cdd_est"][m], 1),
                     sh["heat"][m], sh["cool"][m], sh["water"][m]))

    tp = M.type_params()
    for k, p in tp.items():
        e, g = p["elec"], p["gas_ccf"]
        cur.execute("INSERT INTO housing_type_params VALUES (" + ",".join("?" * 13) + ")",
                    (k, p["label"], p["recs_name"], p["avg_sqft"], p["avg_members"],
                     e["heat"], e["water"], e["cool"], e["fridge"], e["other"],
                     *(g[x] * M.THERMS_PER_CCF for x in ("heat", "water", "other"))))

    notes = {"queens": "Gas: National Grid in most of Queens, Con Edison in parts of northern/western Queens. "
                       "Electric: PSEG Long Island on the Rockaway Peninsula.",
             "brooklyn": "Gas: National Grid (Brooklyn Union Gas).",
             "staten": "Gas: National Grid (Brooklyn Union Gas)."}
    for k, (lab, el, gas, _) in M.BOROUGHS.items():
        cur.execute("INSERT INTO boroughs VALUES (?,?,?,?,?)",
                    (k, lab, "Con Edison", "Con Edison" if gas == "coned" else "National Grid", notes.get(k, "")))

    U = M.utility_rates()
    basis = {
        "coned_elec": "Solved from Con Edison 2025 average NYC bills at 280 and 600 kWh/month",
        "coned_gas": "Con Edison 2025 average NYC heating bill (1,000 therms/yr) less an assumed $30 fixed charge",
        "ngrid_gas": "National Grid NYC 2025 average typical heating bill (83 therms/month) less the $24.50 minimum charge",
    }
    for k in ("coned_elec", "coned_gas", "ngrid_gas"):
        u = U[k]
        cur.execute("INSERT INTO utility_rates VALUES (?,?,?,?,?,?,?)",
                    (k, u["label"], "electric" if k.endswith("elec") else "gas", u["fixed"], u["rate"],
                     "kWh" if k.endswith("elec") else "therm", basis[k]))

    consts = [
        ("therms_per_ccf", M.THERMS_PER_CCF, "EIA average heat content of New York natural gas, about 1,037 Btu per cubic foot"),
        ("nyc_heating_climate_factor", M.CLIMATE["heat"],
         "RECS NE mixed-humid climate (NYC's zone) gas space heating 441 ccf / NE average 513 ccf"),
        ("nyc_cooling_climate_factor", M.CLIMATE["cool"],
         "RECS NE mixed-humid climate AC 1,592 kWh / NE average 1,395 kWh"),
        ("main_electric_heat_factor", M.MAIN_ELEC_HEAT_FACTOR,
         "RECS NE: electric space heat in homes whose main heat is electric (3,714 kWh) / all homes using any electric space heat (2,151 kWh)"),
        ("elasticity_sqft_heat", M.ELASTICITY["sqft"]["heat"], "Assumption; below the RECS NE cross-sectional slope"),
        ("elasticity_sqft_cool", M.ELASTICITY["sqft"]["cool"], "Assumption; RECS NE cross-sectional slope is about 0.55"),
        ("elasticity_sqft_other", M.ELASTICITY["sqft"]["other"], "Assumption; half the RECS NE cross-sectional slope (~0.71)"),
        ("elasticity_members_water", M.ELASTICITY["members"]["water"], "Assumption; RECS NE cross-sectional slope is about 0.88"),
        ("elasticity_members_other", M.ELASTICITY["members"]["other"], "Assumption; half the RECS NE cross-sectional slope (~0.63)"),
        ("coned_gas_fixed_charge_usd", M.GAS_FIXED_CONED, "Assumption: Con Edison monthly gas minimum/customer charge"),
        ("ngrid_gas_fixed_charge_usd", M.GAS_FIXED_NGRID, "National Grid NYC residential heating minimum charge, April 2026 sheet"),
        ("fee_spread_p25", S.FEE_SPREAD_P25,
         "Fee check: 25th percentile of actual / modelled electricity use, Team 107 backtest on RECS 2020 microdata (182 NY apartment renters)"),
        ("fee_spread_p75", S.FEE_SPREAD_P75,
         "Fee check: 75th percentile of actual / modelled electricity use, Team 107 backtest on RECS 2020 microdata (182 NY apartment renters)"),
    ]
    cur.executemany("INSERT INTO model_constants VALUES (?,?,?)", consts)

    bedroom_labels = {0: "Studio", 1: "1 bedroom", 2: "2 bedrooms", 3: "3 or more bedrooms"}
    for bedrooms, sqft in S.APARTMENT_SQFT_BY_BEDROOMS.items():
        cur.execute("INSERT INTO apartment_sqft_by_bedrooms VALUES (?,?,?,?)",
                    (bedrooms, bedroom_labels[bedrooms], sqft,
                     "Weighted median floor area, New York apartment renters, RECS 2020 microdata"))

    con.commit()                      # the engine reads the parameter tables written above
    rows = baseline_rows()
    cols = list(rows[0].keys())
    cur.executemany(f"INSERT INTO baseline_monthly ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                    [tuple(r[c] for c in cols) for r in rows])
    con.commit()
    con.close()

    print("wrote", DB, "-", len(rows), "baseline rows")


if __name__ == "__main__":
    main()
