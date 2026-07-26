"""Excel export round-trip (handoff §3): load the pristine seed workbook as
template, write current values + note convention, append new Update Log rows,
force full recalc on open, save with date suffix. Every export starts from the
seed file, so appended source notes never compound.

Recalc: no LibreOffice on this Mac, so the workbook's fullCalcOnLoad flag is
set (Excel/Numbers recalculate every formula on open). If `soffice` ever
appears on PATH the exporter upgrades itself to a true headless recalc pass.
"""
import json
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import openpyxl

from . import config, db, registry


def _fmt_date(asof):
    try:
        d = datetime.strptime(asof[:10], "%Y-%m-%d")
        return f"{d.month}/{d.day}/{str(d.year)[2:]}"
    except Exception:
        return asof


def build(out_dir=None, log_row=True):
    seed = registry.find_seed()
    if seed is None:
        raise FileNotFoundError("No seed workbook; cannot export.")
    wb = openpyxl.load_workbook(seed)  # formulas intact
    watch = None
    for name in wb.sheetnames:
        if "watch" in name.lower():
            watch = wb[name]
            break
    watch = watch or wb[wb.sheetnames[0]]

    with db.conn() as c:
        inds = {i["label"]: i for i in
                c.execute("SELECT * FROM indicators").fetchall()}
        latest = {label: db.latest(c, i["id"]) for label, i in inds.items()}
        report = json.loads(db.get_meta(c, "seed_import_report", '{"log_rows": 0}'))
        seed_log_rows = int(report.get("log_rows", 0))
        log_rows = c.execute(
            "SELECT date,title,type,note FROM update_log ORDER BY id").fetchall()
        fals = c.execute(
            "SELECT * FROM falsifiers ORDER BY sort_order").fetchall()

    for row in watch.iter_rows(min_row=1, max_row=watch.max_row):
        b = row[1].value if len(row) > 1 else None
        if not b:
            continue
        label = str(b).strip()
        ind, obs = inds.get(label), latest.get(label)
        if ind is None or obs is None:
            continue
        cur_cell, note_cell = row[2], row[6] if len(row) > 6 else None
        new_val = obs["value"] if obs["value"] is not None else obs["value_text"]
        old_val = cur_cell.value
        if isinstance(old_val, (int, float)) and isinstance(new_val, (int, float)):
            changed = abs(float(old_val) - float(new_val)) > 1e-9
        else:
            changed = str(old_val) != str(new_val)
        cur_cell.value = new_val
        if note_cell is not None and changed:
            tag = f"Source: {obs['source']}, {_fmt_date(obs['asof'])}"
            note_cell.value = (f"{note_cell.value} | {tag}"
                               if note_cell.value else tag)

    # falsifier rulings: rows are B=#, C=name, F=status (real workbook layout);
    # match by number, write ruled status to F. Export works on a copy — the
    # seed file is never touched.
    ruled = {f["sort_order"]: f for f in fals if f["ruling"]}
    for name in wb.sheetnames:
        if "falsif" in name.lower():
            sheet = wb[name]
            for row in sheet.iter_rows(min_row=1, max_row=sheet.max_row):
                b = row[1].value if len(row) > 1 else None
                if b is not None and str(b).strip().isdigit():
                    f = ruled.get(int(str(b).strip()))
                    if f and len(row) > 5:
                        row[5].value = f["status"]
            break

    # Update Log: append rows added since seed import after the last used row
    for name in wb.sheetnames:
        if "log" in name.lower():
            sheet = wb[name]
            last = max((r[0].row for r in
                        sheet.iter_rows(min_col=2, max_col=2)
                        if r[0].value not in (None, "")), default=1)
            for lr in log_rows[seed_log_rows:]:
                last += 1
                for col, key in zip((2, 3, 4, 5), ("date", "title", "type", "note")):
                    sheet.cell(row=last, column=col, value=lr[key])
            break

    wb.calculation.fullCalcOnLoad = True
    out_dir = Path(out_dir or config.export_dir())
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"Recession_Indicators_Tracker_{db.today()}.xlsx"
    wb.save(out)

    if shutil.which("soffice"):  # true recalc when LibreOffice is available
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["soffice", "--headless", "--convert-to", "xlsx",
                            "--outdir", td, str(out)],
                           capture_output=True, timeout=120)
            conv = Path(td) / out.name
            if conv.exists():
                shutil.copy2(conv, out)

    # Publish to Claude Drive on Tank (best-effort; local copy is authoritative)
    config.publish_export(out)

    if log_row:
        with db.conn() as c:
            db.log(c, "Excel export generated", "export", out.name)
    return out
