"""Raw source data for the New York residential energy baseline database.

Every number here is transcribed from a public source listed in SOURCES.
Derived values (per-household conversions, model parameters, monthly baselines)
are computed in build_database.py, not stored here.
"""

SOURCES = [
    # id, short name, publisher, data year, url, what it provides
    ("RECS_CE1.2", "RECS 2020 Table CE1.2 - Summary consumption & expenditures, Northeast", "U.S. EIA", "2020",
     "https://www.eia.gov/consumption/residential/data/2020/c&e/pdf/ce1.2.pdf",
     "Site energy per household and per sq ft by housing type, size, household size, age, heating fuel (used for typical floor area and household size)"),
    ("RECS_CE2.7", "RECS 2020 Table CE2.7 - Household fuel expenditures, Northeast", "U.S. EIA", "2020",
     "https://www.eia.gov/consumption/residential/data/2020/c&e/pdf/ce2.7.pdf",
     "Average electricity and natural gas $ per household using the fuel, by segment (reference only)"),
    ("RECS_CE4.7", "RECS 2020 Table CE4.7 - End-use consumption by fuel, Northeast (averages)", "U.S. EIA", "2020",
     "https://www.eia.gov/consumption/residential/data/2020/c&e/pdf/ce4.7.pdf",
     "kWh and ccf per household by end use, by housing type; the mixed-humid climate row (NYC's climate zone) sets the NYC heating/cooling adjustment"),
    ("CONED_ELEC_BILLS", "Con Edison Average Monthly Electric Bills", "Con Edison", "2016-2025",
     "https://www.coned.com/-/media/files/coned/documents/rates/electric/average-monthly-electric-bills.pdf",
     "Average monthly NYC residential bills at 280 and 600 kWh"),
    ("CONED_GAS_BILLS", "Con Edison Average Monthly Gas Bills", "Con Edison", "2016-2025",
     "https://www.coned.com/-/media/files/coned/documents/rates/gas/average-monthly-gas-bills.pdf",
     "Average monthly NYC residential heating bill at 1,000 therms/year"),
    ("CONED_RATES", "Con Edison - Current Outlook and Yearly Impacts to Energy Costs", "Con Edison", "2026",
     "https://www.coned.com/AboutRates",
     "Typical NYC usage: 280 kWh/month electric, 100 therms/month gas"),
    ("NGRID_PSC", "PSC order on KEDNY/KEDLI gas rates (Aug 15, 2024)", "NYS Department of Public Service", "2024-2026",
     "https://dps.ny.gov/news/psc-dramatically-reduces-gas-utilities-rate-request",
     "Brooklyn Union Gas (National Grid NYC) bill increases for a typical heating customer using 83 therms/month"),
    ("NGRID_NEWS", "National Grid rate hikes for Brooklyn, Queens and Staten Island", "Brownstoner / amNY", "2024",
     "https://www.brownstoner.com/brooklyn-life/national-grid-rate-hikes-september-2024/",
     "Dollar size of each National Grid NYC increase ($30.18, $9.61, $22.09 per month)"),
    ("NGRID_2023_FILING", "National Grid Rate Case 2023 - NYC", "National Grid", "2023",
     "https://www.nationalgridus.com/Rate-Case-2023-NYC",
     "Service area (Brooklyn, Staten Island, most of Queens) and typical heating usage in the filing"),
    ("NGRID_DELIVERY", "KEDNY gas delivery charges (effective April 1, 2026)", "National Grid", "2026",
     "https://www.nationalgridus.com/media/pdfs/billing-payments/gas-rates/nym/kedny_gas_delivery_charges.pdf",
     "Residential monthly minimum charge (~$24.50 heating service)"),
    ("NWS_HDD", "Central Park heating degree days", "National Weather Service, New York NY office", "1991-2021",
     "https://www.weather.gov/media/okx/Climate/CentralPark/heatingdegdays.pdf",
     "Monthly heating degree days, averaged over 1991-92 to 2020-21 seasons"),
    ("NWS_TEMP", "Central Park monthly mean temperatures", "National Weather Service, New York NY office", "1991-2020",
     "https://www.weather.gov/media/okx/Climate/CentralPark/monthlyannualtemp.pdf",
     "Monthly mean temperature, averaged 1991-2020 (used to estimate cooling degree days)"),
]

# ---------------------------------------------------------------------------
# RECS 2020, Northeast census region. Segments and their tables.
# ---------------------------------------------------------------------------
# CE1.2: housing units (M), site MMBtu/household, kBtu per sq ft, total $/household
CE1_2 = {
    # (group, segment): (units_m, mmbtu_per_hh, kbtu_per_sqft, total_usd_per_hh)
    ("All", "All Northeast homes"): (21.92, 89.2, 48.8, 2263),
    ("Division", "Middle Atlantic (NY, NJ, PA)"): (16.04, 89.0, 49.7, 2162),
    ("Housing type", "Single-family detached"): (11.23, 120.7, 47.9, 2773),
    ("Housing type", "Single-family attached"): (1.95, 85.4, 47.4, 2060),
    ("Housing type", "Apartment, 2-4 unit building"): (3.15, 68.0, 65.4, 1814),
    ("Housing type", "Apartment, 5+ unit building"): (5.10, 36.2, 41.6, 1514),
    ("Housing type", "Mobile home"): (0.50, 72.1, 66.7, 2054),
    ("Floor area", "Under 1,000 sq ft"): (6.04, 45.2, 61.8, 1545),
    ("Floor area", "1,000-1,499 sq ft"): (4.39, 72.7, 61.0, 1970),
    ("Floor area", "1,500-1,999 sq ft"): (3.56, 98.6, 57.4, 2330),
    ("Floor area", "2,000-2,499 sq ft"): (2.71, 107.3, 48.1, 2509),
    ("Floor area", "2,500-2,999 sq ft"): (1.90, 121.4, 44.9, 2753),
    ("Floor area", "3,000+ sq ft"): (3.33, 147.8, 37.5, 3400),
    ("Household size", "1 person"): (6.02, 60.4, 45.1, 1599),
    ("Household size", "2 people"): (7.96, 89.6, 46.3, 2232),
    ("Household size", "3 people"): (3.53, 103.5, 52.5, 2592),
    ("Household size", "4 people"): (2.76, 112.8, 51.8, 2846),
    ("Household size", "5 people"): (0.91, 121.7, 53.6, 3102),
    ("Household size", "6+ people"): (0.75, 123.0, 60.1, 3212),
    ("Year built", "Before 1950"): (7.15, 93.5, 54.6, 2266),
    ("Year built", "1950-1959"): (3.02, 96.5, 53.8, 2422),
    ("Year built", "1960-1969"): (2.56, 90.3, 51.1, 2315),
    ("Year built", "1970-1979"): (2.62, 83.1, 48.5, 2134),
    ("Year built", "1980-1989"): (2.20, 79.7, 43.5, 2174),
    ("Year built", "1990-1999"): (1.80, 88.8, 42.2, 2262),
    ("Year built", "2000-2009"): (1.58, 91.8, 40.3, 2385),
    ("Year built", "2010-2015"): (0.56, 64.6, 34.5, 1893),
    ("Year built", "2016-2020"): (0.43, 71.7, 33.7, 2049),
    ("Main heating fuel", "Natural gas"): (12.24, 99.5, 54.6, 2187),
    ("Main heating fuel", "Electricity"): (3.99, 39.6, 30.0, 1679),
    ("Main heating fuel", "Fuel oil or kerosene"): (4.07, 112.3, 51.6, 3000),
    ("Main heating fuel", "Propane"): (0.99, 95.9, 40.6, 2879),
    ("Main heating fuel", "Wood"): (0.47, 52.3, 22.3, 1877),
}

# CE2.7: average $ per household USING the fuel (electricity, natural gas)
CE2_7 = {
    ("All", "All Northeast homes"): (1343, 855),
    ("Division", "Middle Atlantic (NY, NJ, PA)"): (1293, 847),
    ("Housing type", "Single-family detached"): (1598, 1020),
    ("Housing type", "Single-family attached"): (1293, 825),
    ("Housing type", "Apartment, 2-4 unit building"): (1078, 802),
    ("Housing type", "Apartment, 5+ unit building"): (972, 625),
    ("Housing type", "Mobile home"): (1262, 489),
    ("Floor area", "Under 1,000 sq ft"): (957, 649),
    ("Floor area", "1,000-1,499 sq ft"): (1208, 792),
    ("Floor area", "1,500-1,999 sq ft"): (1351, 881),
    ("Floor area", "2,000-2,499 sq ft"): (1483, 917),
    ("Floor area", "2,500-2,999 sq ft"): (1640, 1067),
    ("Floor area", "3,000+ sq ft"): (1927, 1203),
    ("Household size", "1 person"): (885, 699),
    ("Household size", "2 people"): (1314, 840),
    ("Household size", "3 people"): (1532, 971),
    ("Household size", "4 people"): (1808, 973),
    ("Household size", "5 people"): (1941, 975),
    ("Household size", "6+ people"): (2005, 1054),
    ("Year built", "Before 1950"): (1233, 912),
    ("Year built", "1950-1959"): (1382, 942),
    ("Year built", "1960-1969"): (1383, 911),
    ("Year built", "1970-1979"): (1395, 748),
    ("Year built", "1980-1989"): (1368, 762),
    ("Year built", "1990-1999"): (1403, 778),
    ("Year built", "2000-2009"): (1521, 741),
    ("Year built", "2010-2015"): (1309, 556),
    ("Year built", "2016-2020"): (1338, 763),
    ("Main heating fuel", "Natural gas"): (1210, 965),
    ("Main heating fuel", "Electricity"): (1554, 233),
    ("Main heating fuel", "Fuel oil or kerosene"): (1523, 291),
    ("Main heating fuel", "Propane"): (1404, None),
    ("Main heating fuel", "Wood"): (1446, 264),
    ("Climate", "Very cold / Cold (upstate)"): (1355, 818),
    ("Climate", "Mixed-humid (includes NYC)"): (1322, 897),
    ("Location", "Urban"): (1309, 858),
    ("Location", "Rural"): (1529, 781),
    ("Tenure", "Owned"): (1518, 980),
    ("Tenure", "Rented"): (1046, 663),
    ("Tenure", "Rented apartment"): (974, 646),
    ("Who pays", "Household pays all energy bills"): (1423, 909),
    ("Who pays", "Some energy included in rent/condo fee"): (950, 647),
    ("Who pays", "All energy included in rent/condo fee"): (1005, 702),
}

# CE4.7: per household using the end use.
# electricity kWh: total, space heat, water heat, AC, refrigerators, other
# natural gas ccf: total, space heat, water heat, other   (None = withheld "Q")
CE4_7 = {
    ("All", "All Northeast homes"): (8016, 2151, 2421, 1395, 743, 4336, 635, 513, 194, 57),
    ("Division", "Middle Atlantic (NY, NJ, PA)"): (8275, 2287, 2528, 1483, 755, 4365, 646, 519, 195, 61),
    ("Housing type", "Single-family detached"): (10181, 2835, 3048, 1702, 902, 5869, 913, 713, 215, 76),
    ("Housing type", "Single-family attached"): (8069, 2688, 2652, 1523, 772, 4058, 631, 467, 201, 30),
    ("Housing type", "Apartment, 2-4 unit building"): (5646, 1740, 1840, 1135, 563, 2807, 536, 386, 200, 62),
    ("Housing type", "Apartment, 5+ unit building"): (4650, 1248, 1521, 855, 501, 2077, 219, 152, 141, 30),
    ("Housing type", "Mobile home"): (8433, 2051, 3081, 926, 618, 3666, 470, 504, None, None),
    ("Floor area", "Under 1,000 sq ft"): (4818, 1200, 1626, 871, 513, 2321, 313, 228, 162, 37),
    ("Floor area", "1,000-1,499 sq ft"): (6933, 2138, 2302, 1203, 633, 3433, 534, 409, 190, 56),
    ("Floor area", "1,500-1,999 sq ft"): (8220, 2587, 2472, 1444, 778, 4499, 736, 597, 205, 43),
    ("Floor area", "2,000-2,499 sq ft"): (9393, 2369, 2942, 1607, 845, 5275, 775, 611, 198, 40),
    ("Floor area", "2,500-2,999 sq ft"): (10792, 3343, 3557, 1728, 926, 6006, 946, 746, 229, 55),
    ("Floor area", "3,000+ sq ft"): (12325, 3444, 3465, 2116, 1074, 7298, 1093, 844, 230, 133),
    ("Household size", "1 person"): (5027, 1725, 1226, 893, 575, 2536, 445, 385, 127, 37),
    ("Household size", "2 people"): (7933, 2327, 2212, 1363, 753, 4276, 646, 535, 177, 59),
    ("Household size", "3 people"): (9330, 2312, 3057, 1633, 794, 5111, 724, 544, 244, 70),
    ("Household size", "4 people"): (10896, 2105, 4150, 1847, 899, 6035, 792, 597, 261, 68),
    ("Household size", "5 people"): (11788, 1996, 4407, 1866, 962, 6990, 777, 590, 284, 63),
    ("Household size", "6+ people"): (11564, 3582, 4046, 2014, 882, 6333, 816, 675, 297, 66),
    ("Year built", "Before 1950"): (7186, 1954, 2287, 1414, 709, 3858, 654, 549, 188, 56),
    ("Year built", "1950-1959"): (8085, 1838, 2804, 1584, 730, 4379, 670, 528, 191, 36),
    ("Year built", "1960-1969"): (8198, 2136, 2174, 1529, 757, 4495, 653, 533, 189, 59),
    ("Year built", "1970-1979"): (8613, 3000, 2336, 1350, 722, 4241, 633, 504, 207, 50),
    ("Year built", "1980-1989"): (8248, 2426, 2405, 1313, 722, 4267, 560, 448, 184, 57),
    ("Year built", "1990-1999"): (8664, 1920, 2553, 1337, 820, 5033, 653, 462, 221, 78),
    ("Year built", "2000-2009"): (9458, 2014, 2803, 1299, 875, 5591, 609, 468, 223, 71),
    ("Year built", "2010-2015"): (7627, 1480, 2205, 938, 738, 4370, 407, 347, 188, 49),
    ("Year built", "2016-2020"): (7914, 2180, 2204, 865, 739, 4415, 566, 395, 182, 147),
    ("Main heating fuel", "Natural gas"): (7035, 802, 2381, 1522, 777, 4368, 733, 517, 196, 62),
    ("Main heating fuel", "Electricity"): (9947, 3714, 2013, 1098, 571, 2988, 107, 111, 172, 42),
    ("Main heating fuel", "Fuel oil or kerosene"): (8679, 1154, 2900, 1396, 779, 5238, 111, None, 188, 27),
    ("Main heating fuel", "Propane"): (9497, 1083, 3534, 1143, 851, 5631, None, None, None, None),
    ("Main heating fuel", "Wood"): (9210, 1537, 3312, 1210, 794, 4889, 168, None, None, None),
    ("Climate", "Very cold / Cold (upstate)"): (8487, 2609, 2473, 1267, 760, 4666, 711, 566, 192, 59),
    ("Climate", "Mixed-humid (includes NYC)"): (7231, 1404, 2311, 1592, 714, 3788, 545, 441, 198, 55),
    ("Location", "Urban"): (7547, 1853, 2251, 1419, 723, 4083, 625, 503, 194, 53),
    ("Location", "Rural"): (10603, 4001, 2975, 1247, 852, 5731, 831, 688, 197, None),
    ("Tenure", "Owned"): (9428, 2549, 2911, 1599, 871, 5372, 806, 632, 204, 68),
    ("Tenure", "Rented"): (5629, 1697, 1842, 1029, 523, 2586, 373, 289, 177, 39),
    ("Tenure", "Rented apartment"): (4975, 1412, 1612, 915, 495, 2279, 323, 241, 168, 36),
    ("Who pays", "Household pays all energy bills"): (8736, 2396, 2551, 1475, 787, 4790, 733, 569, 204, 62),
    ("Who pays", "Some energy included in rent/condo fee"): (4383, 996, 1665, 965, 529, 2136, 261, 206, 159, 39),
    ("Who pays", "All energy included in rent/condo fee"): (5180, 1344, 1852, 1097, 552, 2374, 354, 309, 146, 33),
}

# CE1.2: site MMBtu per household MEMBER, by housing type (used to derive average household size)
CE1_2_MMBTU_PER_MEMBER = {
    "Single-family detached": 45.6, "Single-family attached": 31.7,
    "Apartment, 2-4 unit building": 27.2, "Apartment, 5+ unit building": 19.9, "Mobile home": 31.4,
}

# CE4.2 (trillion Btu): electricity total by housing type, used for a cross-check only
CE4_2_ELEC_TBTU = {
    "Single-family detached": 390, "Single-family attached": 54,
    "Apartment, 2-4 unit building": 61, "Apartment, 5+ unit building": 81, "Mobile home": 14,
}

# ---------------------------------------------------------------------------
# New York City reference values
# ---------------------------------------------------------------------------
NYC_REFERENCE = [
    # metric, value, unit, year, source
    ("Con Edison typical NYC residential electric use", 280, "kWh/month", "2026", "CONED_RATES"),
    ("Con Edison typical residential gas use (heating)", 100, "therms/month", "2026", "CONED_RATES"),
    ("Con Edison average NYC electric bill at 280 kWh/month", 112.75, "$/month", "2025", "CONED_ELEC_BILLS"),
    ("Con Edison average NYC electric bill at 600 kWh/month", 218.55, "$/month", "2025", "CONED_ELEC_BILLS"),
    ("Con Edison average NYC gas heating bill at 1,000 therms/year", 237.52, "$/month", "2025", "CONED_GAS_BILLS"),
    ("National Grid NYC typical heating customer use", 83, "therms/month", "2024", "NGRID_PSC"),
    ("National Grid NYC typical heating customer use (2023 filing)", 97, "therms/month", "2023", "NGRID_2023_FILING"),
    ("National Grid NYC typical heating bill increase, Sep 1 2024", 30.18, "$/month", "2024", "NGRID_NEWS"),
    ("National Grid NYC typical heating bill increase, Sep 1 2024", 19.4, "%", "2024", "NGRID_PSC"),
    ("National Grid NYC typical heating bill increase, Apr 1 2025", 9.61, "$/month", "2025", "NGRID_NEWS"),
    ("National Grid NYC typical heating bill increase, Apr 1 2025", 5.1, "%", "2025", "NGRID_PSC"),
    ("National Grid NYC typical heating bill increase, Apr 1 2026", 22.09, "$/month", "2026", "NGRID_NEWS"),
    ("National Grid NYC typical heating bill increase, Apr 1 2026", 11.1, "%", "2026", "NGRID_PSC"),
    ("National Grid NYC residential heating minimum charge", 24.50, "$/month", "2026", "NGRID_DELIVERY"),
]

# National Grid NYC (Brooklyn Union Gas) typical heating bill, 83 therms/month, rebuilt from the
# Sep 2024 increase ($30.18 = 19.4% => pre-increase bill $155.57) plus each later dollar increase.
NGRID_TYPICAL_THERMS = 83
NGRID_PRE_SEP2024 = round(30.18 / 0.194, 2)
NGRID_BILLS = {  # period: typical monthly bill ($)
    "Before Sep 2024": NGRID_PRE_SEP2024,
    "Sep 2024 - Mar 2025": round(NGRID_PRE_SEP2024 + 30.18, 2),
    "Apr 2025 - Mar 2026": round(NGRID_PRE_SEP2024 + 30.18 + 9.61, 2),
    "Apr 2026 - Mar 2027": round(NGRID_PRE_SEP2024 + 30.18 + 9.61 + 22.09, 2),
}
# Calendar-2025 average (3 months at the Sep 2024 level, 9 at the Apr 2025 level), to match Con Edison's 2025 averages
NGRID_2025_AVG = round((3 * NGRID_BILLS["Sep 2024 - Mar 2025"] + 9 * NGRID_BILLS["Apr 2025 - Mar 2026"]) / 12, 2)

# ---------------------------------------------------------------------------
# Con Edison average monthly bills (average of 12 monthly bills in each year)
# year: (delivery, supply, surcharges, total)
# ---------------------------------------------------------------------------
CONED_BILLS = {
    ("Electric", "NYC", "280 kWh/month"): {
        2016: (47.80, 22.27, 5.31, 75.38), 2017: (48.21, 22.39, 5.33, 75.93), 2018: (49.58, 24.14, 5.05, 78.77),
        2019: (51.35, 21.94, 2.85, 76.14), 2020: (52.65, 24.75, 4.71, 82.11), 2021: (51.91, 27.15, 4.79, 83.85),
        2022: (56.85, 32.29, 5.05, 94.19), 2023: (58.60, 34.75, 5.26, 98.61), 2024: (70.69, 33.99, 6.07, 110.75),
        2025: (70.80, 35.98, 5.97, 112.75)},
    ("Electric", "NYC", "600 kWh/month"): {
        2016: (84.30, 47.74, 10.47, 142.51), 2017: (85.29, 47.97, 10.50, 143.76), 2018: (88.31, 51.71, 9.94, 149.96),
        2019: (92.18, 47.00, 5.23, 144.41), 2020: (94.67, 53.04, 9.16, 156.87), 2021: (92.60, 58.16, 9.34, 160.10),
        2022: (102.73, 69.21, 9.87, 181.81), 2023: (106.13, 74.47, 10.31, 190.91), 2024: (130.44, 72.83, 12.06, 215.33),
        2025: (129.69, 77.09, 11.77, 218.55)},
    ("Gas", "NYC", "1,000 therms/year (heating)"): {
        2016: (75.50, 25.76, 6.27, 107.53), 2017: (79.27, 40.37, 6.81, 126.45), 2018: (85.25, 49.27, 6.73, 141.25),
        2019: (90.23, 48.40, 0.99, 139.62), 2020: (95.23, 36.60, 5.56, 137.39), 2021: (109.31, 48.00, 6.46, 163.77),
        2022: (124.29, 65.92, 7.68, 197.89), 2023: (133.96, 66.22, 8.19, 208.37), 2024: (152.97, 49.18, 8.23, 210.38),
        2025: (167.01, 62.36, 8.15, 237.52)},
}

# ---------------------------------------------------------------------------
# Climate, Central Park (Jan..Dec)
# ---------------------------------------------------------------------------
CP_HDD_ACTUAL = [967.3, 825.9, 682.5, 349.7, 125.5, 13.6, 0.1, 0.7, 28.9, 237.9, 507.7, 801.1]  # avg 1991-92..2020-21
CP_MEAN_TEMP_F = [33.55, 35.72, 42.70, 53.54, 63.07, 71.94, 77.39, 76.00, 69.09, 57.81, 47.88, 38.87]  # avg 1991-2020


# ---- Flat-fee check (Kilowatch Fee Check) -------------------------------------------------------
# These two inputs come from Team 107's backtest on EIA RECS 2020 household microdata, as published
# with the Fee Check page. Unlike everything above, they are not transcribed from a published table,
# so they cannot be re-derived from this file.

# Spread of real New York apartments' electricity use around the model's estimate: the 25th and
# 75th percentiles of (actual / modelled) across 182 NY apartment renters with utility-billed usage.
FEE_SPREAD_P25 = 0.656
FEE_SPREAD_P75 = 1.209

# Typical floor area by bedroom count: weighted medians for New York apartment renters (0 = studio,
# 3 = three or more). Used when the tenant does not know their floor area.
APARTMENT_SQFT_BY_BEDROOMS = {0: 500, 1: 700, 2: 900, 3: 1100}
