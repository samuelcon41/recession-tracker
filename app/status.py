"""Status evaluation + category rollup, reimplementing the workbook's col-F
logic from threshold (col D) + direction (col E) — not screen-scraped formulas
(handoff §3). Also owns staleness: how old a value may be before the STALE
badge shows, which depends on the series' natural cadence.
"""
from datetime import datetime, date

# max age in days before a value is STALE, by fetcher key/prefix.
# NOTE: FRED dates observations by REFERENCE PERIOD (June jobs data carries
# asof 06-01 but releases in early July), so monthly thresholds must absorb
# release lag + month length: ~80d for one-month-lag series, ~100d for
# two-month-lag families (PCE, G.19, UMich-on-FRED).
STALE_AFTER = {
    "fred:CCSA": 18,                                    # weekly, 2-wk ref lag
    "fred:DRCCLACBS": 240,  # quarterly, ref-period dated, ~7-wk release lag
    "fred_yoy:IPN32221S": 120,  # NAICS-detail IP publishes 2-3 months late (Sam 2026-09-22)
    "gulf_output": 75,  # monthly STEO, dated the 1st of its month, lands ~1 wk after month-end; was 45 (Sam 2026-11-05)
    "fred:ICSA": 12, "fred:IC4WSA": 12, "fred:MORTGAGE30US": 12,
    "fred:UMCSENT": 100, "fred:PSAVERT": 100, "fred:HSN1F": 100,
    "fred:RSXFS": 80, "fred:EXHOSLUSM495S": 80, "fred:JTSJOL": 100,
    "fred:UNRATE": 80, "fred:SAHMREALTIME": 80, "fred:PERMIT": 80,
    "payrolls_change": 80,
    "nahb_hmi": 45, "hormuz_transits": 12, "gas_months": 45,
    "kalshi": 7, "kalshi_gas": 7, "kalshi_gdp": 7, "polymarket": 7,
    None: 60,  # manual/judgment rows nag after two months
}
DEFAULT_STALE = 4  # market + daily series

FOLK_PREFIX = "FOLK INDICATORS"  # seed category block added 2026-09-06


def is_scored(ind):
    """Folk rows (external, data-only) never feed the headline x/N count —
    they are color, not signal; the 45 scored rows keep their denominator."""
    return not str(ind["category"]).upper().startswith(FOLK_PREFIX)


def stale_after(fetcher):
    if fetcher in STALE_AFTER:
        return STALE_AFTER[fetcher]
    if fetcher and fetcher.startswith("fred_yoy:"):
        return 100  # monthly YoY series, reference-period dated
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
