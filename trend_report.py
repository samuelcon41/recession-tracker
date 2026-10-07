#!/usr/bin/env python3
"""Monthly trend report for the recession tracker (ruling C, Sam 2026-10-06
21:09 PDT). Built 2026-10-06 21:30 PDT. First Monday of each month 07:40 via
com.sam.recession-trend-report; also runnable by hand. No rulings: every
falsifier is shown as a TREND (now vs 30/90 days ago, FOR/AGAINST the
thesis) and the thesis trend score is appended to a history so Sam can decide
when enough is enough (ruling D). Output: Claude Drive/Reports/<date>-recession-trend.md + .docx.
"""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app import compute, config, db, status, trend  # noqa: E402
from app.fetchers import market  # noqa: E402

REPORTS = Path.home() / "ClaudeDrive/Reports"
MD2DOCX = Path.home() / "bin/md2docx"
ALERT = Path.home() / "bin/server-alert"
FALSIFIERS = [
    ("F1 — guidance cuts on consumer/gas grounds (bar: ≥3)", ["cuts_90d"]),
    ("F2 — real spending holds (retail YoY > 0 and spending YoY > 1%)", ["fred_yoy:RRSFS", "fred_yoy:PCEC96"]),
    ("F3 — household delinquency flat/down two quarters", ["label:Total Household Debt Delinquency"]),
    ("F4 — fear fades while gas > $4 (UMich > 60)", ["fred:UMCSENT", "gas_price"]),
    ("F6 — labor absorbs the layoff wave", ["fred:UNRATE", "fred:CCSA", "payrolls_change", "fred:SAHMREALTIME", "fred:IC4WSA"]),
    ("F5 — gas-side clock (starts when Gulf output ≥ 95% of Feb for 2 months)", ["gulf_output", "gas_price"]),
]
SUPPLY = ["gulf_output", "label:Global oil inventory draw since Feb 2026 (M bbl)", "brent", "wti", "crack_spread", "gas_price", "gas_months", "hormuz_transits", "fred_yoy:WPU0652"]
MARKETS = ["sp_drawdown", "vix", "fred:BAMLH0A0HYM2", "fred:BAMLC0A0CM", "fred:MORTGAGE30US", "label:Shiller CAPE Ratio", "fred:DFF", "fred:T10Y3M", "xly_spy_rel"]
PRED = ["polymarket", "kalshi", "kalshi_gas"]


def fmt(v):
    if v is None:
        return "—"
    a = abs(v)
    return f"{v:,.0f}" if a >= 1000 else f"{v:.4g}" if a < 1 else f"{v:.2f}"


def tr_cell(t):
    if not t:
        return "—"
    s = (t["side"] or "info").upper()
    return f"{t['arrow']}{t['pct'] * 100:+.1f}% ({s})"


def main():
    now = datetime.now(ZoneInfo(config.TZ))
    stamp = now.strftime("%Y-%m-%d %H:%M %Z")
    day = now.strftime("%Y-%m-%d")
    with db.conn() as c:
        inds = c.execute("SELECT * FROM indicators ORDER BY sort_order").fetchall()
        by_key = {}
        for i in inds:
            if i["fetcher"]:
                by_key[i["fetcher"]] = i
            by_key["label:" + i["label"]] = i
        rows = trend.all_trends(c, inds, db.latest)
        t30 = trend.score([(i, t) for i, _o, t in rows], 30)
        t90 = trend.score([(i, t) for i, _o, t in rows], 90)
        hist = json.loads(db.get_meta(c, "trend_history", "[]") or "[]")
        hist.append({"date": day, "for30": t30["for"], "against30": t30["against"], "flat30": t30["flat"],
                     "for90": t90["for"], "against90": t90["against"], "flat90": t90["flat"]})
        db.set_meta(c, "trend_history", json.dumps(hist[-36:]))
        ath, ath_date = market.running_ath(c)
        triggered = sum(1 for i, o, _t in rows if status.is_scored(i) and status.evaluate(i, o) == "TRIGGERED")
        scored = sum(1 for i in inds if status.is_scored(i))
        tri = {(i["fetcher"] or "label:" + i["label"]): (i, o, t) for i, o, t in rows}
        tri.update({"label:" + i["label"]: (i, o, t) for i, o, t in rows})
    opp = compute.opportunity_cost()
    try:
        from app.fetchers import fred
        dgs10 = fred.fetch("DGS10"); tips = fred.fetch("DFII10")
    except Exception:
        dgs10 = tips = None

    def block(title, keys):
        out = [f"\n### {title}\n", "| Row | Now | As of | 30d ago | 30d | 90d ago | 90d |", "|---|---|---|---|---|---|---|"]
        for k in keys:
            if k not in tri:
                continue
            i, o, t = tri[k]
            v = fmt(o["value"]) if o and o["value"] is not None else (o["value_text"][:20] if o else "—")
            p30 = fmt(t[30]["past"]) if t and t.get(30) else "—"
            p90 = fmt(t[90]["past"]) if t and t.get(90) else "—"
            st = status.evaluate(i, o)
            out.append(f"| {i['label']} ({st}) | **{v}** | {o['asof'] if o else '—'} | {p30} | {tr_cell(t.get(30) if t else None)} | {p90} | {tr_cell(t.get(90) if t else None)} |")
        return "\n".join(out)

    movers = sorted([(i, t[30]) for i, _o, t in rows if t and t.get(30) and t[30]["side"] in ("for", "against") and status.is_scored(i)],
                    key=lambda x: -abs(x[1]["pct"]))
    mv_for = [f"{i['label']} {m['arrow']}{m['pct'] * 100:+.1f}%" for i, m in movers if m["side"] == "for"][:6]
    mv_against = [f"{i['label']} {m['arrow']}{m['pct'] * 100:+.1f}%" for i, m in movers if m["side"] == "against"][:6]
    hist_tbl = ["| Report | 30d for / against / flat | 90d for / against / flat |", "|---|---|---|"] + [
        f"| {h['date']} | {h['for30']} / {h['against30']} / {h['flat30']} | {h['for90']} / {h['against90']} / {h['flat90']} |" for h in hist[-12:]]

    md = f"""# Recession Tracker — Monthly Trend Report, {day}
Created: {stamp} · Dashboard: http://macmini-server.tailcb88ee.ts.net:8330 · No rulings — trends only (Sam's ruling 2026-10-06). You decide when enough is enough.

## Thesis trend score
Scored rows moving **toward** the thesis (FOR = recession risk rising) vs **away** (AGAINST), against what the dashboard showed 30 and 90 days ago. Rows under 1% change read flat; informational and folk rows are not scored.

- **30 days: {t30['for']} for · {t30['against']} against · {t30['flat']} flat** (of {t30['n']} scored rows with a threshold)
- **90 days: {t90['for']} for · {t90['against']} against · {t90['flat']} flat**
- Headline: {triggered}/{scored} triggered

{chr(10).join(hist_tbl)}

**Biggest moves FOR the thesis (30d):** {'; '.join(mv_for) or 'none'}
**Biggest moves AGAINST (30d):** {'; '.join(mv_against) or 'none'}

## The five falsifiers, as trends
Each line is one of the pre-registered "the thesis is wrong if…" tests, shown as direction instead of a verdict.
{''.join(block(t, k) for t, k in FALSIFIERS)}

## Supply side (the gas thesis engine)
{block('Oil, gas, refining, Hormuz', SUPPLY)}

## Markets and valuation
{block('Index, volatility, credit, rates', MARKETS)}
- Running S&P record close: **{ath:,.2f}** ({ath_date}); deployment ladder from it: −10% = {ath * 0.9:,.0f}, −20% = {ath * 0.8:,.0f}, −30% = {ath * 0.7:,.0f}
- 10-yr Treasury: **{(f"{dgs10['value']:.2f}% ({dgs10['asof']})" if dgs10 else 'n/a')}**; 10-yr TIPS real yield: {(f"{tips['value']:.2f}%" if tips else 'n/a')}

## Prediction markets (data only)
{block('Recession and gas odds', PRED)}

## Opportunity cost — the honesty scoreboard
{("- Day " + str(opp['days']) + " since the " + opp['sellout'] + " sell-out: cash path **$" + f"{opp['cash_now']:,.0f}" + "** vs **$" + f"{opp['equity_now']:,.0f}" + "** if held at the S&P (" + f"{opp['sp_now']:,.2f}" + " vs " + f"{opp['ath']:,.2f}" + "): " + ("cash ahead by $" + f"{opp['edge']:,.0f}" if opp['edge'] > 0 else "market ahead by $" + f"{-opp['edge']:,.0f}")) if opp else '- unavailable'}

## Read this before deciding
The score is a count, not a verdict: a month where sentiment, housing and gas all move FOR while spending and jobs hold is the ABSORPTION pattern (2022) — fear without behavior. The thesis needs the hard-data rows (F2, F6) to turn, not the survey rows. Watch the direction of F2 and F6 across reports before concluding anything.
"""
    REPORTS.mkdir(parents=True, exist_ok=True)
    md_path = REPORTS / f"{day}-recession-trend.md"
    md_path.write_text(md)
    docx = md_path.with_suffix(".docx")
    try:
        subprocess.run([str(MD2DOCX), str(md_path), "--out", str(docx), "--title", f"Recession Trend Report {day}", "--force"],
                       check=True, capture_output=True, timeout=180)
    except Exception as e:  # the .md is the fallback artifact
        print("md2docx failed:", e, file=sys.stderr)
    with db.conn() as c:
        db.log(c, f"Monthly trend report {day}", "auto",
               f"30d: {t30['for']} for / {t30['against']} against / {t30['flat']} flat; 90d: {t90['for']}/{t90['against']}/{t90['flat']}; "
               f"{triggered}/{scored} triggered; opp cost {'cash' if opp and opp['edge'] > 0 else 'market'} ahead ${abs(opp['edge']) if opp else 0:,.0f}. "
               f"Report: {docx if docx.exists() else md_path}")
    try:
        subprocess.run([str(ALERT), f"Recession trend report {day}: {t30['for']} for / {t30['against']} against (30d)",
                        f"Monthly trend report ready (no rulings — you decide): {docx if docx.exists() else md_path}\n"
                        f"30d {t30['for']} for / {t30['against']} against / {t30['flat']} flat; 90d {t90['for']}/{t90['against']}/{t90['flat']}; "
                        f"{triggered}/{scored} triggered."], timeout=60, capture_output=True)
    except Exception as e:
        print("alert failed:", e, file=sys.stderr)
    print(f"{stamp} ok — {docx if docx.exists() else md_path} | 30d {t30['for']}/{t30['against']}/{t30['flat']} 90d {t90['for']}/{t90['against']}/{t90['flat']}")


if __name__ == "__main__":
    main()
