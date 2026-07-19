"""Banner alert rules (handoff §6). Dashboard-level only in v1 — no email/SMS.

An alert fires once per crossing: a rule inserts only if no active alert with
the same key exists. Dismissing (web UI) deactivates it; the underlying
condition re-firing later creates a fresh row.
"""
from datetime import datetime, date

from . import config, db, status


def _fire(c, key, message):
    row = c.execute(
        "SELECT 1 FROM alerts WHERE key=? AND active=1", (key,)).fetchone()
    if row is None:
        c.execute("INSERT INTO alerts(key,message,fired_at) VALUES(?,?,?)",
                  (key, message, db.now_iso()))
        db.log(c, "Alert fired", "alert", f"{key}: {message}")


def _latest_by_fetcher(c, fetcher):
    return c.execute(
        "SELECT o.* FROM observations o JOIN indicators i ON i.id=o.indicator_id "
        "WHERE i.fetcher=? AND o.value IS NOT NULL "
        "ORDER BY o.fetched_at DESC LIMIT 2", (fetcher,)).fetchall()


def _crossing(c, fetcher, level, upward):
    rows = _latest_by_fetcher(c, fetcher)
    if len(rows) < 2:
        return False
    new, old = rows[0]["value"], rows[1]["value"]
    return (old < level <= new) if upward else (old > level >= new)


def evaluate(c, flips=None):
    """Run all rules. `flips` = [(label, old_status, new_status)] computed by
    the refresh loop, since only it sees before/after pairs."""
    for label, old, new in (flips or []):
        if old == "OK" and new == "TRIGGERED":
            _fire(c, f"flip:{label}", f"{label} flipped OK → TRIGGERED")

    if _crossing(c, "gas_price", config.GAS_THRESHOLD, upward=True):
        _fire(c, "gas-recross",
              "Gas re-crossed $4.00 — the ≥$4 duration clock restarts")
    if _crossing(c, "brent", 80.0, upward=True):
        _fire(c, "brent-80", "Brent crossed $80")
    if _crossing(c, "fred:CCSA", 2_000_000, upward=True):
        _fire(c, "ccsa-2m", "Continuing claims crossed 2.0M (THE tiebreaker)")
    if _crossing(c, "crack_spread", 30.0, upward=False):
        _fire(c, "crack-norm",
              "3-2-1 crack spread back below $30 — normalization signal")
    # unit-consistent by construction: compare the drawdown row's stored value
    # against its own workbook threshold (fraction −0.10)
    dd = c.execute(
        "SELECT o.value, i.threshold_num FROM observations o "
        "JOIN indicators i ON i.id=o.indicator_id "
        "WHERE i.fetcher='sp_drawdown' AND o.value IS NOT NULL "
        "ORDER BY o.fetched_at DESC LIMIT 1").fetchone()
    if dd and dd["threshold_num"] is not None and dd["value"] <= dd["threshold_num"]:
        _fire(c, "sp-minus-10",
              "S&P −10% from ATH — reference trigger; deployment SUSPENDED "
              "6/10 pending ratified playbooks")

    days = (datetime.strptime(config.HARD_REVIEW_DATE, "%Y-%m-%d").date()
            - date.today()).days
    if days in (30, 7, 1):
        _fire(c, f"review-T-{days}",
              f"Sept 30 falsifier hard review: T-minus {days} day(s)")


def active(c):
    return c.execute(
        "SELECT * FROM alerts WHERE active=1 ORDER BY fired_at DESC").fetchall()
