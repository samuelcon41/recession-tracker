"""Kalshi + Polymarket recession odds. Data, not assessment (Sam's framing) —
the source string labels them as prediction-market prices.

Market identifiers are config-driven (.env KALSHI_SERIES / POLYMARKET_SLUG)
because contract tickers roll; defaults target the 2026 US-recession markets.
"""
import json
import os

import httpx

from .. import db


def _price_fraction(m):
    """Kalshi price as a fraction. The API dropped its integer-cent fields
    (last_price/yes_bid/yes_ask) in favor of *_dollars strings ~2026-07 —
    prefer those, keep the cent fields as a fallback for older responses."""
    lp, yb, ya = (m.get("last_price_dollars"), m.get("yes_bid_dollars"),
                  m.get("yes_ask_dollars"))
    if lp or yb:
        price = float(lp) if lp else None
        if not price and yb and ya:
            price = (float(yb) + float(ya)) / 2
        return price or None
    price = m.get("last_price") or m.get("yes_bid")
    if not price and m.get("yes_bid") is not None and m.get("yes_ask") is not None:
        price = (m["yes_bid"] + m["yes_ask"]) / 2
    return float(price) / 100 if price else None  # cents -> fraction


def _kalshi_market(ticker):
    """Price of one Kalshi market as a probability FRACTION (workbook units)."""
    if not ticker:
        return None
    r = httpx.get(f"https://api.elections.kalshi.com/trade-api/v2/markets/{ticker}",
                  timeout=20)
    r.raise_for_status()
    price = _price_fraction(r.json().get("market") or {})
    if not price:
        return None
    return {"value": round(price, 3),
            "source": f"Kalshi {ticker} (prediction market price)",
            "source_count": 1, "asof": db.today()}


def kalshi():
    # verified 2026-07-19: series KXRECSSNBER, year market KXRECSSNBER-26
    return _kalshi_market(os.environ.get("KALSHI_MARKET", "KXRECSSNBER-26"))


def kalshi_gdp():
    """The workbook's GDP-definition recession row. Kalshi lists no such
    market (verified 2026-09-22 across 40 pages of open events) — the row was
    RETIRED on Sam's ruling 2026-09-22 08:05 PDT; kept only so a future
    KALSHI_GDP_MARKET can revive it via the seed workbook."""
    return _kalshi_market(os.environ.get("KALSHI_GDP_MARKET", ""))


GAS_SERIES = "KXAAAGASM"  # monthly "Gas prices in the US in <Mon YYYY>?" strike ladder


def _pick_gas_market(strike=4.0):
    """Ticker of the earliest-closing OPEN market at `strike` in the monthly
    AAA-gas series — so the row rolls to the next month's contract the day the
    current one settles (auto-roll built on Sam's ruling 2026-09-22 08:05 PDT).
    Verified 2026-09-22: KXAAAGASM-26SEP30-4.00 'Will average gas prices be
    above $4.00?' at 99c. None when the strike is absent."""
    r = httpx.get("https://api.elections.kalshi.com/trade-api/v2/markets",
                  params={"series_ticker": GAS_SERIES, "status": "open",
                          "limit": 200}, timeout=20)
    r.raise_for_status()
    cands = [m for m in r.json().get("markets", [])
             if m.get("floor_strike") is not None
             and abs(float(m["floor_strike"]) - strike) < 1e-6]
    if not cands:
        return None
    return min(cands, key=lambda m: m.get("close_time") or "")["ticker"]


def kalshi_gas():
    """Monthly AAA-gas-above-$4 market. KALSHI_GAS_MARKET pins a ticker;
    otherwise the current month's $4.00 strike (KALSHI_GAS_STRIKE) is picked."""
    ticker = os.environ.get("KALSHI_GAS_MARKET") or _pick_gas_market(
        float(os.environ.get("KALSHI_GAS_STRIKE", "4.0")))
    return _kalshi_market(ticker)


def polymarket():
    # verified 2026-07-19 via gamma public-search
    slug = os.environ.get("POLYMARKET_SLUG", "us-recession-by-end-of-2026")
    r = httpx.get("https://gamma-api.polymarket.com/events",
                  params={"slug": slug}, timeout=20)
    r.raise_for_status()
    events = r.json()
    if not events:
        return None
    mkts = events[0].get("markets") or []
    if not mkts:
        return None
    prices = mkts[0].get("outcomePrices")
    if isinstance(prices, str):
        prices = json.loads(prices)
    if not prices:
        return None
    return {"value": round(float(prices[0]), 3),  # already a fraction
            "source": f"Polymarket '{slug}' (prediction market price)",
            "source_count": 1, "asof": db.today()}
