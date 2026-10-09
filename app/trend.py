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

from . import config, db, status

WINDOWS = (30, 90)
FLAT_PCT = 0.01  # |change| under 1% of max(prior value, warn level) reads as flat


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
        # percent is relative to the LARGER of the prior value and the warn
        # level: a near-zero prior (Sahm -0.07 -> 0.0) would otherwise read
        # +100%; against its 0.5 trigger it is +14% of the way there
        base = max(abs(past["value"]), abs(ind["threshold_num"] or 0)) or abs(now_obs["value"]) or 1.0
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


FALSIFIERS = [
    ("F1 — guidance cuts on consumer/gas grounds (bar: ≥3)", ["cuts_90d"]),
    ("F2 — real spending holds (retail YoY > 0 and spending YoY > 1%)", ["fred_yoy:RRSFS", "fred_yoy:PCEC96"]),
    ("F3 — household delinquency flat/down two quarters", ["label:Total Household Debt Delinquency"]),
    ("F4 — fear fades while gas > $4 (UMich > 60)", ["fred:UMCSENT", "gas_price"]),
    ("F5 — gas-side clock (starts when Gulf output ≥ 95% of Feb for 2 months)", ["gulf_output", "gas_price"]),
    ("F6 — labor absorbs the layoff wave", ["fred:UNRATE", "fred:CCSA", "payrolls_change", "fred:SAHMREALTIME", "fred:IC4WSA"]),
]


def falsifiers_for(ind):
    keys = {ind["fetcher"], "label:" + ind["label"]}
    return [name for name, ks in FALSIFIERS if keys & set(ks)]


def series(c, iid, days=None):
    """One point per data date (asof): the LAST observation written for that
    date — the 13:05 close for market rows (or today's latest intraday), the
    latest revision for a reference-period series. Trends dashboard, 2026-10-08."""
    rows = c.execute(
        "SELECT asof, value, source, fetched_at FROM observations "
        "WHERE indicator_id=? AND value IS NOT NULL "
        "ORDER BY asof ASC, fetched_at ASC, id ASC", (iid,)).fetchall()
    last = {}
    for r in rows:
        last[r["asof"][:10]] = r
    pts = [{"asof": k, "value": r["value"], "source": r["source"], "fetched_at": r["fetched_at"]}
           for k, r in sorted(last.items())]
    if days:
        cutoff = (datetime.now(ZoneInfo(config.TZ)) - timedelta(days=days)).strftime("%Y-%m-%d")
        pts = [p for p in pts if p["asof"] >= cutoff]
    return pts


def guide_text(c, ind):
    """Same resolution as the /guide page: workbook guide, then supplement, then the seed note."""
    import json
    from . import guide_supplement
    wb = json.loads(db.get_meta(c, "indicator_guide", "{}") or "{}")
    return wb.get(ind["label"]) or guide_supplement.lookup(ind["label"]) or ind["seed_note"] or ""


def all_trends(c, inds, latest_fn):
    """[(ind, obs, trends)] for a list of indicator rows."""
    return [(i, latest_fn(c, i["id"]), row_trends(c, i, latest_fn(c, i["id"])))
            for i in inds]
