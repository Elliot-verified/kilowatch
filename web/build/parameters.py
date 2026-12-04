"""Derives the NYC model parameters from the source data (used by build_database.py).

The calculation itself lives in nyc_bill_check/engine.py.

Original notes:

Annual end-use energy for a home comes from EIA RECS 2020 Northeast averages for its
housing type (the finest public breakdown by end use), switched on/off by which end
uses are on the bill, adjusted to NYC's mixed-humid climate, and scaled for floor area
and household size. Annual amounts are spread over months with Central Park degree
days. Bills are a fixed monthly charge plus a per-unit rate for the NYC utility.
"""
import math
import source_data as S

THERMS_PER_CCF = 1.037          # EIA average heat content of NY gas, ~1,037 Btu per cubic foot

# Mobile homes are left out: RECS has no NYC-relevant sample and NYC has almost none.
TYPES = {
    "sfd":   "Single-family detached",
    "sfa":   "Single-family attached",
    "apt24": "Apartment, 2-4 unit building",
    "apt5":  "Apartment, 5+ unit building",
}
TYPE_SHORT = {
    "sfd": "Detached house", "sfa": "Townhouse / rowhouse",
    "apt24": "Apartment, 2-4 units", "apt5": "Apartment, 5+ units",
}

# NYC excludes these RECS segments from the reference table (upstate-only or not present in NYC)
NOT_NYC = {("Climate", "Very cold / Cold (upstate)"), ("Location", "Rural"), ("Housing type", "Mobile home"),
           ("All", "All Northeast homes")}

NE_ALL = S.CE4_7[("All", "All Northeast homes")]
NYC_CLIMATE_ROW = S.CE4_7[("Climate", "Mixed-humid (includes NYC)")]
ELEC_HEATED = S.CE4_7[("Main heating fuel", "Electricity")]

MAIN_ELEC_HEAT_FACTOR = ELEC_HEATED[1] / NE_ALL[1]
CLIMATE = {"heat": NYC_CLIMATE_ROW[7] / NE_ALL[7], "cool": NYC_CLIMATE_ROW[3] / NE_ALL[3]}
ELASTICITY = {
    "sqft":    {"heat": 0.6, "cool": 0.5, "other": 0.35},
    "members": {"water": 0.5, "other": 0.35},
}

BOROUGHS = {
    # key: (label, electric utility, gas utility default, gas utility choice offered)
    "manhattan": ("Manhattan", "coned", "coned", False),
    "bronx": ("Bronx", "coned", "coned", False),
    "brooklyn": ("Brooklyn", "coned", "ngrid", False),
    "queens": ("Queens", "coned", "ngrid", True),
    "staten": ("Staten Island", "coned", "ngrid", False),
}

GAS_FIXED_CONED = 30.0       # assumption: Con Edison monthly gas minimum/customer charge
GAS_FIXED_NGRID = 24.50      # National Grid NYC residential heating minimum charge (Apr 2026 sheet)


def type_params():
    out = {}
    for key, name in TYPES.items():
        _, mmbtu, kbtu_sf, _ = S.CE1_2[("Housing type", name)]
        e = S.CE4_7[("Housing type", name)]
        out[key] = {
            "label": TYPE_SHORT[key], "recs_name": name,
            "avg_sqft": round(mmbtu * 1000 / kbtu_sf),
            "avg_members": round(mmbtu / S.CE1_2_MMBTU_PER_MEMBER[name], 2),
            "elec": {"heat": e[1], "water": e[2], "cool": e[3], "fridge": e[4], "other": e[5]},
            "gas_ccf": {"heat": e[7], "water": e[8], "other": e[9]},
        }
    return out


def erbs_degree_days(temps_f, base_f=65.0):
    """Monthly HDD/CDD from monthly mean temperature (Erbs, Klein & Beckman 1983)."""
    days = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    tc = [(t - 32) / 1.8 for t in temps_f]
    tb = (base_f - 32) / 1.8
    mean = sum(tc) / 12
    s_yr = math.sqrt(sum((t - mean) ** 2 for t in tc) / 12)
    a = 1.698
    hdd, cdd = [], []
    for t, n in zip(tc, days):
        sm = 1.45 - 0.0290 * t + 0.0664 * s_yr
        def dd(h):
            return sm * n ** 1.5 * (h / 2 + math.log(math.exp(-a * h) + math.exp(a * h)) / (2 * a)) * 1.8
        hdd.append(dd((tb - t) / (sm * math.sqrt(n))))
        cdd.append(dd((t - tb) / (sm * math.sqrt(n))))
    return hdd, cdd


def monthly_shares():
    hdd = S.CP_HDD_ACTUAL
    _, cdd = erbs_degree_days(S.CP_MEAN_TEMP_F)
    tmean = sum(S.CP_MEAN_TEMP_F) / 12
    wh_raw = [1 + 0.006 * (tmean - t) for t in S.CP_MEAN_TEMP_F]   # colder inlet water in winter
    return {
        "heat": [h / sum(hdd) for h in hdd],
        "cool": [c / sum(cdd) for c in cdd],
        "water": [w / sum(wh_raw) for w in wh_raw],
        "flat": [1 / 12] * 12,
        "cdd_est": cdd,
    }


def utility_rates():
    b = S.CONED_BILLS
    nyc280 = b[("Electric", "NYC", "280 kWh/month")][2025][3]
    nyc600 = b[("Electric", "NYC", "600 kWh/month")][2025][3]
    gas_heat = b[("Gas", "NYC", "1,000 therms/year (heating)")][2025][3]
    v_elec = (nyc600 - nyc280) / (600 - 280)
    f_elec = nyc280 - 280 * v_elec
    v_coned_gas = (gas_heat - GAS_FIXED_CONED) / (1000 / 12)
    v_ngrid_gas = (S.NGRID_2025_AVG - GAS_FIXED_NGRID) / S.NGRID_TYPICAL_THERMS
    return {
        "coned_elec": {"label": "Con Edison", "fixed": round(f_elec, 2), "rate": round(v_elec, 4)},
        "coned_gas": {"label": "Con Edison", "fixed": GAS_FIXED_CONED, "rate": round(v_coned_gas, 4)},
        "ngrid_gas": {"label": "National Grid", "fixed": GAS_FIXED_NGRID, "rate": round(v_ngrid_gas, 4)},
        "_derivation": {
            "coned_2025_avg_bill_280kwh": nyc280, "coned_2025_avg_bill_600kwh": nyc600,
            "coned_2025_avg_gas_heating_bill_83_3_therms": gas_heat,
            "ngrid_2025_avg_heating_bill_83_therms": S.NGRID_2025_AVG,
        },
    }
