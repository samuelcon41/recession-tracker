# Recession Indicators Tracker — ops

Live dashboard: **http://macmini-server.tailcb88ee.ts.net:8330** (tailnet-only;
the server binds 100.89.15.83, nothing is exposed publicly).

## What it is
The live version of `Recession_Indicators_Tracker.xlsx`. The workbook is the
schema: the registry is parsed from it, the Excel export regenerates it. SQLite
(`data/tracker.db`) is the system of record; every value carries source +
timestamp; the Update Log is append-only; judgment rows are manual-entry only.

## First boot checklist
1. **Seed workbook** — drop `Recession_Indicators_Tracker.xlsx` into `seed/`
   or into Drive → `ClaudeWorkspace-Inbox`. Auto-imports within 10 min (or
   dashboard → "Import now"). Import writes the registry + observation #1 per
   indicator, then runs the first full refresh (the stale cells self-heal).
2. **FRED key** (free, fred.stlouisfed.org → API key) → `.env` `FRED_API_KEY=`.
   Without it ~13 series can't fetch (dashboard shows a warning banner).
3. **EIA key** (free, eia.gov/opendata) → `.env` `EIA_API_KEY=`. Optional —
   without it gas is AAA-only and wears the ⚑1 badge forever.
4. Restart after .env changes (below).

## Service control
```
launchctl load  ~/Library/LaunchAgents/com.sam.recession-tracker.plist   # start
launchctl unload ~/Library/LaunchAgents/com.sam.recession-tracker.plist  # stop
launchctl kickstart -k gui/501/com.sam.recession-tracker                 # restart
tail -f ~/recession-tracker/data/server.log
```

## Schedules (all America/Los_Angeles, APScheduler in-process)
| When | What |
|---|---|
| Mon–Fri 6:00–12:30 every 30 min | market prices + crack spread + drawdown |
| Mon–Fri 13:05 | daily close snapshot (permanent, `is_close=1`) |
| daily 06:00 | FRED series; AAA/EIA gas + duration clock + NAHB |
| daily 06:10 / 06:15 | PortWatch Hormuz; Kalshi + Polymarket |
| daily 05:45 | backup: xlsx snapshot + SQLite copy → `data/backups/`, keep 30 |
| every 10 min | seed-workbook watcher (until first import) |

Failed fetches never write — the last good value keeps its date and the
dashboard shows STALE with the age. Delta-only Update Log rows.

## Excel export
Dashboard → "⬇ Excel". Loads the pristine seed as template, updates values,
appends `Source: {source}, {date}` to notes for changed rows, appends new
Update Log rows, sets full-recalc-on-open, saves to `data/exports/` with a
date suffix. If LibreOffice (`soffice`) is ever installed, exports get a true
headless recalc pass automatically.

## Backup / restore
- `data/backups/` gets nightly `tracker-YYYY-MM-DD.db` + xlsx snapshots
  (Backblaze covers the boot drive, so these ride along).
- Restore: stop service, copy a backup over `data/tracker.db`, start.
- The seed file in `seed/` is read-only input — never edited by the system.

## Known deferred items (v1 honesty list)
- PortWatch ArcGIS endpoints are best-effort candidates; if they 404 the row
  goes stale and manual entry covers it (Kpler-via-news as corroboration).
- Kalshi/Polymarket market identifiers are `.env`-overridable; contract
  tickers roll and may need updating.
- Opportunity-cost math uses simple SGOV accrual with handoff-spec constants
  until the seed tab's parsed constants supersede them (flagged on the page).
- Falsifier cell write-back in the export is name-match best-effort until the
  real tab layout is inspected.
