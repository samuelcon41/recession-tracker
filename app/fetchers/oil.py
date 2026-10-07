"""Gulf crude output vs pre-war — Phase 2, Sam's go 2026-10-07 09:01 PDT.

THE controlling supply number for the gas thesis (verified 2026-10-05): a
"closed" Strait with output recovering through bypass pipelines, escorts and
ship-to-ship transfers means the shock is fading; attacks on Yanbu / the Red
Sea with output shut in mean it is real regardless of what Hormuz looks like.

Monthly EIA STEO series summed: COPR_SA, COPR_IZ, COPR_KU, COPR_IR (crude) +
PAPR_TC, PAPR_QA (liquids — the UAE and Qatar have no crude-only STEO series),
divided by the same sum for 2026-02, the last pre-war month (strikes + closure
began 2026-02-28). Value is a FRACTION in workbook units (0.75 = 75%). Reads
the latest month before the current one — the newest STEO estimate; each STEO
edition restates history, so the row self-corrects. Requires EIA_API_KEY.
"""
import os

import httpx

from .. import db

SERIES = ["COPR_SA", "COPR_IZ", "COPR_KU", "COPR_IR", "PAPR_TC", "PAPR_QA"]
BASE = "2026-02"
API = "https://api.eia.gov/v2/steo/data/"


def gulf_output_vs_prewar():
    key = os.environ.get("EIA_API_KEY")
    if not key:
        return None
    r = httpx.get(API, params={
        "api_key": key, "frequency": "monthly", "data[0]": "value",
        "facets[seriesId][]": SERIES, "start": "2026-01",
        "sort[0][column]": "period", "sort[0][direction]": "asc", "length": 500,
    }, timeout=30)
    r.raise_for_status()
    by = {}
    for row in r.json()["response"]["data"]:
        by.setdefault(row["period"], {})[row["seriesId"]] = float(row["value"])
    full = {p: sum(v.values()) for p, v in by.items() if len(v) == len(SERIES)}
    cur_month = db.today()[:7]
    periods = sorted(p for p in full if p < cur_month)
    if BASE not in full or not periods:
        return None
    p = periods[-1]
    return {"value": round(full[p] / full[BASE], 4),
            "source": (f"computed: EIA STEO Gulf crude+liquids {p} {full[p]:.2f} mb/d "
                       f"vs {BASE} {full[BASE]:.2f} (Saudi, Iraq, Kuwait, Iran crude + UAE, Qatar liquids)"),
            "source_count": 1, "asof": f"{p}-01"}
