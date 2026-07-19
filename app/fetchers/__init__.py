"""Fetcher registry + label wiring.

Indicator DEFINITIONS come from the seed workbook. The only thing code owns is
the mapping from a row's label to a data source. WIRING is ordered — first
match wins — so specific patterns sit above their generic cousins. Patterns
were tuned against the real workbook's labels (2026-07-19). Labels that match
nothing stay manual and are listed in the import report for explicit wiring
later (in the real workbook that is: NY Fed Recession Probability, ISM PMIs,
Conference Board LEI + Confidence, Shiller CAPE, % Carrying CC Balance — all
sources without free programmatic feeds).

Every fetcher returns {'value': float, 'source': str, 'source_count': int,
'asof': 'YYYY-MM-DD'} or None on failure (caller keeps last good value; the
dashboard's STALE badge handles display — never write a guess). Values are in
the SOURCE's native units; the per-indicator `scale` calibrated at import
converts them to the workbook's units.
"""
import re

# judgment rows — never auto-written (handoff §1.3)
JUDGMENT = [
    r"strait.*status|hormuz.*status|strait of hormuz(?!.*transit)",
    r"guidance",
    r"challenger",
    r"delinquen",
]

WIRING = [
    (r"months.*gas|gas.*≥.*month|gas.*>=.*month", "gas_months"),
    (r"transits?|portwatch", "hormuz_transits"),
    (r"crack", "crack_spread"),
    (r"% ?from ATH|from ATH|all.?time high|drawdown", "sp_drawdown"),
    (r"VIX", "vix"),
    (r"WTI", "wti"),
    (r"brent", "brent"),
    (r"\bBTC\b|bitcoin", "btc"),
    (r"RBOB", "rbob"),
    (r"ULSD|diesel|heating oil", "ulsd"),
    (r"sahm", "fred:SAHMREALTIME"),
    (r"non.?farm|payrolls", "payrolls_change"),
    (r"continuing.*claims|CCSA", "fred:CCSA"),
    (r"initial.*claims.*4|4.?wk.*claims|IC4WSA", "fred:IC4WSA"),
    (r"initial.*claims|jobless.*claims|ICSA", "fred:ICSA"),
    (r"10.?Y.*3.?M|T10Y3M", "fred:T10Y3M"),
    (r"10.?Y.*2.?Y|2s10s|T10Y2Y", "fred:T10Y2Y"),
    (r"investment.?grade", "fred:BAMLC0A0CM"),
    (r"high.?yield|HY.?OAS|\bOAS\b", "fred:BAMLH0A0HYM2"),
    (r"fed funds|federal funds|\bDFF\b", "fred:DFF"),
    (r"umich|michigan|UMCSENT", "fred:UMCSENT"),
    (r"mortgage", "fred:MORTGAGE30US"),
    (r"unemployment|UNRATE|\bU-?3\b", "fred:UNRATE"),
    (r"fertilizer", "fred_yoy:WPU0652"),
    (r"real retail", "fred_yoy:RRSFS"),
    (r"retail sales", "fred:RSXFS"),
    (r"personal spending", "fred_yoy:PCEC96"),
    (r"credit card debt|revolving", "fred_yoy:REVOLSL"),
    (r"saving rate", "fred:PSAVERT"),
    (r"building permit", "fred:PERMIT"),
    (r"existing home", "fred:EXHOSLUSM495S"),
    (r"new home", "fred:HSN1F"),
    (r"JOLTS|job openings", "fred:JTSJOL"),
    (r"NAHB|homebuilder|housing market index", "nahb_hmi"),
    (r"XLY", "xly_spy_rel"),
    (r"kalshi.*gas", "kalshi_gas"),
    (r"kalshi.*nber", "kalshi"),
    (r"kalshi", "kalshi_gdp"),
    (r"polymarket", "polymarket"),
    (r"S&P|SPX|GSPC", "sp500"),
    (r"\bgas(oline)?\b|AAA", "gas_price"),
]


def wire_label(label):
    for pat in JUDGMENT:
        if re.search(pat, label, re.I):
            return None
    for pat, key in WIRING:
        if re.search(pat, label, re.I):
            return key
    return None


def run_fetcher(key):
    """Dispatch a fetcher key. Returns observation dict or None."""
    from . import market, fred, gas, portwatch, predmkt
    if key.startswith("fred:"):
        return fred.fetch(key.split(":", 1)[1])
    if key.startswith("fred_yoy:"):
        return fred.fetch_yoy(key.split(":", 1)[1])
    fn = {
        "sp500": market.sp500, "vix": market.vix, "wti": market.wti,
        "brent": market.brent, "btc": market.btc, "rbob": market.rbob,
        "ulsd": market.ulsd, "crack_spread": market.crack_spread,
        "sp_drawdown": market.sp_drawdown, "xly_spy_rel": market.xly_spy_rel,
        "payrolls_change": fred.payrolls_change,
        "gas_price": gas.gas_price, "gas_months": gas.gas_months,
        "hormuz_transits": portwatch.hormuz_transits,
        "kalshi": predmkt.kalshi, "kalshi_gas": predmkt.kalshi_gas,
        "kalshi_gdp": predmkt.kalshi_gdp, "polymarket": predmkt.polymarket,
        "nahb_hmi": gas.nahb_hmi,
    }.get(key)
    if fn is None:
        return None
    try:
        return fn()
    except Exception:
        return None
