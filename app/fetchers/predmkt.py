"""Kalshi + Polymarket recession odds. Data, not assessment (Sam's framing) —
the source string labels them as prediction-market prices.

Market identifiers are config-driven (.env KALSHI_SERIES / POLYMARKET_SLUG)
because contract tickers roll; defaults target the 2026 US-recession markets.
"""
import json
import os

import httpx

from .. import db


def _kalshi_market(ticker):
    """Price of one Kalshi market as a probability FRACTION (workbook units)."""
    if not ticker:
        return None
    r = httpx.get(f"https://api.elections.kalshi.com/trade-api/v2/markets/{ticker}",
                  timeout=20)
    r.raise_for_status()
    m = r.json().get("market") or {}
    price = m.get("last_price") or m.get("yes_bid")
    if not price and m.get("yes_bid") is not None and m.get("yes_ask") is not None:
        price = (m["yes_bid"] + m["yes_ask"]) / 2
    if not price:
        return None
    return {"value": round(float(price) / 100, 3),  # cents -> fraction
            "source": f"Kalshi {ticker} (prediction market price)",
            "source_count": 1, "asof": db.today()}


def kalshi():
    # verified 2026-07-19: series KXRECSSNBER, year market KXRECSSNBER-26
    # (currently no liquidity — returns None until it trades)
    return _kalshi_market(os.environ.get("KALSHI_MARKET", "KXRECSSNBER-26"))


def kalshi_gdp():
    """The workbook's GDP-definition recession row (2 consecutive negative
    quarters). Ticker unknown until identified — set KALSHI_GDP_MARKET."""
    return _kalshi_market(os.environ.get("KALSHI_GDP_MARKET", ""))


def kalshi_gas():
    """Monthly AAA-gas-above-$4 market. Set KALSHI_GAS_MARKET when found."""
    return _kalshi_market(os.environ.get("KALSHI_GAS_MARKET", ""))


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
