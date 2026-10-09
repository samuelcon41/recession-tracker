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
import json
import re
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo

from . import config, db, status

WINDOWS = (30, 90)
FLAT_PCT = 0.01  # |change| under 1% of max(prior value, warn level) reads as flat


def value_at(c, iid, days_ago, now=None):
    cutoff = ((now or datetime.now(ZoneInfo(config.TZ)))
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


def row_trends(c, ind, now_obs, now=None):
    out = {}
    for w in WINDOWS:
        past = value_at(c, ind["id"], w, now)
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


def score_history(c):
    """Daily thesis-trend-score series (30-day window) from the day the
    tracker had 30 days of history; cached in meta `trend_score_daily`, with
    today recomputed on every call. Phase 2, 2026-10-08."""
    cache = json.loads(db.get_meta(c, "trend_score_daily", "{}") or "{}")
    first = c.execute("SELECT MIN(fetched_at) f FROM observations").fetchone()["f"]
    if not first:
        return []
    tz = ZoneInfo(config.TZ)
    d = (datetime.strptime(first[:10], "%Y-%m-%d") + timedelta(days=30)).date()
    today = datetime.now(tz).date()
    inds = [i for i in c.execute("SELECT * FROM indicators").fetchall()
            if status.is_scored(i) and i["direction"] in ("above", "below")]
    changed = False
    while d <= today:
        k = d.isoformat()
        if k not in cache or d == today:
            when = datetime.combine(d, time(23, 59, 59), tzinfo=tz)
            tally = {"for": 0, "against": 0, "flat": 0}
            for ind in inds:
                now_obs = value_at(c, ind["id"], 0, when)
                t = (row_trends(c, ind, now_obs, when) if now_obs else {}).get(30)
                if t and t["side"]:
                    tally[t["side"]] += 1
            cache[k] = tally
            changed = True
        d += timedelta(days=1)
    if changed:
        db.set_meta(c, "trend_score_daily", json.dumps(cache))
    return [{"date": k, **v} for k, v in sorted(cache.items())]


CROSSING_KEYS = {"brent": "brent-80", "gas_price": "gas-recross", "crack_spread": "crack-norm",
                 "fred:CCSA": "ccsa-2m", "sp_drawdown": "sp-minus-10"}


def events_for(c, ind, limit=30):
    """Dated events for one row's chart: hand entries (observation sources that
    start with 'manual'), alerts naming the row or its crossing rule, and
    non-auto Update Log rows that mention it."""
    label = ind["label"]
    ev, seen = [], set()
    for r in c.execute("SELECT asof, source FROM observations WHERE indicator_id=? "
                       "AND source LIKE 'manual%' ORDER BY fetched_at", (ind["id"],)):
        key = ("manual", r["asof"][:10])
        if key not in seen:
            seen.add(key)
            ev.append({"date": r["asof"][:10], "kind": "manual", "text": r["source"][:160]})
    for r in c.execute("SELECT fired_at, message FROM alerts WHERE message LIKE ? ORDER BY fired_at", (label + "%",)):
        ev.append({"date": r["fired_at"][:10], "kind": "alert", "text": r["message"][:160]})
    key = CROSSING_KEYS.get(ind["fetcher"])
    if key:
        for r in c.execute("SELECT fired_at, message FROM alerts WHERE key=? ORDER BY fired_at", (key,)):
            ev.append({"date": r["fired_at"][:10], "kind": "alert", "text": r["message"][:160]})
    needle = "%" + label[:28] + "%"
    for r in c.execute("SELECT date, title, note FROM update_log WHERE type<>'auto' AND (title LIKE ? OR note LIKE ?) "
                       "AND title NOT LIKE 'Manual entry:%' AND title NOT LIKE 'Manual corrective:%' ORDER BY id", (needle, needle)):
        ev.append({"date": r["date"][:10], "kind": "note", "text": (r["title"] + " — " + (r["note"] or ""))[:180]})
    ev.sort(key=lambda e: e["date"])
    return ev[-limit:]


def opp_cost_series(c):
    """Cash path vs holding the S&P since the sell-out, one point per S&P data
    date (level parsed from the drawdown row's source string)."""
    ind = c.execute("SELECT id FROM indicators WHERE fetcher='sp_drawdown'").fetchone()
    if not ind:
        return []
    cash0 = float(db.get_meta(c, "opp_cash_baseline", config.OPP_CASH_BASELINE))
    rate = float(db.get_meta(c, "opp_sgov_rate", config.OPP_SGOV_RATE))
    sell_ath = float(db.get_meta(c, "opp_ath_close", config.OPP_ATH_CLOSE))
    sellout = datetime.strptime(db.get_meta(c, "opp_sellout_date", config.OPP_SELLOUT_DATE), "%Y-%m-%d").date()
    out = []
    for p in series(c, ind["id"]):
        m = re.search(r"\^GSPC ([\d.]+)", p["source"] or "")
        if not m:
            continue
        level = float(m.group(1))
        days = (datetime.strptime(p["asof"], "%Y-%m-%d").date() - sellout).days
        cash = cash0 * (1 + rate) ** (days / 365)
        equity = cash0 * level / sell_ath
        out.append({"date": p["asof"], "sp": level, "cash": round(cash), "equity": round(equity), "edge": round(cash - equity)})
    return out


def all_trends(c, inds, latest_fn):
    """[(ind, obs, trends)] for a list of indicator rows."""
    return [(i, latest_fn(c, i["id"]), row_trends(c, i, latest_fn(c, i["id"])))
            for i in inds]
