"""FRED series fetcher. Free API key required (fred.stlouisfed.org/docs/api/api_key.html).

source_count=1 by design: FRED IS the official series (handoff §4).
"""
import httpx

from .. import config

API = "https://api.stlouisfed.org/fred/series/observations"


def _series(series_id, limit=5):
    if not config.FRED_API_KEY:
        return []
    r = httpx.get(API, params={
        "series_id": series_id, "api_key": config.FRED_API_KEY,
        "file_type": "json", "sort_order": "desc", "limit": limit,
    }, timeout=20)
    r.raise_for_status()
    return [o for o in r.json().get("observations", [])
            if o["value"] not in (".", "")]


def fetch(series_id):
    for obs in _series(series_id):
        return {"value": float(obs["value"]),
                "source": f"FRED {series_id}",
                "source_count": 1,
                "asof": obs["date"]}
    return None


def fetch_yoy(series_id):
    """Year-over-year % change (as a fraction) of a monthly FRED series —
    matches the workbook's YoY rows (Real Retail, Personal Spending, CC Debt)."""
    obs = _series(series_id, limit=15)
    if len(obs) < 13:
        return None
    now, ago = float(obs[0]["value"]), float(obs[12]["value"])
    if ago == 0:
        return None
    return {"value": round(now / ago - 1, 4),
            "source": f"computed: FRED {series_id} YoY "
                      f"({obs[0]['date']} vs {obs[12]['date']})",
            "source_count": 1, "asof": obs[0]["date"]}


def payrolls_change(series_id="PAYEMS"):
    """Non-farm payrolls monthly change in jobs (PAYEMS is in thousands)."""
    obs = _series(series_id, limit=3)
    if len(obs) < 2:
        return None
    delta = (float(obs[0]["value"]) - float(obs[1]["value"])) * 1000
    return {"value": delta,
            "source": f"computed: FRED PAYEMS monthly change ({obs[0]['date']})",
            "source_count": 1, "asof": obs[0]["date"]}
