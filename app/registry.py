"""Parse the seed workbook into the indicator registry + observation #1 per row.

The workbook is the schema (handoff §0). Nothing here invents indicator
definitions; it reads them. Layout contract (handoff §3):
  Recession Watch tab — col B label, C current, D threshold, E direction
  ('Above warns'/'Below warns'), F status formula, G note (source + date).
  Category = nearest preceding 📁 section-header row. The category summary
  block sits ABOVE the first 📁 header, so indicator collection starts at the
  first header row.
  Update Log tab — cols B=date, C=title, D=type, E=note.
"""
import json
import re
import shutil
from datetime import datetime

import openpyxl

from . import config, db
from .fetchers import wire_label

DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")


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


def import_seed(force=False):
    """Full import: registry, falsifiers, opp-cost constants, log history,
    and the workbook's current values as observation #1 per indicator."""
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
                  "log_rows": 0, "sheets": wb.sheetnames}

        watch = _sheet(wb, "watch") or wb[wb.sheetnames[0]]
        category, order, started = None, 0, False
        for row in watch.iter_rows(min_row=1, max_row=watch.max_row):
            b = row[1].value if len(row) > 1 else None
            if b is None or str(b).strip() == "":
                continue
            label = str(b).strip()
            cvals = [row[i].value if len(row) > i else None for i in range(2, 7)]
            current, threshold, direction, _status, note = cvals
            is_header = "📁" in label or (
                all(v in (None, "") for v in (current, threshold, direction))
            )
            if "📁" in label:
                category = label.replace("📁", "").strip()
                started = True
                continue
            if not started or is_header:
                continue  # summary block above first 📁 header, or stray header
            dirn = None
            if direction:
                dl = str(direction).lower()
                dirn = "above" if "above" in dl else "below" if "below" in dl else None
            note = str(note).strip() if note else ""
            fetcher = wire_label(label)
            order += 1
            cur = c.execute(
                "INSERT INTO indicators(label,category,threshold_raw,threshold_num,"
                "direction,seed_note,fetcher,is_manual,sort_order) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (label, category or "Uncategorized",
                 str(threshold).strip() if threshold is not None else None,
                 _num(threshold), dirn, note, fetcher,
                 0 if fetcher else 1, order),
            )
            ind_id = cur.lastrowid
            if current is not None and str(current).strip() != "":
                val = _num(current)
                db.record(
                    c, ind_id,
                    value=val,
                    value_text=None if val is not None else str(current).strip(),
                    source=note or "seed workbook (no note)",
                    source_count=1,
                    asof=_note_date(note, "2026-07-16"),
                )
            report["indicators"] += 1
            if not fetcher:
                report["unwired"].append(label)

        fals = _sheet(wb, "falsif")
        if fals:
            fo = 0
            for row in fals.iter_rows(min_row=1, max_row=fals.max_row):
                b = row[1].value if len(row) > 1 else None
                if not b or len(str(b).strip()) < 4 or "falsif" in str(b).lower():
                    continue
                fo += 1
                status = row[2].value if len(row) > 2 else None
                detail = row[3].value if len(row) > 3 else None
                c.execute(
                    "INSERT INTO falsifiers(name,status,detail,sort_order) "
                    "VALUES(?,?,?,?)",
                    (str(b).strip(),
                     str(status).strip() if status else None,
                     str(detail).strip() if detail else None, fo),
                )
            report["falsifiers"] = fo

        opp = _sheet(wb, "opportunit")
        if opp:
            # Authoritative constants + preserve every formula for the export
            # round-trip and for replicating the tab's math exactly.
            wbf = openpyxl.load_workbook(path, data_only=False)
            oppf = wbf[opp.title]
            formulas = {}
            for r in oppf.iter_rows():
                for cell in r:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        formulas[cell.coordinate] = cell.value
            db.set_meta(c, "opp_formulas", json.dumps(formulas))
            for r in opp.iter_rows():
                for cell in r:
                    v = cell.value
                    if isinstance(v, (int, float)):
                        if abs(v - config.OPP_ATH_CLOSE) < 1:
                            db.set_meta(c, "opp_ath_close", v)
                        elif abs(v - config.OPP_CASH_BASELINE) < 2:
                            db.set_meta(c, "opp_cash_baseline", v)
                        elif 0.02 < v < 0.06:
                            db.set_meta(c, "opp_sgov_rate", v)
                        elif 2.0 < v < 6.0:
                            db.set_meta(c, "opp_sgov_rate", v / 100)
                    elif isinstance(v, datetime):
                        d = v.strftime("%Y-%m-%d")
                        if d == config.OPP_ATH_DATE:
                            db.set_meta(c, "opp_ath_date", d)
                        else:
                            db.set_meta(c, "opp_sellout_date", d)
            db.set_meta(c, "opp_source", f"seed workbook '{opp.title}' tab")

        logt = _sheet(wb, "log")
        if logt:
            n = 0
            for row in logt.iter_rows(min_row=1, max_row=logt.max_row):
                vals = [row[i].value if len(row) > i else None for i in range(1, 5)]
                if not vals[0] or str(vals[0]).strip().lower() in ("date", "b"):
                    continue
                d = vals[0]
                d = d.strftime("%Y-%m-%d") if isinstance(d, datetime) else str(d)
                c.execute(
                    "INSERT INTO update_log(date,title,type,note) VALUES(?,?,?,?)",
                    (d, str(vals[1] or ""), str(vals[2] or ""), str(vals[3] or "")),
                )
                n += 1
            report["log_rows"] = n

        db.set_meta(c, "seed_imported_at", db.now_iso())
        db.set_meta(c, "seed_path", str(path))
        db.set_meta(c, "seed_import_report", json.dumps(report))
        db.log(c, "Seed workbook imported", "system",
               f"{report['indicators']} indicators, {report['falsifiers']} falsifiers, "
               f"{report['log_rows']} log rows from {path.name}; "
               f"unwired (manual until wired): {len(report['unwired'])}")
    return report
