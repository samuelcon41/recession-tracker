"""FastAPI dashboard. Tailnet-only by bind address; there is exactly one user,
so tailnet reachability IS the auth boundary (handoff §1.4).
"""
import os
from datetime import datetime, date
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import alerts, compute, config, db, export, registry, scheduler, status, trend

app = FastAPI(title="Recession Indicators Tracker", docs_url=None, redoc_url=None)
HERE = Path(__file__).parent
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
tpl = Jinja2Templates(directory=HERE / "templates")

_sched = None


@app.on_event("startup")
def _startup():
    global _sched
    db.init()
    if os.environ.get("RT_SCHED", "1") == "1":
        _sched = scheduler.start()


def sparkline(values, w=110, h=26):
    vals = [v for v in values if v is not None]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1
    pts = " ".join(
        f"{i * w / (len(vals) - 1):.1f},{h - 2 - (v - lo) / rng * (h - 4):.1f}"
        for i, v in enumerate(vals))
    return (f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
            f'<polyline points="{pts}"/></svg>')


def common(request):
    """Context shared by every page: alerts, config warnings, review countdown."""
    with db.conn() as c:
        act = [dict(a) for a in alerts.active(c)]
        seeded = bool(db.get_meta(c, "seed_imported_at"))
    warn = []
    if not config.FRED_API_KEY:
        warn.append("FRED_API_KEY missing from .env — ~13 series cannot fetch. "
                    "Free key: fred.stlouisfed.org")
    if not os.environ.get("EIA_API_KEY"):
        warn.append("EIA_API_KEY missing from .env — gas stays single-source "
                    "(⚑1). Free key: eia.gov/opendata")
    days = (datetime.strptime(config.HARD_REVIEW_DATE, "%Y-%m-%d").date()
            - date.today()).days
    return {"request": request, "alerts": act, "warnings": warn,
            "seeded": seeded, "review_days": days,
            "review_date": config.HARD_REVIEW_DATE}


@app.get("/", response_class=HTMLResponse)
def watch(request: Request):
    ctx = common(request)
    if not ctx["seeded"]:
        ctx["seed_dir"] = str(config.SEED_DIR)
        ctx["inbox"] = str(config.DRIVE_INBOX)
        ctx["filename"] = config.SEED_FILENAME
        return tpl.TemplateResponse(ctx["request"], "setup.html", ctx)
    rows, cat_rows = [], []
    with db.conn() as c:
        inds = c.execute(
            "SELECT * FROM indicators ORDER BY sort_order").fetchall()
        for ind in inds:
            obs = db.latest(c, ind["id"])
            st = status.evaluate(ind, obs)
            cat_rows.append((ind, obs, st))
            age = status.age_days(obs["asof"]) if obs else None
            rows.append({
                "ind": ind, "obs": obs, "status": st, "age": age,
                "stale": age is not None and age > status.stale_after(ind["fetcher"]),
                "spark": sparkline([r["value"] for r in
                                    db.history(c, ind["id"], 60)]),
                "trend": trend.row_trends(c, ind, obs),
            })
    ctx["rows"] = rows
    pairs = [(r["ind"], r["trend"]) for r in rows]
    ctx["trend30"] = trend.score(pairs, 30)
    ctx["trend90"] = trend.score(pairs, 90)
    ctx["categories"] = status.category_rollup(cat_rows)
    scored = [r for r in rows if status.is_scored(r["ind"])]
    ctx["triggered"] = sum(1 for r in scored if r["status"] == "TRIGGERED")
    ctx["total"] = len(scored)
    return tpl.TemplateResponse(ctx["request"], "watch.html", ctx)


def _trend_rows(c):
    inds = c.execute("SELECT * FROM indicators ORDER BY sort_order").fetchall()
    out = []
    for ind in inds:
        obs = db.latest(c, ind["id"])
        out.append((ind, obs, status.evaluate(ind, obs), trend.row_trends(c, ind, obs)))
    return out


@app.get("/trends", response_class=HTMLResponse)
def trends(request: Request):
    """Small-multiple trend charts for every row (Sam's go 2026-10-08 22:05 PDT)."""
    ctx = common(request)
    with db.conn() as c:
        rows = _trend_rows(c)
        payload = []
        for ind, obs, st, tr in rows:
            t30 = tr.get(30) or {}
            payload.append({
                "id": ind["id"], "label": ind["label"], "cat": ind["category"], "status": st,
                "latest": obs["value"] if obs else None, "asof": obs["asof"] if obs else None,
                "thr": ind["threshold_num"], "dir": ind["direction"],
                "side30": t30.get("side"), "arrow30": t30.get("arrow"), "pct30": t30.get("pct"),
                "pts": [[p["asof"], p["value"]] for p in trend.series(c, ind["id"])[-120:]],
            })
        first = c.execute("SELECT MIN(fetched_at) f FROM observations").fetchone()["f"]
        ctx["score_hist"] = trend.score_history(c)
        ctx["opp_series"] = trend.opp_cost_series(c)
    pairs = [(ind, tr) for ind, _o, _s, tr in rows]
    ctx["days_old"] = (date.today() - datetime.strptime(first[:10], "%Y-%m-%d").date()).days if first else 0
    ctx["payload"] = payload
    ctx["trend30"] = trend.score(pairs, 30)
    ctx["trend90"] = trend.score(pairs, 90)
    return tpl.TemplateResponse(ctx["request"], "trends.html", ctx)


@app.get("/trend/{iid}", response_class=HTMLResponse)
def trend_detail(request: Request, iid: int):
    ctx = common(request)
    with db.conn() as c:
        ind = c.execute("SELECT * FROM indicators WHERE id=?", (iid,)).fetchone()
        if not ind:
            raise HTTPException(404)
        obs = db.latest(c, iid)
        pts = trend.series(c, iid)
        sibs = c.execute("SELECT id, label FROM indicators WHERE category=? AND id<>? ORDER BY sort_order",
                         (ind["category"], iid)).fetchall()
        order = [r["id"] for r in c.execute("SELECT id FROM indicators ORDER BY sort_order").fetchall()]
        i = order.index(iid)
        ctx.update({
            "ind": ind, "obs": obs, "status": status.evaluate(ind, obs),
            "trend": trend.row_trends(c, ind, obs), "pts": pts,
            "age": status.age_days(obs["asof"]) if obs else None,
            "stale_after": status.stale_after(ind["fetcher"]),
            "guide": trend.guide_text(c, ind), "falsifiers": trend.falsifiers_for(ind),
            "siblings": sibs, "prev_id": order[i - 1] if i > 0 else None,
            "events": trend.events_for(c, ind),
            "all_rows": c.execute("SELECT id, label FROM indicators WHERE id<>? ORDER BY sort_order", (iid,)).fetchall(),
            "next_id": order[i + 1] if i + 1 < len(order) else None,
            "scored": status.is_scored(ind),
        })
    return tpl.TemplateResponse(ctx["request"], "trend_detail.html", ctx)


@app.get("/api/series/{iid}")
def api_series(iid: int, days: int = 0):
    with db.conn() as c:
        ind = c.execute("SELECT * FROM indicators WHERE id=?", (iid,)).fetchone()
        if not ind:
            raise HTTPException(404)
        obs = db.latest(c, iid)
        return {"indicator": {k: ind[k] for k in ("id", "label", "category", "fetcher", "threshold_num", "direction", "is_manual")},
                "status": status.evaluate(ind, obs), "trend": trend.row_trends(c, ind, obs),
                "points": trend.series(c, iid, days or None)}


@app.get("/guide", response_class=HTMLResponse)
def guide(request: Request):
    """Per-indicator explanations: workbook Indicator Guide text where it
    exists (authoritative), curated supplement for the newer rows."""
    import json as _json
    from . import guide_supplement
    ctx = common(request)
    entries = []
    with db.conn() as c:
        wb_guide = _json.loads(db.get_meta(c, "indicator_guide", "{}"))
        for ind in c.execute(
                "SELECT * FROM indicators ORDER BY sort_order").fetchall():
            obs = db.latest(c, ind["id"])
            text = wb_guide.get(ind["label"])
            src = "workbook Indicator Guide"
            if not text:
                text = guide_supplement.lookup(ind["label"])
                src = "added 7/19 (not in workbook guide)"
            entries.append({"ind": ind, "obs": obs,
                            "status": status.evaluate(ind, obs),
                            "text": text or ind["seed_note"] or "",
                            "src": src if text else "workbook note (col G)"})
    ctx["entries"] = entries
    return tpl.TemplateResponse(ctx["request"], "guide.html", ctx)


@app.get("/falsifiers", response_class=HTMLResponse)
def falsifiers(request: Request):
    ctx = common(request)
    with db.conn() as c:
        ctx["falsifiers"] = c.execute(
            "SELECT * FROM falsifiers ORDER BY sort_order").fetchall()
    return tpl.TemplateResponse(ctx["request"], "falsifiers.html", ctx)


@app.post("/falsifiers/{fid}/rule")
def rule_falsifier(fid: int, status_new: str = Form(...), note: str = Form("")):
    if not note.strip():
        raise HTTPException(400, "A ruling requires a justification note.")
    with db.conn() as c:
        f = c.execute("SELECT * FROM falsifiers WHERE id=?", (fid,)).fetchone()
        if not f:
            raise HTTPException(404)
        c.execute("UPDATE falsifiers SET status=?, ruling=?, ruled_at=? WHERE id=?",
                  (status_new.strip(), note.strip(), db.now_iso(), fid))
        db.log(c, f"Falsifier ruling: {f['name'][:60]}", "manual",
               f"status → {status_new.strip()}. {note.strip()}")
    return RedirectResponse("/falsifiers", status_code=303)


@app.get("/opportunity", response_class=HTMLResponse)
def opportunity(request: Request):
    ctx = common(request)
    ctx["opp"] = compute.opportunity_cost()
    return tpl.TemplateResponse(ctx["request"], "opportunity.html", ctx)


@app.get("/log", response_class=HTMLResponse)
def log_page(request: Request):
    ctx = common(request)
    with db.conn() as c:
        ctx["entries"] = c.execute(
            "SELECT * FROM update_log ORDER BY id DESC LIMIT 300").fetchall()
    return tpl.TemplateResponse(ctx["request"], "log.html", ctx)


@app.post("/log")
def log_add(title: str = Form(...), type_: str = Form("manual"),
            note: str = Form(...)):
    if not note.strip() or not title.strip():
        raise HTTPException(400, "Title and note are both required.")
    with db.conn() as c:
        db.log(c, title.strip(), type_.strip() or "manual", note.strip())
    return RedirectResponse("/log", status_code=303)


@app.get("/manual", response_class=HTMLResponse)
def manual(request: Request):
    ctx = common(request)
    with db.conn() as c:
        inds = c.execute("SELECT * FROM indicators WHERE is_manual=1 "
                         "ORDER BY sort_order").fetchall()
        ctx["manual_inds"] = [
            {"ind": i, "obs": db.latest(c, i["id"])} for i in inds]
    return tpl.TemplateResponse(ctx["request"], "manual.html", ctx)


@app.post("/manual/{iid}")
def manual_entry(iid: int, value: str = Form(""), note: str = Form("")):
    """Judgment-row write: requires a value and a non-blank source/reasoning
    note (handoff §3 — refuses blank justifications)."""
    if not note.strip():
        raise HTTPException(400, "Manual entries require a source/reasoning note.")
    if not value.strip():
        raise HTTPException(400, "No value given.")
    with db.conn() as c:
        ind = c.execute("SELECT * FROM indicators WHERE id=?", (iid,)).fetchone()
        if not ind:
            raise HTTPException(404)
        try:
            num, txt = float(value.strip().replace(",", "")), None
        except ValueError:
            num, txt = None, value.strip()
        db.record(c, iid, value=num, value_text=txt,
                  source=f"manual: {note.strip()}", source_count=1)
        db.log(c, f"Manual entry: {ind['label'][:60]}", "manual",
               f"value = {value.strip()}. {note.strip()}")
    return RedirectResponse("/manual", status_code=303)


@app.get("/api/summary")
def api_summary():
    """Tile stats for the Homepage dashboard widget."""
    with db.conn() as c:
        inds = [i for i in c.execute("SELECT * FROM indicators").fetchall()
                if status.is_scored(i)]
        triggered = sum(1 for i in inds
                        if status.evaluate(i, db.latest(c, i["id"])) == "TRIGGERED")
        n_alerts = len(alerts.active(c))
        gas = c.execute(
            "SELECT o.value FROM observations o JOIN indicators i "
            "ON i.id=o.indicator_id WHERE i.fetcher='gas_price' "
            "ORDER BY o.fetched_at DESC LIMIT 1").fetchone()
        dd = c.execute(
            "SELECT o.value FROM observations o JOIN indicators i "
            "ON i.id=o.indicator_id WHERE i.fetcher='sp_drawdown' "
            "ORDER BY o.fetched_at DESC LIMIT 1").fetchone()
        t30 = trend.score([(i, trend.row_trends(c, i, db.latest(c, i["id"])))
                           for i in inds], 30)
    return {"triggered": f"{triggered}/{len(inds)}",
            "trend30": f"{t30['for']} for / {t30['against']} against",
            "alerts": n_alerts,
            "gas": f"${gas['value']:.3f}" if gas else "—",
            "sp_vs_ath": f"{dd['value']:+.1%}" if dd else "—"}


@app.post("/export")
def do_export():
    try:
        out = export.build()
    except FileNotFoundError as e:
        raise HTTPException(409, str(e))
    return FileResponse(out, filename=out.name)


@app.post("/admin/import")
def admin_import(force: str = Form("")):
    try:
        report = registry.import_seed(force=bool(force))
    except (FileNotFoundError, RuntimeError) as e:
        raise HTTPException(409, str(e))
    scheduler.refresh("first import — full sweep")
    return RedirectResponse("/", status_code=303)


@app.post("/admin/refresh")
def admin_refresh():
    scheduler.refresh("manual refresh — full sweep")
    return RedirectResponse("/", status_code=303)


@app.post("/alerts/{aid}/dismiss")
def dismiss(aid: int):
    with db.conn() as c:
        c.execute("UPDATE alerts SET active=0 WHERE id=?", (aid,))
    return RedirectResponse("/", status_code=303)
