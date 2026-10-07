"""Trailing-90-day discretionary guidance-cut score.

Sam's rulings: 2026-09-22 (withheld outlook = 0.5), 2026-10-05 (non-US issuers
only with significant US market share), 2026-10-07 09:01 PDT ("1 90 Day, 2 5B
is good"): a TRAILING 90-DAY window instead of this-quarter resets, and
"major" = annual revenue >= $5B.

Scoring: a 2-source-verified CUT or WITHDRAWAL of forward guidance attributed
to consumer weakness / lower-income pressure / fuel prices / affordability /
demand softness, by a US-relevant name with >= $5B revenue = 1.0; a WITHHELD
or deferred outlook on those grounds = 0.5; rate-driven homebuilder cuts count
when demand language is present; raises, reiterations, initial outlooks, and
cuts blamed only on tariffs/FX/one-offs/execution = 0. Excluded events are
kept with score 0 and a reason so the audit trail survives.

Events live in meta `cut_events` (JSON). The row is recomputed daily by the
gas/NAHB job (fetcher key `cuts_90d`); the dashboard value therefore DECAYS as
events age past 90 days — that is the point of a trailing window.

CLI:  venv/bin/python -m app.cuts list
      venv/bin/python -m app.cuts add YYYY-MM-DD "Company" SCORE "note (sources)"
"""
import json
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import config, db

WINDOW_DAYS = 90
KEY = "cut_events"


def _today():
    return datetime.now(ZoneInfo(config.TZ)).date()


def events(c):
    return json.loads(db.get_meta(c, KEY, "[]") or "[]")


def add(date_s, company, score, note):
    datetime.strptime(date_s, "%Y-%m-%d")
    with db.conn() as c:
        evs = events(c)
        evs.append({"date": date_s, "company": company, "score": float(score), "note": note})
        evs.sort(key=lambda e: (e["date"], e["company"]))
        db.set_meta(c, KEY, json.dumps(evs))
        db.log(c, f"Cut event added: {company}", "manual", f"{date_s} score {score}: {note}")


def trailing(window=WINDOW_DAYS):
    cutoff = (_today() - timedelta(days=window)).isoformat()
    with db.conn() as c:
        evs = events(c)
    inc = [e for e in evs if e["date"] >= cutoff and e["score"] > 0]
    return sum(e["score"] for e in inc), inc


def fetch():
    total, inc = trailing()
    names = "; ".join(f"{e['company']} {e['date'][5:]} ({e['score']:g})" for e in inc) or "none in window"
    return {"value": float(total),
            "source": f"computed: trailing {WINDOW_DAYS}d verified cuts = {names}",
            "source_count": 1, "asof": _today().isoformat()}


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "list":
        with db.conn() as c:
            for e in events(c):
                print(f"{e['date']}  {e['score']:>4g}  {e['company']:<22} {e['note'][:90]}")
        total, inc = trailing()
        print(f"trailing {WINDOW_DAYS}d total: {total:g} ({len(inc)} events)")
    elif len(sys.argv) >= 6 and sys.argv[1] == "add":
        add(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]); print("added")
    else:
        print(__doc__)
