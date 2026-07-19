"""Kalshi + Polymarket recession odds. Data, not assessment (Sam's framing) —
the source string labels them as prediction-market prices.

Market identifiers are config-driven (.env KALSHI_SERIES / POLYMARKET_SLUG)
because contract tickers roll; defaults target the 2026 US-recession markets.
"""
import json
import os

import httpx

from .. import db


def kalshi():
    # verified 2026-07-19: series KXRECSSNBER, year market KXRECSSNBER-26
    # (currently no liquidity — returns None until it trades)
    ticker = os.environ.get("KALSHI_MARKET", "KXRECSSNBER-26")
    r = httpx.get(f"https://api.elections.kalshi.com/trade-api/v2/markets/{ticker}",
                  timeout=20)
    r.raise_for_status()
    m = r.json().get("market") or {}
    price = m.get("last_price") or m.get("yes_bid")
    if not price and m.get("yes_bid") is not None and m.get("yes_ask") is not None:
        price = (m["yes_bid"] + m["yes_ask"]) / 2
    if not price:
        return None
    return {"value": float(price),  # cents = probability %
            "source": f"Kalshi {ticker} (prediction market price)",
            "source_count": 1, "asof": db.today()}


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
    return {"value": round(float(prices[0]) * 100, 1),
            "source": f"Polymarket '{slug}' (prediction market price)",
            "source_count": 1, "asof": db.today()}
