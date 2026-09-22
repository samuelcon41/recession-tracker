"""Opportunity Cost — the honesty scoreboard (handoff §3.3). Live computation:
cash baseline earning SGOV since the sell-out date vs. the same dollars held
at S&P from the ATH close. Constants come from the seed workbook's
Opportunity Cost tab (meta table); until the seed is imported the handoff-spec
constants are used and flagged provisional.
"""
from datetime import datetime, date

from . import config, db


def opportunity_cost():
    with db.conn() as c:
        cash0 = float(db.get_meta(c, "opp_cash_baseline", config.OPP_CASH_BASELINE))
        rate = float(db.get_meta(c, "opp_sgov_rate", config.OPP_SGOV_RATE))
        ath = float(db.get_meta(c, "opp_ath_close", config.OPP_ATH_CLOSE))
        ath_date = db.get_meta(c, "opp_ath_date", config.OPP_ATH_DATE)
        sellout = db.get_meta(c, "opp_sellout_date", config.OPP_SELLOUT_DATE)
        provisional = db.get_meta(c, "opp_source") is None
        sp = c.execute(
            "SELECT o.value, o.asof, o.source FROM observations o "
            "JOIN indicators i ON i.id=o.indicator_id "
            "WHERE i.fetcher='sp500' AND o.value IS NOT NULL "
            "ORDER BY o.fetched_at DESC LIMIT 1").fetchone()
        sp_now = sp["value"] if sp else None
        if sp is None:
            # the workbook has no S&P level row — derive the level from the
            # '% from ATH' row (stored in workbook units = fraction)
            sp = c.execute(
                "SELECT o.value, o.asof, o.source FROM observations o "
                "JOIN indicators i ON i.id=o.indicator_id "
                "WHERE i.fetcher='sp_drawdown' AND o.value IS NOT NULL "
                "ORDER BY o.fetched_at DESC LIMIT 1").fetchone()
            if sp is not None:
                # the drawdown is measured against the RUNNING record close
                # (market.running_ath, since 2026-09-06), NOT the sell-out
                # reference `ath` — deriving with `ath` understated the index
                # by the gap between the two (2.4% on 2026-09-22) and flipped
                # the scoreboard's sign. Fixed 2026-09-22 08:00 PDT.
                from .fetchers.market import running_ath
                level_anchor, _ = running_ath(c)
                sp_now = round(level_anchor * (1 + sp["value"]), 2)
    if sp is None:
        return None
    days = (date.today() - datetime.strptime(sellout, "%Y-%m-%d").date()).days
    # exact replica of the seed tab's math: D9*(1+D10)^((today-D7)/365)
    cash_now = cash0 * (1 + rate) ** (days / 365)
    equity_now = cash0 * (sp_now / ath)                 # D9*(S&P now)/D8
    return {
        "cash_baseline": cash0, "rate": rate, "days": days,
        "sellout": sellout, "ath": ath, "ath_date": ath_date,
        "sp_now": sp_now, "sp_asof": sp["asof"], "sp_source": sp["source"],
        "cash_now": cash_now, "equity_now": equity_now,
        "edge": cash_now - equity_now,   # positive = selling out is ahead
        "provisional": provisional,
    }
