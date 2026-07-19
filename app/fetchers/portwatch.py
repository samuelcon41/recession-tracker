"""IMF PortWatch — Strait of Hormuz daily transit calls.

PortWatch is a JS app over ArcGIS Online feature services (handoff §4). The
candidate endpoints below are attempted in order; publication lags days behind
real time, so the freshest row wins and the dashboard's staleness badge covers
the lag. On total failure this returns None and the dashboard nags weekly for
manual entry (Kpler-via-news is the corroborating source).
"""
import httpx

from .. import db

ARCGIS = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"
CANDIDATES = [
    f"{ARCGIS}/Daily_Chokepoints_Data/FeatureServer/0/query",
    f"{ARCGIS}/PortWatch_chokepoints_database/FeatureServer/0/query",
    f"{ARCGIS}/chokepoints/FeatureServer/0/query",
]
NAME_FIELDS = ["portname", "chokepoint", "name"]
VALUE_FIELDS = ["n_total", "transit_calls", "n_transit", "daily_transit_calls"]


def hormuz_transits():
    for url in CANDIDATES:
        for nf in NAME_FIELDS:
            try:
                r = httpx.get(url, params={
                    "where": f"{nf} LIKE '%Hormuz%'",
                    "outFields": "*", "orderByFields": "date DESC",
                    "resultRecordCount": 7, "f": "json",
                }, timeout=30)
                r.raise_for_status()
                feats = r.json().get("features") or []
                if not feats:
                    continue
                attrs = feats[0]["attributes"]
                val = next((attrs[f] for f in VALUE_FIELDS
                            if f in attrs and attrs[f] is not None), None)
                if val is None:
                    continue
                asof = db.today()
                d = attrs.get("date")
                if isinstance(d, (int, float)):  # epoch ms
                    from datetime import datetime, timezone
                    asof = datetime.fromtimestamp(
                        d / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
                elif isinstance(d, str):
                    asof = d[:10]
                return {"value": float(val),
                        "source": f"IMF PortWatch (ArcGIS, as of {asof})",
                        "source_count": 1, "asof": asof}
            except Exception:
                continue
    return None
