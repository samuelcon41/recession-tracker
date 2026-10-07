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
import logging
import re

# judgment rows — never auto-written (handoff §1.3)
JUDGMENT = [
    r"strait.*status|hormuz.*status|strait of hormuz(?!.*transit)",
    r"guidance",
    r"challenger",
    # NY Fed HHDC aggregate has no FRED series; card delinquency is wired
    # (fred:DRCCLACBS) since 2026-09-22 on Sam's ruling
    r"household.*delinquen",
]

WIRING = [
    # folk indicators (external, data-only block; added 2026-09-06) — listed
    # first so the generic patterns below (retail sales, S&P) can't claim them
    (r"\bulta\b", "ulta_spy_rel"),
    (r"gulf crude output|pre-war", "gulf_output"),        # Phase 2, 2026-10-07
    (r"earnings cuts", "cuts_90d"),                       # trailing-90d ledger, 2026-10-07
    (r"credit card delinquen|DRCCLACBS", "fred:DRCCLACBS"),
    (r"cardboard|paperboard", "fred_yoy:IPN32221S"),
    (r"underwear", "fred_yoy:RSCCAS"),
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


def _redact(msg):
    """Strip API keys from error text before it can reach a log."""
    return re.sub(r"api_key=[^&\s'\"]+", "api_key=REDACTED", str(msg))


def run_fetcher(key):
    """Dispatch a fetcher key. Returns observation dict or None.

    EVERY dispatch path goes through the same try/except — a single failing
    source must degrade to None (stale badge), never abort the caller's loop
    (2026-07-21: a transient FRED 500 on the first series skipped the whole
    20-indicator FRED group because fred:/fred_yoy: returned before the try).
    """
    from . import market, fred, gas, portwatch, predmkt, oil
    from .. import cuts
    if key.startswith("fred:"):
        fn = lambda: fred.fetch(key.split(":", 1)[1])
    elif key.startswith("fred_yoy:"):
        fn = lambda: fred.fetch_yoy(key.split(":", 1)[1])
    else:
        fn = {
            "sp500": market.sp500, "vix": market.vix, "wti": market.wti,
            "brent": market.brent, "btc": market.btc, "rbob": market.rbob,
            "ulsd": market.ulsd, "crack_spread": market.crack_spread,
            "sp_drawdown": market.sp_drawdown, "xly_spy_rel": market.xly_spy_rel,
            "ulta_spy_rel": market.ulta_spy_rel,
            "payrolls_change": fred.payrolls_change,
            "gas_price": gas.gas_price, "gas_months": gas.gas_months,
            "hormuz_transits": portwatch.hormuz_transits,
            "kalshi": predmkt.kalshi, "kalshi_gas": predmkt.kalshi_gas,
            "kalshi_gdp": predmkt.kalshi_gdp, "polymarket": predmkt.polymarket,
            "nahb_hmi": gas.nahb_hmi,
            "gulf_output": oil.gulf_output_vs_prewar, "cuts_90d": cuts.fetch,
        }.get(key)
    if fn is None:
        return None
    try:
        return fn()
    except Exception as e:
        logging.getLogger("tracker.fetch").warning(
            "fetcher %s failed: %s: %s", key, type(e).__name__, _redact(e))
        return None
