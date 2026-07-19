"""Status evaluation + category rollup, reimplementing the workbook's col-F
logic from threshold (col D) + direction (col E) — not screen-scraped formulas
(handoff §3). Also owns staleness: how old a value may be before the STALE
badge shows, which depends on the series' natural cadence.
"""
from datetime import datetime, date

# max age in days before a value is STALE, by fetcher key/prefix
STALE_AFTER = {
    "fred:CCSA": 10, "fred:ICSA": 10, "fred:IC4WSA": 10,          # weekly
    "fred:UMCSENT": 45, "fred:RSXFS": 45, "fred:EXHOSLUSM495S": 45,
    "fred:HSN1F": 45, "fred:JTSJOL": 55, "fred:UNRATE": 45,       # monthly
    "fred:SAHMREALTIME": 45, "fred:PSAVERT": 60, "fred:PERMIT": 45,
    "fred:MORTGAGE30US": 10, "payrolls_change": 45,
    "nahb_hmi": 45, "hormuz_transits": 12, "gas_months": 45,
    "kalshi": 7, "kalshi_gas": 7, "kalshi_gdp": 7, "polymarket": 7,
    None: 60,  # manual/judgment rows nag after two months
}
DEFAULT_STALE = 4  # market + daily series


def stale_after(fetcher):
    if fetcher in STALE_AFTER:
        return STALE_AFTER[fetcher]
    if fetcher and fetcher.startswith("fred_yoy:"):
        return 45  # monthly YoY series
    return DEFAULT_STALE


def age_days(asof):
    try:
        return (date.today() - datetime.strptime(asof[:10], "%Y-%m-%d").date()).days
    except Exception:
        return None


def evaluate(ind, obs):
    """-> 'TRIGGERED' | 'OK' | 'INFO' | 'NO DATA' for one indicator row."""
    if obs is None:
        return "NO DATA"
    if ind["direction"] is None or ind["threshold_num"] is None:
        return "INFO"
    if obs["value"] is None:
        return "INFO"  # textual judgment value; status is Sam's call
    v, t = obs["value"], ind["threshold_num"]
    # workbook stores some big thresholds as '2.0M' etc.; observations from
    # FRED arrive in raw units — _num() already normalized threshold_num.
    if ind["direction"] == "above":
        return "TRIGGERED" if v >= t else "OK"
    return "TRIGGERED" if v <= t else "OK"


def category_rollup(rows):
    """rows = [(indicator, obs, status)] -> ordered category summary with
    triggered counts, mirroring the workbook's summary block (rows ~9–16)."""
    cats, order = {}, []
    for ind, _obs, status in rows:
        cat = ind["category"]
        if cat not in cats:
            cats[cat] = {"total": 0, "triggered": 0}
            order.append(cat)
        cats[cat]["total"] += 1
        if status == "TRIGGERED":
            cats[cat]["triggered"] += 1
    out = []
    for cat in order:
        d = cats[cat]
        frac = d["triggered"] / d["total"] if d["total"] else 0
        d["level"] = ("HIGH" if frac >= 0.5 else
                      "ELEVATED" if frac >= 0.25 else "LOW")
        out.append((cat, d))
    return out
