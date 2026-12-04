"""Write nyc_energy_baselines.xlsx: sourced NYC data tables plus a formula-driven baseline model."""
import os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
import source_data as S
import parameters as M
from build_database import ELEC_CONFIGS, GAS_CONFIGS, MONTHS, recs_keys

D = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(D, "nyc_energy_baselines.xlsx")
F = "Arial"
BLUE = Font(name=F, color="0000FF")
BLACK = Font(name=F, color="000000")
GREEN = Font(name=F, color="008000")
BOLD = Font(name=F, bold=True)
HDR = Font(name=F, bold=True, color="FFFFFF")
HDR_FILL = PatternFill("solid", fgColor="1F4E5A")
KEY_FILL = PatternFill("solid", fgColor="FFFF00")
TITLE = Font(name=F, bold=True, size=14)
NOTE = Font(name=F, italic=True, color="555555", size=9)

wb = Workbook()


def sheet(name, first=False):
    ws = wb.active if first else wb.create_sheet()
    ws.title = name
    return ws


def header(ws, row, labels, widths=None):
    for i, lab in enumerate(labels, 1):
        c = ws.cell(row=row, column=i, value=lab)
        c.font, c.fill = HDR, HDR_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = 32
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w


def put(ws, row, col, val, font=BLUE, fmt=None):
    c = ws.cell(row=row, column=col, value=val)
    c.font = font
    if fmt:
        c.number_format = fmt
    return c


# ---------------------------------------------------------------- Read Me
ws = sheet("Read Me", first=True)
ws.column_dimensions["A"].width = 115
lines = [
    ("New York City residential energy baselines: the \"similar homes\" database", TITLE),
    ("Built October 2026 for NYC's five boroughs from EIA, Con Edison, National Grid, NYS Department of Public Service and National Weather Service data.", BLACK),
    ("", BLACK),
    ("What is in each tab", BOLD),
    ("Sources: every publication used, with links.", BLACK),
    ("RECS_Peer_Basis: EIA RECS 2020 averages by housing type, size, household size, age, heating fuel and more. RECS publishes end-use detail for the", BLACK),
    ("   Northeast region, not NYC alone, so these rows set the shape of use; NYC climate, utilities and weather are applied on top. Upstate-only rows are removed.", BLACK),
    ("NYC_Reference: NYC utility figures (Con Edison typical usage and average bills; National Grid NYC typical heating use and bill increases).", BLACK),
    ("ConEd_Bills: Con Edison average monthly NYC residential bills 2016-2025 (electric at 280 and 600 kWh, gas heating at 1,000 therms/yr).", BLACK),
    ("NationalGrid_Bills: National Grid NYC (Brooklyn Union Gas) typical heating bill by rate period, rebuilt from the 2024 rate order.", BLACK),
    ("Climate: Central Park temperatures and degree days, and the monthly shares used to spread annual use over the year.", BLACK),
    ("Model_Inputs: the model's parameters, linked by formula to the data tabs, plus boroughs and their utilities. Blue cells are inputs you can change.", BLACK),
    ("Baseline_Monthly: expected monthly usage and bill for a typical-size NYC home: 4 housing types × 15 setups × 12 months, with Con Edison and National Grid gas prices.", BLACK),
    ("", BLACK),
    ("Boroughs and utilities", BOLD),
    ("Electricity: Con Edison in all five boroughs (PSEG Long Island serves the Rockaway Peninsula).", BLACK),
    ("Gas: Con Edison in Manhattan, the Bronx and parts of northern/western Queens; National Grid in Brooklyn, Staten Island and most of Queens.", BLACK),
    ("", BLACK),
    ("How the baseline works", BOLD),
    ("1. Start with RECS 2020 average energy per end use for the housing type (space heat, water heat, AC, refrigerator, everything else).", BLACK),
    ("2. Keep only the end uses on the bill (e.g. most NYC renters have heat and hot water supplied by the building, so neither is on their bills).", BLACK),
    ("3. Adjust heating and cooling to NYC's climate using the RECS mixed-humid climate row; electric main heat uses the RECS electric-heated-home ratio.", BLACK),
    ("4. Spread heating by Central Park heating degree days, cooling by cooling degree days, water heating with a mild winter bump, everything else evenly.", BLACK),
    ("5. Price with a fixed monthly charge plus a per-unit rate from 2025 Con Edison and National Grid NYC bills.", BLACK),
    ("The online calculator also adjusts for the user's floor area and household size (elasticities in Model_Inputs).", BLACK),
    ("", BLACK),
    ("Checks: a typical NYC apartment in a 5+ unit building (building heat, AC, no electric water heater) comes out at ~296 kWh/month; Con Edison's", BLACK),
    ("typical NYC customer uses 280. A gas-heated NYC house comes out at ~937 therms/yr; Con Edison's typical heating customer uses 1,000 and National Grid's 996 (83/month).", BLACK),
    ("", BLACK),
    ("Limits", BOLD),
    ("End-use detail comes from the Northeast survey sample, adjusted to NYC; NYC Open Data building benchmarking and NYSERDA ZIP-code usage data are not yet included.", BLACK),
    ("Rates are 2025 averages. National Grid's typical bill is rebuilt from reported increases; its fixed charge and Con Edison's $30 gas fixed charge are estimates.", BLACK),
    ("", BLACK),
    ("Colour key: blue = hard-coded input or source value; black = formula; green = formula pulling from another tab; yellow fill = key assumption.", NOTE),
]
for i, (t, f) in enumerate(lines, 1):
    ws.cell(row=i, column=1, value=t).font = f

# ---------------------------------------------------------------- Sources
ws = sheet("Sources")
header(ws, 1, ["Source ID", "Title", "Publisher", "Data year", "URL", "What it provides"], [20, 60, 34, 12, 70, 80])
for r, s in enumerate(S.SOURCES, 2):
    for c, v in enumerate(s, 1):
        put(ws, r, c, v, BLACK)
ws.freeze_panes = "A2"

# ---------------------------------------------------------------- RECS_Peer_Basis
ws = sheet("RECS_Peer_Basis")
cols = ["Group", "Segment", "Housing units (M)", "Site energy (MMBtu/household)", "Site energy (kBtu/sq ft)",
        "All energy ($/household)", "Electricity ($/household)", "Natural gas ($/gas household)",
        "Electricity total (kWh/yr)", "Elec space heat (kWh)", "Elec water heat (kWh)", "Elec AC (kWh)",
        "Elec refrigerators (kWh)", "Elec other (kWh)", "Gas total (ccf/yr)", "Gas space heat (ccf)",
        "Gas water heat (ccf)", "Gas other (ccf)",
        "Electricity (kWh/month)", "Gas total (therms/yr)", "Average floor area (sq ft)"]
header(ws, 1, cols, [18, 40] + [13] * 19)
# Northeast all-homes row first: it is the reference the NYC climate factors divide by.
keys = [("All", "All Northeast homes")] + recs_keys()
RECS_ROW = {}
for r, key in enumerate(keys, 2):
    RECS_ROW[key] = r
    a = S.CE1_2.get(key, (None,) * 4)
    b = S.CE2_7.get(key, (None,) * 2)
    c = S.CE4_7.get(key, (None,) * 10)
    put(ws, r, 1, key[0], BLACK); put(ws, r, 2, key[1], BLACK)
    for i, v in enumerate((*a, *b, *c)):
        put(ws, r, 3 + i, v if v is not None else "n/a", BLUE, "#,##0.0" if i in (0, 1, 2) else "#,##0")
    put(ws, r, 19, f'=IF(ISNUMBER(I{r}),I{r}/12,"n/a")', BLACK, "#,##0")
    put(ws, r, 20, f'=IF(ISNUMBER(O{r}),O{r}*Model_Inputs!$B$4,"n/a")', GREEN, "#,##0")
    put(ws, r, 21, f'=IF(AND(ISNUMBER(D{r}),ISNUMBER(E{r})),D{r}*1000/E{r},"n/a")', BLACK, "#,##0")
n = len(keys) + 3
ws.cell(row=n, column=1, value="Sources: columns C-F from RECS 2020 Table CE1.2; G-H from Table CE2.7; I-R from Table CE4.7 "
        "(averages per household using each end use). Geography: Northeast census region. n/a = withheld by EIA or not published.").font = NOTE
ws.cell(row=n + 1, column=1, value="Row 2 (all Northeast homes) is kept only as the denominator for the NYC climate factors. "
        "Upstate-only segments (cold climate, rural) and mobile homes are left out.").font = NOTE
ws.freeze_panes = "C2"

# ---------------------------------------------------------------- NYC_Reference
ws = sheet("NYC_Reference")
header(ws, 1, ["Metric", "Value", "Unit", "Data year", "Source ID"], [62, 12, 14, 10, 20])
for r, row in enumerate(S.NYC_REFERENCE, 2):
    put(ws, r, 1, row[0], BLACK); put(ws, r, 2, row[1], BLUE, "#,##0.00")
    put(ws, r, 3, row[2], BLACK); put(ws, r, 4, row[3], BLACK); put(ws, r, 5, row[4], BLACK)

# ---------------------------------------------------------------- ConEd_Bills
ws = sheet("ConEd_Bills")
header(ws, 1, ["Service", "Usage level", "Usage (units/month)", "Year", "Delivery ($)", "Supply ($)",
               "Surcharges ($)", "Total ($/month)", "All-in price ($/unit)"], [10, 26, 14, 8, 12, 12, 13, 14, 14])
USAGE = {"280 kWh/month": 280, "600 kWh/month": 600, "1,000 therms/year (heating)": 1000 / 12}
CON_ROW = {}
r = 2
for (svc, area, lvl), years in S.CONED_BILLS.items():
    for y, v in years.items():
        put(ws, r, 1, svc, BLACK); put(ws, r, 2, lvl, BLACK)
        put(ws, r, 3, USAGE[lvl], BLUE, "#,##0.0"); put(ws, r, 4, str(y), BLACK)
        for i, x in enumerate(v):
            put(ws, r, 5 + i, x, BLUE, "$#,##0.00")
        put(ws, r, 9, f"=H{r}/C{r}", BLACK, "$0.000")
        CON_ROW[(svc, lvl, y)] = r
        r += 1
ws.cell(row=r + 1, column=1, value="Source: Con Edison 'Average Monthly Electric Bills' and 'Average Monthly Gas Bills' "
        "(New York City; averages of 12 monthly bills each year).").font = NOTE
ws.freeze_panes = "A2"

# ---------------------------------------------------------------- NationalGrid_Bills
ws = sheet("NationalGrid_Bills")
header(ws, 1, ["Period", "Bill change ($/month)", "Typical heating bill ($/month)", "Typical use (therms/month)",
               "All-in price ($/therm)"], [26, 18, 22, 20, 18])
put(ws, 2, 1, "Size of Sep 2024 increase (%)", BLACK); put(ws, 2, 2, 0.194, BLUE, "0.0%")
put(ws, 3, 1, "Before Sep 2024", BLACK); put(ws, 3, 2, None); put(ws, 3, 3, "=B4/B2", BLACK, "$#,##0.00")
steps = [("Sep 2024 - Mar 2025", 30.18), ("Apr 2025 - Mar 2026", 9.61), ("Apr 2026 - Mar 2027", 22.09)]
for i, (lab, inc) in enumerate(steps):
    r = 4 + i
    put(ws, r, 1, lab, BLACK); put(ws, r, 2, inc, BLUE, "$#,##0.00")
    put(ws, r, 3, f"=C{r - 1}+B{r}", BLACK, "$#,##0.00")
put(ws, 8, 1, "Calendar 2025 average", BOLD); put(ws, 8, 3, "=(3*C4+9*C5)/12", BLACK, "$#,##0.00")
for r in (3, 4, 5, 6, 8):
    put(ws, r, 4, 83, BLUE, "#,##0"); put(ws, r, 5, f"=C{r}/D{r}", BLACK, "$0.000")
ws.cell(row=10, column=1, value="Sources: NYS DPS, Aug 15 2024 (19.4% / 5.1% / 11.1% total-bill increases for Brooklyn Union Gas, typical heating "
        "customer at 83 therms/month); dollar increases as reported by Brownstoner and amNY.").font = NOTE
ws.cell(row=11, column=1, value="The pre-increase bill is backed out as $30.18 / 19.4%. National Grid serves gas in Brooklyn, Staten Island and most of Queens.").font = NOTE

# ---------------------------------------------------------------- Climate
ws = sheet("Climate")
header(ws, 1, ["Month #", "Month", "Mean temp (°F)", "Days", "Mean temp (°C)", "σ month (°C)", "h (cooling)",
               "CDD est. (°F-days)", "HDD actual (°F-days)", "Heating share", "Cooling share",
               "Water-heat weight", "Water-heat share", "Flat share"],
       [8, 7, 12, 7, 12, 12, 11, 13, 13, 11, 11, 12, 12, 9])
days = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
for m in range(12):
    r = m + 2
    put(ws, r, 1, m + 1, BLACK); put(ws, r, 2, MONTHS[m], BLACK)
    put(ws, r, 3, S.CP_MEAN_TEMP_F[m], BLUE, "0.0"); put(ws, r, 4, days[m], BLUE, "0.00")
    put(ws, r, 5, f"=(C{r}-32)/1.8", BLACK, "0.00")
    put(ws, r, 6, f"=1.45-0.029*E{r}+0.0664*$C$17", BLACK, "0.000")
    put(ws, r, 7, f"=(E{r}-$C$18)/(F{r}*SQRT(D{r}))", BLACK, "0.000")
    put(ws, r, 8, f"=F{r}*D{r}^1.5*(G{r}/2+LN(EXP(-1.698*G{r})+EXP(1.698*G{r}))/(2*1.698))*1.8", BLACK, "#,##0.0")
    put(ws, r, 9, S.CP_HDD_ACTUAL[m], BLUE, "#,##0.0")
    put(ws, r, 10, f"=I{r}/SUM($I$2:$I$13)", BLACK, "0.0000")
    put(ws, r, 11, f"=H{r}/SUM($H$2:$H$13)", BLACK, "0.0000")
    put(ws, r, 12, f"=1+0.006*(AVERAGE($C$2:$C$13)-C{r})", BLACK, "0.000")
    put(ws, r, 13, f"=L{r}/SUM($L$2:$L$13)", BLACK, "0.0000")
    put(ws, r, 14, "=1/12", BLACK, "0.0000")
put(ws, 14, 2, "Total", BOLD)
for col in (8, 9, 10, 11, 13, 14):
    L = get_column_letter(col)
    put(ws, 14, col, f"=SUM({L}2:{L}13)", BLACK, "#,##0.00" if col in (10, 11, 13, 14) else "#,##0")
put(ws, 17, 2, "σ of monthly means (°C)", BLACK); put(ws, 17, 3, "=STDEVP(E2:E13)", BLACK, "0.000")
put(ws, 18, 2, "Base temp 65°F in °C", BLACK); put(ws, 18, 3, "=(65-32)/1.8", BLACK, "0.000")
notes = [
    "Mean temperatures: NWS Central Park monthly means averaged 1991-2020. HDD: NWS Central Park heating degree days averaged over the 1991-92 to 2020-21 seasons.",
    "CDD estimated from monthly means with the Erbs, Klein & Beckman (1983) method; the same method reproduces actual Central Park HDD within ~2%.",
    "Water-heat weight assumes about +/-13% seasonal swing (colder inlet water in winter).",
]
for i, t in enumerate(notes):
    ws.cell(row=20 + i, column=1, value=t).font = NOTE

# ---------------------------------------------------------------- Model_Inputs
ws = sheet("Model_Inputs")
for c, w in zip("ABCDEFGHIJKLMN", [36, 16, 34, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13]):
    ws.column_dimensions[c].width = w
ws["A1"] = "Model inputs (New York City)"; ws["A1"].font = TITLE
ws["A3"] = "Constants"; ws["A3"].font = BOLD
ne = RECS_ROW[("All", "All Northeast homes")]
eh = RECS_ROW[("Main heating fuel", "Electricity")]
mx = RECS_ROW[("Climate", "Mixed-humid (includes NYC)")]
const = [
    ("Therms per ccf of gas", 1.037, BLUE, "EIA average heat content, ~1,037 Btu/cu ft", "0.000"),
    ("Main electric heat factor", f"=RECS_Peer_Basis!J{eh}/RECS_Peer_Basis!J{ne}", GREEN, "Elec-heated homes' space heat / all homes using any electric space heat", "0.000"),
    ("NYC heating climate factor", f"=RECS_Peer_Basis!P{mx}/RECS_Peer_Basis!P{ne}", GREEN, "RECS mixed-humid (NYC's zone) gas space heat / Northeast average", "0.000"),
    ("NYC cooling climate factor", f"=RECS_Peer_Basis!L{mx}/RECS_Peer_Basis!L{ne}", GREEN, "RECS mixed-humid AC / Northeast average", "0.000"),
    ("Floor-area elasticity: heating", 0.6, BLUE, "Calculator only", "0.00"),
    ("Floor-area elasticity: cooling", 0.5, BLUE, "Calculator only", "0.00"),
    ("Floor-area elasticity: other uses", 0.35, BLUE, "Calculator only", "0.00"),
    ("Household-size elasticity: water heating", 0.5, BLUE, "Calculator only", "0.00"),
    ("Household-size elasticity: other uses", 0.35, BLUE, "Calculator only", "0.00"),
]
for i, (lab, val, font, note, fmt) in enumerate(const, 4):
    put(ws, i, 1, lab, BLACK); c = put(ws, i, 2, val, font, fmt); put(ws, i, 3, note, NOTE)
    if font is BLUE:
        c.fill = KEY_FILL

ws["A15"] = "Housing types (RECS 2020 averages per household using each end use)"; ws["A15"].font = BOLD
type_hdr = ["Key", "Label", "RECS segment", "Avg floor area (sq ft)", "Avg household size", "Elec heat (kWh)",
            "Elec water heat (kWh)", "Elec AC (kWh)", "Elec fridge (kWh)", "Elec other (kWh)",
            "Gas heat (therms)", "Gas water heat (therms)", "Gas other (therms)", "MMBtu per member (CE1.2)"]
for i, h in enumerate(type_hdr, 1):
    c = ws.cell(row=16, column=i, value=h); c.font, c.fill = HDR, HDR_FILL
    c.alignment = Alignment(wrap_text=True)
ws.row_dimensions[16].height = 44
TYPE_ROW = {}
for i, (k, name) in enumerate(M.TYPES.items()):
    r = 17 + i
    TYPE_ROW[k] = r
    rr = RECS_ROW[("Housing type", name)]
    put(ws, r, 1, k, BLACK); put(ws, r, 2, M.TYPE_SHORT[k], BLACK); put(ws, r, 3, name, BLACK)
    put(ws, r, 4, f"=RECS_Peer_Basis!U{rr}", GREEN, "#,##0")
    put(ws, r, 5, f"=RECS_Peer_Basis!D{rr}/N{r}", GREEN, "0.00")
    for j, col in enumerate("JKLMN"):
        put(ws, r, 6 + j, f"=RECS_Peer_Basis!{col}{rr}", GREEN, "#,##0")
    for j, col in enumerate("PQR"):
        put(ws, r, 11 + j, f"=RECS_Peer_Basis!{col}{rr}*$B$4", GREEN, "#,##0.0")
    put(ws, r, 14, S.CE1_2_MMBTU_PER_MEMBER[name], BLUE, "0.0")

ws["A23"] = "Utility rates (2025)"; ws["A23"].font = BOLD
for i, h in enumerate(["Key", "Utility", "Fuel", "Fixed ($/month)", "Price ($/unit)", "Basis"], 1):
    c = ws.cell(row=24, column=i, value=h); c.font, c.fill = HDR, HDR_FILL
c280 = CON_ROW[("Electric", "280 kWh/month", 2025)]
c600 = CON_ROW[("Electric", "600 kWh/month", 2025)]
g1000 = CON_ROW[("Gas", "1,000 therms/year (heating)", 2025)]
UT_ROW = {"coned_elec": 25, "coned_gas": 26, "ngrid_gas": 27}
put(ws, 25, 1, "coned_elec", BLACK); put(ws, 25, 2, "Con Edison", BLACK); put(ws, 25, 3, "Electric", BLACK)
put(ws, 25, 5, f"=(ConEd_Bills!H{c600}-ConEd_Bills!H{c280})/(600-280)", GREEN, "$0.0000")
put(ws, 25, 4, f"=ConEd_Bills!H{c280}-280*E25", GREEN, "$0.00")
put(ws, 25, 6, "Solved from 2025 average NYC bills at 280 and 600 kWh/month", NOTE)
put(ws, 26, 1, "coned_gas", BLACK); put(ws, 26, 2, "Con Edison", BLACK); put(ws, 26, 3, "Gas", BLACK)
c = put(ws, 26, 4, M.GAS_FIXED_CONED, BLUE, "$0.00"); c.fill = KEY_FILL
put(ws, 26, 5, f"=(ConEd_Bills!H{g1000}-D26)/ConEd_Bills!C{g1000}", GREEN, "$0.0000")
put(ws, 26, 6, "2025 average NYC heating bill (1,000 therms/yr) less an assumed fixed charge", NOTE)
put(ws, 27, 1, "ngrid_gas", BLACK); put(ws, 27, 2, "National Grid", BLACK); put(ws, 27, 3, "Gas", BLACK)
c = put(ws, 27, 4, M.GAS_FIXED_NGRID, BLUE, "$0.00"); c.fill = KEY_FILL
put(ws, 27, 5, "=(NationalGrid_Bills!C8-D27)/NationalGrid_Bills!D8", GREEN, "$0.0000")
put(ws, 27, 6, "2025 average typical heating bill (83 therms/month) less the residential heating minimum charge", NOTE)

ws["A29"] = "Boroughs"; ws["A29"].font = BOLD
for i, h in enumerate(["Key", "Borough", "Electric utility", "Gas utility", "Note"], 1):
    c = ws.cell(row=30, column=i, value=h); c.font, c.fill = HDR, HDR_FILL
bnotes = {"queens": "Gas: Con Edison in parts of northern/western Queens. Electric: PSEG Long Island on the Rockaway Peninsula."}
for i, (k, (lab, el, gas, _)) in enumerate(M.BOROUGHS.items()):
    r = 31 + i
    put(ws, r, 1, k, BLACK); put(ws, r, 2, lab, BLACK); put(ws, r, 3, "Con Edison", BLACK)
    put(ws, r, 4, "Con Edison" if gas == "coned" else "National Grid", BLACK); put(ws, r, 5, bnotes.get(k, ""), NOTE)

# ---------------------------------------------------------------- Baseline_Monthly
ws = sheet("Baseline_Monthly")
header(ws, 1, ["Housing type", "Bill", "Heat on this bill", "Water heat on this bill", "AC",
               "Gas cooking/dryer", "Month #", "Month", "Similar-home usage", "Unit",
               "Bill with Con Edison ($)", "Bill with National Grid gas ($)"],
       [12, 7, 10, 11, 6, 10, 8, 7, 14, 8, 15, 16])
MI = "Model_Inputs!"
r = 2
for t in M.TYPES:
    tr = TYPE_ROW[t]
    for bill, configs in (("elec", ELEC_CONFIGS), ("gas", GAS_CONFIGS)):
        for f in configs:
            for m in range(1, 13):
                cr = m + 1
                put(ws, r, 1, t, BLACK); put(ws, r, 2, bill, BLACK)
                put(ws, r, 3, f.get("heat", 0), BLUE); put(ws, r, 4, f.get("water", 0), BLUE)
                put(ws, r, 5, f.get("ac", "") if bill == "elec" else "", BLUE)
                put(ws, r, 6, f.get("cook", "") if bill == "gas" else "", BLUE)
                put(ws, r, 7, m, BLACK); put(ws, r, 8, MONTHS[m - 1], BLACK)
                if bill == "elec":
                    use = (f"=({MI}$I${tr}+{MI}$J${tr})*Climate!$N${cr}"
                           f"+E{r}*{MI}$H${tr}*{MI}$B$7*Climate!$K${cr}"
                           f"+D{r}*{MI}$G${tr}*Climate!$M${cr}"
                           f"+C{r}*{MI}$F${tr}*{MI}$B$5*{MI}$B$6*Climate!$J${cr}")
                    put(ws, r, 9, use, GREEN, "#,##0.0"); put(ws, r, 10, "kWh", BLACK)
                    put(ws, r, 11, f"={MI}$D$25+{MI}$E$25*I{r}", GREEN, "$#,##0.00")
                    put(ws, r, 12, "", BLACK)
                else:
                    use = (f"=C{r}*{MI}$K${tr}*{MI}$B$6*Climate!$J${cr}"
                           f"+D{r}*{MI}$L${tr}*Climate!$M${cr}"
                           f"+F{r}*{MI}$M${tr}*Climate!$N${cr}")
                    put(ws, r, 9, use, GREEN, "#,##0.0"); put(ws, r, 10, "therms", BLACK)
                    put(ws, r, 11, f"={MI}$D$26+{MI}$E$26*I{r}", GREEN, "$#,##0.00")
                    put(ws, r, 12, f"={MI}$D$27+{MI}$E$27*I{r}", GREEN, "$#,##0.00")
                r += 1
ws.freeze_panes = "A2"
ws.auto_filter.ref = f"A1:L{r - 1}"

wb.save(OUT)
print("saved", OUT, "baseline rows", r - 2)
