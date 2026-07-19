"""Gas price (AAA scraped, EIA-confirmed), gas-≥$4 duration clock, NAHB HMI.

AAA + EIA pairing (handoff §4): when both agree within $0.05 the value is
two-source-confirmed. EIA needs a free key (eia.gov/opendata); without one the
value ships AAA-only with the ⚑1 badge.
"""
import re
from datetime import date, datetime
import os

import httpx

from .. import config, db

EIA_SERIES = "EMM_EPMR_PTE_NUS_DPG"  # weekly US regular retail gasoline $/gal


def _aaa():
    r = httpx.get("https://gasprices.aaa.com/", timeout=20, follow_redirects=True,
                  headers={"User-Agent": "Mozilla/5.0 (recession-tracker; personal)"})
    r.raise_for_status()
    # National average appears as the first $X.XXX near 'Current Avg'
    m = re.search(r"Current Avg[^$]*\$(\d\.\d{2,3})", r.text, re.S)
    if not m:
        m = re.search(r"national average[^$]*\$(\d\.\d{2,3})", r.text, re.S | re.I)
    return float(m.group(1)) if m else None


def _eia():
    key = os.environ.get("EIA_API_KEY", "")
    if not key:
        return None
    r = httpx.get("https://api.eia.gov/v2/petroleum/pri/gnd/data/", params={
        "api_key": key, "frequency": "weekly", "data[0]": "value",
        "facets[series][]": EIA_SERIES,
        "sort[0][column]": "period", "sort[0][direction]": "desc", "length": 1,
    }, timeout=20)
    r.raise_for_status()
    rows = r.json().get("response", {}).get("data", [])
    if rows:
        return float(rows[0]["value"]), rows[0]["period"]
    return None


def gas_price():
    aaa = _aaa()
    if aaa is None:
        return None
    today = db.today()
    eia = None
    try:
        eia = _eia()
    except Exception:
        pass
    if eia and abs(eia[0] - aaa) <= 0.05:
        return {"value": aaa, "source": f"AAA + EIA wk {eia[1]}",
                "source_count": 2, "asof": today}
    return {"value": aaa, "source": "AAA national average",
            "source_count": 1, "asof": today}


def gas_months():
    """Duration clock: consecutive months gas ≥ $4, computed from stored
    history (handoff §4 — never hand-maintained). Anchor dates seeded from the
    workbook era live in meta; stored observations extend them."""
    with db.conn() as c:
        ind = c.execute(
            "SELECT id FROM indicators WHERE fetcher='gas_price'").fetchone()
        cross_up = db.get_meta(c, "gas_cross_up", config.GAS_CROSS_UP)
        cross_down = db.get_meta(c, "gas_cross_down", config.GAS_CROSS_DOWN)
        rows = db.history(c, ind["id"], limit=400) if ind else []
    prev = None
    for r in rows:  # walk stored history to keep the anchors current
        if r["value"] is None:
            continue
        if prev is not None:
            if prev < config.GAS_THRESHOLD <= r["value"]:
                cross_up, cross_down = r["asof"], None
            elif prev >= config.GAS_THRESHOLD > r["value"]:
                cross_down = r["asof"]
        prev = r["value"]
    with db.conn() as c:
        db.set_meta(c, "gas_cross_up", cross_up or "")
        db.set_meta(c, "gas_cross_down", cross_down or "")
    up = datetime.strptime(cross_up, "%Y-%m-%d").date() if cross_up else None
    if up is None:
        return None
    end = (datetime.strptime(cross_down, "%Y-%m-%d").date()
           if cross_down else date.today())
    months = round((end - up).days / 30.44, 1)
    state = "STOPPED" if cross_down else "RUNNING"
    # asof = the clock's endpoint: a stopped clock keeps its stop date so a
    # daily no-change run isn't logged as a delta
    return {"value": months,
            "source": f"computed from stored AAA history: ≥$4 {cross_up} → "
                      f"{cross_down or 'present'} ({state})",
            "source_count": 1, "asof": cross_down or db.today()}


def nahb_hmi():
    """NAHB Housing Market Index — scrape attempt; manual fallback on failure."""
    r = httpx.get("https://www.nahb.org/news-and-economics/housing-economics/"
                  "indices/housing-market-index", timeout=25,
                  follow_redirects=True,
                  headers={"User-Agent": "Mozilla/5.0 (recession-tracker; personal)"})
    r.raise_for_status()
    m = re.search(r"(?:HMI|index)[^0-9]{0,40}\b(\d{2})\b", r.text)
    if not m:
        return None
    return {"value": float(m.group(1)), "source": "NAHB HMI (nahb.org)",
            "source_count": 1, "asof": db.today()}
