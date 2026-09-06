"""Exchange-priced data via yfinance, with independent confirmation feeds.

Two-source rule (handoff §1.2): when Yahoo and a second feed agree within
tolerance, source_count=2 and the value renders clean; otherwise ⚑1.
Disagreement resolves to Yahoo (confirmation, not arbitration). The handoff
suggested Stooq, but its CSV endpoints died (404/JS-walled, verified
2026-07-19) — replaced with: CoinGecko for BTC, Cboe's official delayed quote
for VIX, FRED's SP500 series (needs the key) for the S&P. Futures (WTI, Brent,
RBOB, ULSD) have no good free second feed and honestly wear the ⚑1.
"""
import httpx
import yfinance as yf

TOL = 0.005  # 0.5 % agreement tolerance
UA = {"User-Agent": "Mozilla/5.0 (recession-tracker; personal)"}


def _yahoo(symbol):
    h = yf.Ticker(symbol).history(period="5d", interval="1d")
    if h.empty:
        return None
    ts = h.index[-1]
    return round(float(h["Close"].iloc[-1]), 2), ts.strftime("%Y-%m-%d")


def _confirm(symbol):
    """-> (value, feed_name) from an independent source, or None."""
    try:
        if symbol == "BTC-USD":
            r = httpx.get("https://api.coingecko.com/api/v3/simple/price",
                          params={"ids": "bitcoin", "vs_currencies": "usd"},
                          timeout=15)
            return float(r.json()["bitcoin"]["usd"]), "CoinGecko"
        if symbol == "^VIX":
            r = httpx.get("https://cdn.cboe.com/api/global/delayed_quotes/"
                          "quotes/_VIX.json", timeout=15, headers=UA)
            return float(r.json()["data"]["current_price"]), "Cboe"
        if symbol == "^GSPC":
            from . import fred
            obs = fred.fetch("SP500")
            if obs:
                return obs["value"], "FRED SP500"
    except Exception:
        pass
    return None


def quote(symbol, name):
    y = _yahoo(symbol)
    if y is None:
        return None
    val, asof = y
    s = _confirm(symbol)
    if s and abs(s[0] - val) / val <= TOL:
        return {"value": val, "source": f"Yahoo Finance + {s[1]} ({name})",
                "source_count": 2, "asof": asof}
    return {"value": val, "source": f"Yahoo Finance ({name})",
            "source_count": 1, "asof": asof}


def sp500():
    return quote("^GSPC", "^GSPC")


def vix():
    return quote("^VIX", "^VIX")


def wti():
    return quote("CL=F", "WTI CL=F")


def brent():
    return quote("BZ=F", "Brent BZ=F")


def btc():
    return quote("BTC-USD", "BTC-USD")


def rbob():
    return quote("RB=F", "RBOB RB=F")


def ulsd():
    return quote("HO=F", "ULSD HO=F")


def crack_spread():
    """3-2-1 crack = (2×RBOB×42 + 1×ULSD×42 − 3×WTI) / 3, $/bbl (handoff §4)."""
    parts = {k: quote(s, k) for k, s in
             [("RBOB", "RB=F"), ("ULSD", "HO=F"), ("WTI", "CL=F")]}
    if any(v is None for v in parts.values()):
        return None
    rb, ho, cl = (parts[k]["value"] for k in ("RBOB", "ULSD", "WTI"))
    val = (2 * rb * 42 + 1 * ho * 42 - 3 * cl) / 3
    return {"value": round(val, 2),
            "source": "computed(exchange): 2×RBOB + 1×ULSD − 3×WTI, Yahoo Finance",
            "source_count": min(p["source_count"] for p in parts.values()),
            "asof": max(p["asof"] for p in parts.values())}


def _rel_vs_spy(sym):
    """`sym` vs SPY ~30-calendar-day relative return, as a fraction."""
    from datetime import timedelta
    rets, last = {}, None
    for s in (sym, "SPY"):
        h = yf.Ticker(s).history(period="3mo", interval="1d")
        if h.empty or len(h) < 15:
            return None
        cutoff = h.index[-1] - timedelta(days=30)
        base = h[h.index <= cutoff]
        if base.empty:
            return None
        rets[s] = float(h["Close"].iloc[-1]) / float(base["Close"].iloc[-1]) - 1
        last = h.index[-1]
    return {"value": round(rets[sym] - rets["SPY"], 4),
            "source": f"computed: {sym} vs SPY 30-day relative, Yahoo Finance",
            "source_count": 1,
            "asof": last.strftime("%Y-%m-%d")}


def xly_spy_rel():
    """Consumer-discretionary underperformance signal (workbook row)."""
    return _rel_vs_spy("XLY")


def ulta_spy_rel():
    """Folk 'lipstick indicator' proxy — Sam tracks Ulta specifically (added
    2026-09-06 07:05 PDT). Direction is contested (cheap-cosmetics resilience
    vs the 2024-25 read of Ulta softness as consumer stress), so the row is
    informational: no threshold, never triggers."""
    return _rel_vs_spy("ULTA")


def sp_drawdown():
    """% from ATH close. ATH constant comes from meta (seed workbook)."""
    from .. import config, db
    q = sp500()
    if q is None:
        return None
    with db.conn() as c:
        ath = float(db.get_meta(c, "opp_ath_close", config.OPP_ATH_CLOSE))
        ath_date = db.get_meta(c, "opp_ath_date", config.OPP_ATH_DATE)
    val = (q["value"] / ath - 1) * 100
    return {"value": round(val, 2),
            "source": f"computed: ^GSPC {q['value']:.2f} vs ATH {ath} ({ath_date})",
            "source_count": q["source_count"], "asof": q["asof"]}
