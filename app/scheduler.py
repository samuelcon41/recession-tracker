"""APScheduler wiring (handoff §5) + the refresh core.

Refresh discipline:
  - fetch failure -> no write; the last good value keeps its original date and
    the dashboard shows a STALE badge (never write a guess)
  - a value is written only when it or its as-of date changed (delta-only)
  - each run that changed anything appends ONE Update Log row
"""
import logging
import math
import sqlite3

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from . import config, db, alerts, registry, status
from .fetchers import run_fetcher

MARKET = {"sp500", "vix", "wti", "brent", "btc", "rbob", "ulsd",
          "crack_spread", "sp_drawdown", "xly_spy_rel", "ulta_spy_rel"}
GAS = {"gas_price", "gas_months", "nahb_hmi", "gulf_output", "cuts_90d"}  # 06:00 daily
PORT = {"hormuz_transits"}
# kalshi_gdp/kalshi_gas no-op until their .env tickers are set, but they
# belong here so they start fetching the moment tickers land
PRED = {"kalshi", "kalshi_gdp", "kalshi_gas", "polymarket"}
# order matters: raw prices before values computed from them
PRIORITY = ["sp500", "rbob", "ulsd", "wti", "gas_price"]


def _ordered(inds):
    return sorted(inds, key=lambda i: (
        PRIORITY.index(i["fetcher"]) if i["fetcher"] in PRIORITY else 99))


def refresh(group_name, keys=None, is_close=0):
    """Fetch every wired indicator in `keys` (None = all wired)."""
    changes, flips = [], []
    with db.conn() as c:
        inds = c.execute(
            "SELECT * FROM indicators WHERE fetcher IS NOT NULL").fetchall()
    for ind in _ordered(inds):
        f = ind["fetcher"]
        # the 'fred' group key covers fred:*, fred_yoy:* and the PAYEMS-based
        # payrolls fetcher — everything that lands with FRED's overnight cycle
        in_fred_group = keys is not None and "fred" in keys and (
            f.startswith("fred") or f == "payrolls_change")
        if keys is not None and f not in keys and not in_fred_group:
            continue
        try:
            obs = run_fetcher(f)
        except Exception as e:
            # run_fetcher contains failures itself; this guards fetchers added
            # outside its dispatch so one source can never abort the group
            logging.getLogger("tracker.refresh").warning(
                "%s: %s raised %s", group_name, f, type(e).__name__)
            obs = None
        if obs is None:
            continue  # stale badge handles it; never write a guess
        if obs["value"] is None or not math.isfinite(obs["value"]):
            # a NaN survives every arithmetic step below but binds as NULL in
            # sqlite, so it dies on the observations CHECK constraint and
            # aborts the whole group run (seen 2x from Yahoo, 2026-07-29)
            logging.getLogger("tracker.refresh").warning(
                "%s: %s returned non-finite value %r — skipped",
                group_name, f, obs["value"])
            continue
        if is_close and f == "sp_drawdown" and obs.get("level"):
            # record CLOSE highs only; a new high re-bases the -10/-20/-30
            # tranches (Deployment Triggers Rule 2: the ACTUAL all-time high)
            from .fetchers import market
            if market.record_close_high(obs["level"], obs["asof"]):
                obs = run_fetcher(f) or obs  # recompute vs the new anchor
        scale = ind["scale"]
        if not ind["calibrated"] and obs["value"] not in (None, 0):
            # source unreachable at import time (e.g. FRED pre-key) — lock the
            # unit scale now, on this first successful fetch
            with db.conn() as c:
                scale = registry.calibrate_indicator(c, ind, obs["value"])
        val = obs["value"] * scale
        val = round(val, 6) if abs(val) < 1e6 else round(val, 2)
        with db.conn() as c:
            last = db.latest(c, ind["id"])
            if last and obs["asof"] < last["asof"][:10]:
                continue  # never regress: a lagging feed (e.g. FRED's delayed
                # UMCSENT) must not overwrite newer data already recorded
            changed = (last is None or last["value"] != val
                       or last["asof"] != obs["asof"])
            if changed or is_close:
                old_status = status.evaluate(ind, last)
                db.record(c, ind["id"], value=val,
                          source=obs["source"],
                          source_count=obs["source_count"],
                          asof=obs["asof"], is_close=is_close)
                new_status = status.evaluate(ind, db.latest(c, ind["id"]))
                if changed:
                    old_v = last["value"] if last else None
                    changes.append(f"{ind['label']}: {old_v} → {val}")
                if old_status != new_status:
                    flips.append((ind["label"], old_status, new_status))
    with db.conn() as c:
        alerts.evaluate(c, flips)
        if changes:
            db.log(c, f"Auto-refresh ({group_name})", "auto",
                   f"{len(changes)} updated: " + "; ".join(changes)[:1500])
    return changes


def seed_watch():
    """First-boot helper: import the seed workbook the moment it appears,
    then run the full first refresh so the stale cells self-heal (§7)."""
    with db.conn() as c:
        n = c.execute("SELECT COUNT(*) n FROM indicators").fetchone()["n"]
    if n or not registry.seed_present():
        return
    try:
        registry.import_seed()
    except (RuntimeError, sqlite3.Error):
        return
    refresh("first import — full sweep")


def nightly_snapshot():
    """05:45 — xlsx snapshot to the Claude Drive exports folder (Backblaze'd)
    + SQLite copy into data/backups, keep 30 days of each."""
    from . import export
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = db.today()
    try:
        if registry.seed_present():
            export.build(log_row=False)  # -> Claude Drive exports (or local)
    except Exception:
        pass
    with db.conn() as c:  # consistent online copy
        c.execute("VACUUM INTO ?", (str(config.BACKUP_DIR / f"tracker-{stamp}.db"),))
    # prune local DB copies only — Claude Drive files are never hard-deleted
    snaps = sorted(p for p in config.BACKUP_DIR.iterdir() if p.suffix == ".db")
    for p in snaps[:-30]:
        p.unlink()


def start():
    tz = config.TZ
    s = BackgroundScheduler(timezone=tz)
    s.add_job(lambda: refresh("market", MARKET),
              CronTrigger(day_of_week="mon-fri", hour="6-12", minute="0,30", timezone=tz))
    s.add_job(lambda: refresh("market close", MARKET, is_close=1),
              CronTrigger(day_of_week="mon-fri", hour=13, minute=5, timezone=tz))
    s.add_job(lambda: refresh("FRED daily", {"fred"}),
              CronTrigger(hour=6, minute=0, timezone=tz))
    s.add_job(lambda: refresh("gas/NAHB daily", GAS),
              CronTrigger(hour=6, minute=0, timezone=tz))
    s.add_job(lambda: refresh("PortWatch daily", PORT),
              CronTrigger(hour=6, minute=10, timezone=tz))
    s.add_job(lambda: refresh("prediction markets daily", PRED),
              CronTrigger(hour=6, minute=15, timezone=tz))
    s.add_job(nightly_snapshot, CronTrigger(hour=5, minute=45, timezone=tz))
    s.add_job(seed_watch, "interval", minutes=10)
    s.start()
    return s
