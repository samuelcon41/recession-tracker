"""Trend view — Sam's ruling 2026-10-06 21:09 PDT: no binary falsifier
rulings; every row shows its 30- and 90-day direction scored FOR or AGAINST
the thesis, and the headline carries a thesis trend score. No threshold is
built in (ruling D): Sam decides when enough is enough from the data.

Semantics: a row's `direction` says which side of its threshold warns
('above'/'below'). Moving TOWARD that side = FOR the thesis (recession risk
rising); away = AGAINST; under FLAT_PCT = flat. Rows with no direction
(prediction markets, folk block, INFO rows) get an arrow but no side.
Comparisons use fetched_at — what the dashboard showed N days ago — so a
monthly series reads flat until its next print lands.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import config, status

WINDOWS = (30, 90)
FLAT_PCT = 0.01  # |change| under 1% of the earlier value reads as flat


def value_at(c, iid, days_ago):
    cutoff = (datetime.now(ZoneInfo(config.TZ))
              - timedelta(days=days_ago)).isoformat(timespec="seconds")
    return c.execute(
        "SELECT value, asof, fetched_at FROM observations "
        "WHERE indicator_id=? AND value IS NOT NULL AND fetched_at <= ? "
        "ORDER BY fetched_at DESC, id DESC LIMIT 1", (iid, cutoff)).fetchone()


def side(ind, delta):
    if ind["direction"] not in ("above", "below"):
        return None
    if delta == 0:
        return "flat"
    return "for" if ((delta > 0) == (ind["direction"] == "above")) else "against"


def row_trends(c, ind, now_obs):
    out = {}
    for w in WINDOWS:
        past = value_at(c, ind["id"], w)
        if not now_obs or now_obs["value"] is None or past is None:
            out[w] = None
            continue
        delta = now_obs["value"] - past["value"]
        base = abs(past["value"]) or abs(now_obs["value"]) or 1.0
        pct = delta / base
        s = side(ind, delta)
        if s in ("for", "against") and abs(pct) < FLAT_PCT:
            s = "flat"
        out[w] = {"delta": delta, "pct": pct,
                  "arrow": "▲" if delta > 0 else "▼" if delta < 0 else "→",
                  "side": s, "past": past["value"], "past_asof": past["asof"]}
    return out


def score(pairs, window=30):
    """pairs = [(indicator, trends)] -> for/against/flat counts over the
    scored, thresholded rows (folk + informational rows excluded)."""
    tally = {"for": 0, "against": 0, "flat": 0, "n": 0}
    for ind, tr in pairs:
        if not status.is_scored(ind) or ind["direction"] not in ("above", "below"):
            continue
        t = (tr or {}).get(window)
        if not t or t["side"] is None:
            continue
        tally[t["side"]] += 1
        tally["n"] += 1
    return tally


def all_trends(c, inds, latest_fn):
    """[(ind, obs, trends)] for a list of indicator rows."""
    return [(i, latest_fn(c, i["id"]), row_trends(c, i, latest_fn(c, i["id"])))
            for i in inds]
