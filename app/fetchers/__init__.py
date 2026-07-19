"""Fetcher registry + label wiring.

Indicator DEFINITIONS come from the seed workbook. The only thing code owns is
the mapping from a row's label to a data source. WIRING is ordered — first
match wins — so specific patterns (drawdown, 4-wk avg, duration clock) sit
above their generic cousins. Labels that match nothing stay manual and are
listed in the import report for explicit wiring later.

Every fetcher returns {'value': float, 'source': str, 'source_count': int,
'asof': 'YYYY-MM-DD'} or None on failure (caller keeps last good value; the
dashboard's STALE badge handles display — never write a guess).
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
    (r"months.*gas|gas.*≥|gas.*>=.*month", "gas_months"),
    (r"transits?|portwatch", "hormuz_transits"),
    (r"crack", "crack_spread"),
    (r"% ?from ATH|from ATH|drawdown", "sp_drawdown"),
    (r"S&P|SPX|GSPC", "sp500"),
    (r"VIX", "vix"),
    (r"WTI", "wti"),
    (r"brent", "brent"),
    (r"\bBTC\b|bitcoin", "btc"),
    (r"RBOB", "rbob"),
    (r"ULSD|diesel|heating oil", "ulsd"),
    (r"continuing claims|CCSA", "fred:CCSA"),
    (r"initial claims.*(4|four)[- ]?w|4[- ]?wk.*initial|IC4WSA", "fred:IC4WSA"),
    (r"initial claims|ICSA", "fred:ICSA"),
    (r"10.?Y.*3.?M|3.?mo.*10|T10Y3M", "fred:T10Y3M"),
    (r"10.?Y.*2.?Y|2s10s|2.?yr.*10|T10Y2Y", "fred:T10Y2Y"),
    (r"high.?yield|HY.?OAS|\bOAS\b|spread.*junk", "fred:BAMLH0A0HYM2"),
    (r"fed funds|federal funds|fed target|\bDFF\b", "fred:DFF"),
    (r"umich|michigan|consumer sentiment|UMCSENT", "fred:UMCSENT"),
    (r"mortgage", "fred:MORTGAGE30US"),
    (r"unemployment|UNRATE|\bU-?3\b", "fred:UNRATE"),
    (r"retail sales", "fred:RSXFS"),
    (r"existing home", "fred:EXHOSLUSM495S"),
    (r"new home", "fred:HSN1F"),
    (r"JOLTS|job openings", "fred:JTSJOL"),
    (r"NAHB|homebuilder|HMI", "nahb_hmi"),
    (r"kalshi", "kalshi"),
    (r"polymarket", "polymarket"),
    (r"recession (odds|probability|prob)|prediction market", "kalshi"),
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
    fn = {
        "sp500": market.sp500, "vix": market.vix, "wti": market.wti,
        "brent": market.brent, "btc": market.btc, "rbob": market.rbob,
        "ulsd": market.ulsd, "crack_spread": market.crack_spread,
        "sp_drawdown": market.sp_drawdown,
        "gas_price": gas.gas_price, "gas_months": gas.gas_months,
        "hormuz_transits": portwatch.hormuz_transits,
        "kalshi": predmkt.kalshi, "polymarket": predmkt.polymarket,
        "nahb_hmi": gas.nahb_hmi,
    }.get(key)
    if fn is None:
        return None
    try:
        return fn()
    except Exception:
        return None
