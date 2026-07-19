"""FRED series fetcher. Free API key required (fred.stlouisfed.org/docs/api/api_key.html).

source_count=1 by design: FRED IS the official series (handoff §4).
"""
import httpx

from .. import config

API = "https://api.stlouisfed.org/fred/series/observations"


def fetch(series_id):
    if not config.FRED_API_KEY:
        return None
    r = httpx.get(API, params={
        "series_id": series_id, "api_key": config.FRED_API_KEY,
        "file_type": "json", "sort_order": "desc", "limit": 5,
    }, timeout=20)
    r.raise_for_status()
    for obs in r.json().get("observations", []):
        if obs["value"] not in (".", ""):
            return {"value": float(obs["value"]),
                    "source": f"FRED {series_id}",
                    "source_count": 1,
                    "asof": obs["date"]}
    return None
