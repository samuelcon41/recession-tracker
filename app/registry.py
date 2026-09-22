"""Parse the seed workbook into the indicator registry + observation #1 per row.

The workbook is the schema (handoff §0). Nothing here invents indicator
definitions; it reads them. Layout verified against the real workbook
2026-07-19:
  Recession Watch — B label, C current, D threshold, E direction, F status
    formula, G note. Category = nearest preceding 📁 header; the summary block
    and preamble sit ABOVE the first 📁, so collection starts there. The
    Prediction Markets section has a sub-header row (B='Market').
  Thesis Falsifiers — header row has C='Falsifier…'; data rows B=#, C=name,
    D=measurable, E=check date, F=status, G=notes.
  Opportunity Cost — labeled constants in col B with values in col D;
    cash path = D9*(1+D10)^(days/365) (replicated in compute.py).
  Update Log — header B='Date'; rows B=date, C=title, D=type, E=note.

Unit-scale calibration: workbook units differ from source units (0.043 vs
FRED's 4.3, permits 1.4M vs FRED's 1400). At import, each wired indicator's
first live fetch is compared to the seed value; the ratio, snapped to the
nearest power of ten, becomes the indicator's `scale`. All stored observations
are in WORKBOOK units so thresholds, export cells, and F-column formulas stay
unit-consistent. Calibration runs exactly once — later drift never rescales.
"""
import json
import math
import re
import shutil
from datetime import datetime

import openpyxl

from . import config, db
from .fetchers import run_fetcher, wire_label

DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
SUBHEADER_CURRENTS = {"current", "current odds", "current reading", "value"}
# raw-price fetchers before values computed from their history
CALIBRATE_FIRST = ["gas_price", "sp500", "rbob", "ulsd", "wti"]


def _num(v):
    """Best-effort numeric parse of a cell ('$62.48', '1,821K', '−1.45%')."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("−", "-").replace("$", "")
    m = re.match(r"^(-?\d+(?:\.\d+)?)\s*([KMB%]?)", s, re.I)
    if not m:
        return None
    n = float(m.group(1))
    mult = {"K": 1e3, "M": 1e6, "B": 1e9, "%": 1, "": 1}[m.group(2).upper()]
    return n * mult


def _note_date(note, fallback):
    """Pull the most recent M/D[/YY] date out of a note string -> YYYY-MM-DD."""
    best = None
    for m in DATE_RE.finditer(note or ""):
        mo, d, y = int(m.group(1)), int(m.group(2)), m.group(3)
        yr = int(y) + 2000 if y and int(y) < 100 else int(y) if y else 2026
        try:
            dt = datetime(yr, mo, d)
        except ValueError:
            continue
        if best is None or dt > best:
            best = dt
    return best.strftime("%Y-%m-%d") if best else fallback


def _sheet(wb, *keywords):
    for name in wb.sheetnames:
        low = name.lower()
        if all(k in low for k in keywords):
            return wb[name]
    return None


def _cell_date(v):
    """-> 'YYYY-MM-DD' if the cell holds a real date, else None."""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}", v.strip()):
        return v.strip()[:10]
    return None


def find_seed():
    """Locate the seed workbook in seed/ or the Drive inbox (copy it local)."""
    exact = config.SEED_DIR / config.SEED_FILENAME
    if exact.exists():
        return exact
    for d in (config.SEED_DIR, config.DRIVE_INBOX):
        if not d.exists():
            continue
        for p in sorted(d.glob("*.xlsx")):
            if "ecession" in p.name.lower() or "ndicator" in p.name.lower():
                if p.parent != config.SEED_DIR:
                    shutil.copy2(p, exact)
                    return exact
                return p
    return None


def seed_present():
    return find_seed() is not None


def _parse_watch(c, watch, report, skip_labels=()):
    category, order, started = None, 0, False
    for row in watch.iter_rows(min_row=1, max_row=watch.max_row):
        b = row[1].value if len(row) > 1 else None
        if b is None or str(b).strip() == "":
            continue
        label = str(b).strip()
        cvals = [row[i].value if len(row) > i else None for i in range(2, 7)]
        current, threshold, direction, _status, note = cvals
        if "📁" in label:
            category = label.replace("📁", "").strip()
            started = True
            continue
        if not started:
            continue
        if all(v in (None, "") for v in (current, threshold, direction)):
            continue  # stray header/comment inside the table
        if (str(current).strip().lower() in SUBHEADER_CURRENTS
                or label.lower() in ("indicator", "market")):
            continue  # section sub-header row
        dl = str(direction).lower() if direction else ""
        dirn = ("above" if "above" in dl
                else "below" if ("below" in dl or "negative" in dl) else None)
        note = str(note).strip() if note else ""
        fetcher = wire_label(label)
        order += 1
        if label in skip_labels:
            continue  # sync_seed: already registered, never touch it
        if "added" in report:
            report["added"].append(label)
        cur = c.execute(
            "INSERT INTO indicators(label,category,threshold_raw,threshold_num,"
            "direction,seed_note,fetcher,is_manual,sort_order) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (label, category or "Uncategorized",
             str(threshold).strip() if threshold is not None else None,
             _num(threshold), dirn, note, fetcher, 0 if fetcher else 1, order),
        )
        ind_id = cur.lastrowid
        if current is not None and str(current).strip() != "":
            val = _num(current)
            db.record(
                c, ind_id,
                value=val,
                value_text=None if val is not None else str(current).strip(),
                source=note[:300] if note else "seed workbook (no note)",
                source_count=1,
                asof=_note_date(note, "2026-07-16"),
            )
        report["indicators"] += 1
        if not fetcher:
            report["unwired"].append(label)


def _parse_falsifiers(c, fals, report):
    fo = 0
    for row in fals.iter_rows(min_row=1, max_row=fals.max_row):
        b = row[1].value if len(row) > 1 else None
        if b is None or not str(b).strip().isdigit():
            continue
        vals = [row[i].value if len(row) > i else None for i in range(2, 7)]
        name, measurable, check_date, status, notes = vals
        if not name:
            continue
        fo += 1
        cd = check_date.strftime("%Y-%m-%d") if isinstance(check_date, datetime) \
            else str(check_date or "")
        detail = " · ".join(x for x in (
            f"Measurable: {measurable}" if measurable else "",
            f"Check: {cd}" if cd else "",
            f"Notes: {notes}" if notes else "") if x)
        c.execute(
            "INSERT INTO falsifiers(name,status,detail,sort_order) VALUES(?,?,?,?)",
            (str(name).strip(), str(status).strip() if status else "OPEN",
             detail, int(str(b).strip())),
        )
    report["falsifiers"] = fo


def _parse_opp(c, opp, path):
    labels = {
        "date went 100% cash": "opp_sellout_date",
        "total portfolio value": "opp_cash_baseline",
        "locked annual rate": "opp_sgov_rate",
        "s&p 500 all-time high": "opp_ath_close",
        "s&p 500 ath date": "opp_ath_date",
    }
    for row in opp.iter_rows(min_row=1, max_row=opp.max_row):
        b = row[1].value if len(row) > 1 else None
        d = row[3].value if len(row) > 3 else None
        if not b or d is None:
            continue
        for frag, key in labels.items():
            if str(b).strip().lower().startswith(frag):
                db.set_meta(c, key, _cell_date(d) or d)
    wbf = openpyxl.load_workbook(path, data_only=False)
    oppf = wbf[opp.title]
    formulas = {cell.coordinate: cell.value
                for r in oppf.iter_rows() for cell in r
                if isinstance(cell.value, str) and cell.value.startswith("=")}
    db.set_meta(c, "opp_formulas", json.dumps(formulas))
    db.set_meta(c, "opp_source", f"seed workbook '{opp.title}' tab")


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def parse_guide(c, wb):
    """Indicator Guide tab -> meta['indicator_guide'] as {label: text}.
    Guide names differ slightly from Watch labels ('Sahm Rule' vs 'Sahm Rule
    (3mo unemployment rise)'), so entries are matched by normalized
    containment against the registry."""
    guide = _sheet(wb, "guide")
    if guide is None:
        return 0
    entries = {}
    for row in guide.iter_rows(min_row=1, max_row=guide.max_row):
        b = row[1].value if len(row) > 1 else None
        cc = row[2].value if len(row) > 2 else None
        if not b or not cc or "📁" in str(b) or "📚" in str(b):
            continue
        entries[str(b).strip()] = str(cc).strip()
    inds = c.execute("SELECT id, label FROM indicators").fetchall()
    matched = {}
    for name, text in entries.items():
        n = _norm(name)
        for ind in inds:
            ln = _norm(ind["label"])
            # containment either way, or a long shared prefix — covers pairs
            # like 'Conference Board LEI (Leading Economic Index)' vs
            # 'Conference Board LEI (YoY %)'
            if (n in ln or ln in n
                    or (min(len(n), len(ln)) >= 12
                        and (ln.startswith(n[:16]) or n.startswith(ln[:16])))):
                matched[ind["label"]] = text
                break
    db.set_meta(c, "indicator_guide", json.dumps(matched))
    return len(matched)


def _parse_log(c, logt, report):
    n = 0
    for row in logt.iter_rows(min_row=1, max_row=logt.max_row):
        vals = [row[i].value if len(row) > i else None for i in range(1, 5)]
        d = _cell_date(vals[0])
        if d is None:
            continue  # preamble, header, blanks — only real dated rows import
        c.execute(
            "INSERT INTO update_log(date,title,type,note) VALUES(?,?,?,?)",
            (d, str(vals[1] or ""), str(vals[2] or ""), str(vals[3] or "")),
        )
        n += 1
    report["log_rows"] = n


# Legitimate unit gaps between a source and the workbook: percent<->fraction
# (100), thousands (1e3), millions (1e6). ×10 is never a real unit mismatch —
# a ratio near 10 is genuine drift (learned the hard way from Hormuz 34→10).
ALLOWED_SCALES = {1e-6, 1e-3, 1e-2, 1e2, 1e3, 1e6}


def derive_scale(seed_value, fetched_value):
    """Snap seed/fetched to an allowed power-of-ten unit gap, else 1."""
    if not seed_value or not fetched_value:
        return 1.0
    ratio = abs(seed_value / fetched_value)
    if ratio <= 0:
        return 1.0
    snap = 10.0 ** round(math.log10(ratio))
    if snap in ALLOWED_SCALES and 0.4 < ratio / snap < 2.5:
        return snap
    return 1.0


def calibrate_indicator(c, ind, fetched_value):
    """Lock in the unit scale on an indicator's FIRST successful fetch,
    referenced against its seed observation (observation #1). Called from the
    import sweep and from refresh() for rows whose source wasn't reachable at
    import time (e.g. all FRED rows until the API key lands)."""
    seed = c.execute(
        "SELECT value FROM observations WHERE indicator_id=? "
        "ORDER BY id ASC LIMIT 1", (ind["id"],)).fetchone()
    scale = derive_scale(seed["value"] if seed else None, fetched_value)
    c.execute("UPDATE indicators SET scale=?, calibrated=1 WHERE id=?",
              (scale, ind["id"]))
    return scale


def _calibrate(report, only_ids=None):
    """Import-time calibration sweep + first live observations."""
    with db.conn() as c:
        inds = c.execute(
            "SELECT * FROM indicators WHERE fetcher IS NOT NULL").fetchall()
    if only_ids is not None:
        inds = [i for i in inds if i["id"] in only_ids]
    inds = sorted(inds, key=lambda i: (
        CALIBRATE_FIRST.index(i["fetcher"])
        if i["fetcher"] in CALIBRATE_FIRST else 99))
    for ind in inds:
        obs = run_fetcher(ind["fetcher"])
        if obs is None or obs["value"] in (None, 0):
            report["no_first_fetch"].append(ind["label"])
            continue  # stays uncalibrated; refresh() calibrates on first success
        with db.conn() as c:
            scale = calibrate_indicator(c, ind, obs["value"])
            val = obs["value"] * scale
            db.record(c, ind["id"], value=round(val, 6) if abs(val) < 1e6
                      else round(val, 2),
                      source=obs["source"], source_count=obs["source_count"],
                      asof=obs["asof"])
        if scale != 1:
            report["scaled"][ind["label"]] = scale
        report["first_fetch"] += 1


def sync_seed(path=None):
    """Idempotent follow-up to import_seed (added 2026-09-06 07:10 PDT): add
    Watch rows present in the seed workbook but not yet registered (labels are
    UNIQUE), seed their observation #1, then calibrate + first-fetch ONLY the
    new wired rows. Existing rows are never touched. Before this, a new row
    (fertilizer, 07-19) meant hand-inserting — import_seed refuses to run once
    data exists."""
    path = Path(path) if path else find_seed()
    if path is None:
        raise FileNotFoundError("seed workbook not found")
    report = {"added": [], "unwired": [], "indicators": 0, "first_fetch": 0,
              "no_first_fetch": [], "scaled": {}}
    with db.conn() as c:
        have = {r["label"] for r in c.execute("SELECT label FROM indicators")}
        before = {r["id"] for r in c.execute("SELECT id FROM indicators")}
        wb = openpyxl.load_workbook(path, data_only=True)
        _parse_watch(c, _sheet(wb, "watch") or wb[wb.sheetnames[0]], report,
                     skip_labels=have)
        new_ids = {r["id"] for r in c.execute("SELECT id FROM indicators")} - before
    if new_ids:
        _calibrate(report, only_ids=new_ids)
        with db.conn() as c:
            db.log(c, "Seed rows synced", "system",
                   f"{len(report['added'])} added from {path.name}: "
                   + "; ".join(report["added"])[:1400])
    return report


def rewire_existing():
    """Wire rows imported as manual that now match a WIRING pattern (added
    2026-09-22 07:50 PDT for Credit Card Delinquency -> fred:DRCCLACBS on
    Sam's ruling). NULL -> wired transitions only; never un-wires. Newly wired
    rows are first-fetched + calibrated directly (as the import sweep does) so
    the feed's own reference-period asof becomes the latest observation rather
    than sitting behind a hand entry's later asof under the never-regress guard."""
    report = {"rewired": [], "first_fetch": 0, "no_first_fetch": [], "scaled": {}}
    ids = set()
    with db.conn() as c:
        for r in c.execute("SELECT id, label FROM indicators WHERE fetcher IS NULL").fetchall():
            key = wire_label(r["label"])
            if key:
                c.execute("UPDATE indicators SET fetcher=?, is_manual=0 WHERE id=?",
                          (key, r["id"]))
                report["rewired"].append(f"{r['label']} -> {key}")
                ids.add(r["id"])
    if ids:
        _calibrate(report, only_ids=ids)
        with db.conn() as c:
            db.log(c, "Rows wired to live feeds", "system",
                   "; ".join(report["rewired"])[:1400])
    return report


def import_seed(force=False):
    """Full import: registry, falsifiers, opp-cost constants, log history,
    seed values as observation #1, then calibration + first live sweep."""
    path = find_seed()
    if path is None:
        raise FileNotFoundError(
            f"Seed workbook not found. Drop {config.SEED_FILENAME} into "
            f"{config.SEED_DIR} or the Drive ClaudeWorkspace-Inbox."
        )
    with db.conn() as c:
        if not force and c.execute("SELECT COUNT(*) n FROM indicators").fetchone()["n"]:
            raise RuntimeError("Registry already imported; pass force=True to re-run.")

        wb = openpyxl.load_workbook(path, data_only=True)
        report = {"indicators": 0, "unwired": [], "falsifiers": 0,
                  "log_rows": 0, "sheets": wb.sheetnames,
                  "first_fetch": 0, "no_first_fetch": [], "scaled": {}}

        _parse_watch(c, _sheet(wb, "watch") or wb[wb.sheetnames[0]], report)
        report["guide_entries"] = parse_guide(c, wb)
        fals = _sheet(wb, "falsif")
        if fals:
            _parse_falsifiers(c, fals, report)
        opp = _sheet(wb, "opportunit")
        if opp:
            _parse_opp(c, opp, path)
        logt = _sheet(wb, "log")
        if logt:
            _parse_log(c, logt, report)

        db.set_meta(c, "seed_path", str(path))

    _calibrate(report)

    with db.conn() as c:
        db.set_meta(c, "seed_imported_at", db.now_iso())
        db.set_meta(c, "seed_import_report", json.dumps(report))
        db.log(c, "Seed workbook imported", "system",
               f"{report['indicators']} indicators, {report['falsifiers']} "
               f"falsifiers, {report['log_rows']} log rows from {path.name}; "
               f"first live fetch OK for {report['first_fetch']}; unit scales "
               f"calibrated: {len(report['scaled'])}; manual/unwired: "
               f"{len(report['unwired'])} ({', '.join(report['unwired'][:8])}"
               f"{'…' if len(report['unwired']) > 8 else ''})")
    return report
