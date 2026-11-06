# Recession Indicators Tracker — ops

Live dashboard: **http://macmini-server.tailcb88ee.ts.net:8330** (tailnet-only;
the server binds 100.89.15.83, nothing is exposed publicly).

## What it is
The live version of `Recession_Indicators_Tracker.xlsx`. The workbook is the
schema: the registry is parsed from it, the Excel export regenerates it. SQLite
(`data/tracker.db`) is the system of record; every value carries source +
timestamp; the Update Log is append-only; judgment rows are manual-entry only.

## First boot checklist
1. ~~Seed workbook~~ **DONE 2026-07-19** — imported from the canonical copy in
   `Claude Drive/Projects/recession-tracker/` (44 indicators, 6 falsifiers,
   28 log rows). Re-import: replace `seed/Recession_Indicators_Tracker.xlsx`,
   then `venv/bin/python -c "from app import registry; registry.import_seed(force=True)"`
   — but note force re-import resets nothing; it errors if data exists. To
   rebuild from scratch: stop service, delete `data/tracker.db`, start.
2. **FRED key** (free, fred.stlouisfed.org → API key) → `.env` `FRED_API_KEY=`.
   Without it ~22 series can't fetch (dashboard shows a warning banner; those
   rows sit on their 7/16 seed values going stale). Unit scales for FRED rows
   self-calibrate on their first successful fetch.
3. **EIA key** (free, eia.gov/opendata) → `.env` `EIA_API_KEY=`. Optional —
   without it gas is AAA-only and wears the ⚑1 badge forever.
4. Restart after .env changes (below).
5. Optional: Kalshi tickers for the GDP-recession and gas-≥$4 rows are unknown
   (`.env` `KALSHI_GDP_MARKET=` / `KALSHI_GAS_MARKET=`); the NBER row is wired
   to `KXRECSSNBER-26`, which currently has no liquidity — all three show the
   seed values until they trade / are identified.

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

## Adding indicator rows (since 2026-09-06 07:20 PDT)
The seed workbook is the schema. To add rows: append them to `Recession Watch`
in `seed/Recession_Indicators_Tracker.xlsx` (label / current / threshold /
direction / note — leave threshold+direction blank for informational rows),
mirror the file to `~/ClaudeDrive/Projects/recession-tracker/` (archive the old
copy under `~/ClaudeDrive/Archive/recession-tracker/`), add a `WIRING` pattern
if a feed exists, then:

    venv/bin/python -c "from app import registry; print(registry.sync_seed())"
    launchctl kickstart -k gui/501/com.sam.recession-tracker

`sync_seed` is idempotent — it inserts only labels not yet registered, seeds
observation #1 from column C, and first-fetches/calibrates the new wired rows.
**The kickstart is not optional**: APScheduler runs in-process, so code and
wiring changes do nothing until the service restarts (this cost 8 nightly
exports in July).

Category blocks whose name starts with `FOLK INDICATORS` are excluded from the
headline `x/45` count and `/api/summary` (`status.is_scored`). The folk block
(7 rows: Ulta/SPY, cardboard IP YoY, clothing-sales proxy, McDonald's,
champagne, stripper, hemline) was added 2026-09-06; 3 wired, 4 manual.

## Wiring a row that was imported as manual (since 2026-09-22 07:50 PDT)
Add/adjust the `WIRING` pattern (and loosen `JUDGMENT` if it was catching the
label), then `venv/bin/python -c "from app import registry; print(registry.rewire_existing())"`
+ kickstart. `rewire_existing` only promotes NULL → wired, first-fetches and
calibrates the row directly so the feed's reference-period asof becomes the
latest observation (a hand entry's later asof would otherwise block the feed
under the never-regress guard). First use: Credit Card Delinquency Rate →
`fred:DRCCLACBS` (quarterly; STALE_AFTER 240d).

## Supply-side rows + cut ledger (Phase 2, Sam's rulings 2026-10-07 09:01 PDT)
`fetchers/oil.py` → "Gulf crude output vs pre-war": EIA STEO API (EIA_API_KEY)
sum of COPR_SA+COPR_IZ+COPR_KU+COPR_IR+PAPR_TC+PAPR_QA for the latest month
before the current one ÷ the same sum for 2026-02 (fraction; below 0.90 warns;
STALE_AFTER 45d; daily in the 06:00 gas group). "Global oil inventory draw
since Feb 2026 (M bbl)" is MANUAL from the IEA OMR highlights (mid-month).
Falsifier #5's clock now starts when the output ratio is ≥ 0.95 for two
consecutive months (was: verified Strait reopening). Hormuz transits = AIS-
visible only. The cut row is a TRAILING-90-DAY ledger score (`app/cuts.py`;
events in meta `cut_events`; `python -m app.cuts list|add`); rules: 2-source
cut/withdrawal by a ≥$5B-revenue name = 1.0, withheld outlook = 0.5, non-US
only with significant US share. Sheet rows are found by LABEL, never by DB id
(the 2026-10-07 first pass asserted on row 27 = the DB id and aborted — safely).

## Trends dashboard (Sam's go 2026-10-08 22:05 PDT; Phase 1)
`/trends` — one Chart.js small-multiple per row (vendored `static/chart.umd.js`
4.4.4, no CDN), grouped by category, 2 columns on the phone / 4 on desktop;
dashed threshold line, red frame + line when triggered, 30-day arrow in the
head; tap → `/trend/{id}`: interactive chart (hover shows value + source,
30d/90d/all), stats, which falsifier the row feeds, the guide WHAT/WHY, every
observation, prev/next and same-category links. `/api/series/{id}[?days=N]`
serves the points. Series = ONE point per data date (`trend.series`: the last
observation written for that asof — the 13:05 close for market rows, the
latest revision for reference-period series). Watch-page labels now link to
the detail page. Percent moves are relative to max(prior value, warn level).
Verify visually with headless Chrome (`--headless=new --screenshot`, fresh
`--user-data-dir`, poll + pkill); in zsh never name loop variables `path` or
`GID` — both are reserved and silently break the shell.

## Trends dashboard Phase 2 (Sam's go 2026-10-08 22:15 PDT)
Top of `/trends`: the daily **thesis-trend-score history** (for/against/flat
counts, 30-day window, from the first day with 30 days of history —
`trend.score_history`, cached in meta `trend_score_daily`, today recomputed on
each load) and the **opportunity-cost** chart (cash at the SGOV rate vs holding
the S&P since the 6/2 sell-out; S&P levels parsed from the drawdown row's
source — `trend.opp_cost_series`). Detail pages: **event markers** (▲ hand
entries from observation sources starting 'manual', ⚑ alerts naming the row or
its crossing rule, ✎ non-auto Update Log rows mentioning it — `trend.events_for`;
drawn by a tiny inline Chart.js plugin) plus an expandable events table, and
**Compare with…** (second row on a right-hand axis via `/api/series`, union of
dates, gaps spanned). Both chart pages show a red banner if their script
throws — a missing brace once blanked every chart silently (2026-10-08).

## Trend view + monthly trend report (Sam's rulings 2026-10-06 21:09 PDT)
Sam does not make binary falsifier rulings; he watches trends. `app/trend.py`
scores every thresholded, scored row's 30- and 90-day move (vs what the
dashboard showed then, by fetched_at) as FOR the thesis (toward its trigger
side), AGAINST, or flat (<1%). The watch page shows the arrows per row and a
headline score; `/api/summary` carries `trend30`. No threshold is coded —
ruling D: Sam decides when enough is enough from the data.
`trend_report.py` (LaunchAgent `com.sam.recession-trend-report`, first Monday
07:40, proven by kickstart under launchd 2026-10-06) writes
`~/ClaudeDrive/Reports/<date>-recession-trend.md` + `.docx` (md2docx), appends
the score to meta `trend_history`, logs a row, and sends an fyi via
server-alert (rides the 07:05 roll-up). Run by hand: `venv/bin/python trend_report.py --force`.
The LaunchAgent cannot express "first Monday": it fired on every Monday (10/12,
10/19, 10/26 — days outside its Day 1–7 entries), so `due()` in trend_report.py
skips unless Monday with day <= 7 and prints a skip line to data/trend-report.log
(guard added and verified 2026-10-31 11:58 PDT). A `launchctl kickstart` on any other day
therefore only proves the job starts: use `--force` to exercise the report.
The log is written every Monday that launchd fires, so job-watchdog's freshness
class for it is WEEKLY, not DAILY.
The 90-day window is empty until a row has 90 days of history (2026-10-17 for
the original rows). The falsifier table and its ruling form stay as information.
Never `rm` inside ~/ClaudeDrive to reset a test target — compare mtimes or
move the old file to Archive/ (hard-rules-guard R4 blocks the delete).

## Retiring a row (first done 2026-09-22 08:15 PDT — Kalshi GDP-definition recession)
Never delete a seed row (the col-F status formulas below it would shift onto
the wrong rows): BLANK its label/current/note cells so the parser and the
export skip it, mirror the workbook to Claude Drive (archive the prior copy),
then in the DB `db.log` an archive note carrying every observation and
`DELETE` the observations + indicator. The headline denominator drops.

## Guidance-cut scoring (Sam's rulings 2026-09-22)
Discretionary Earnings Cuts (Q) counts 2-source-verified cuts on
consumer/demand/gas grounds at 1.0 each; a WITHHELD/deferred outlook on those
grounds scores 0.5. Rate-driven homebuilder cuts count when consumer/demand
language is present (Lennar 9/16).

## Kalshi gas row auto-roll (since 2026-09-22)
`predmkt.kalshi_gas` picks the earliest-closing OPEN market at the $4.00
strike in the monthly `KXAAAGASM` series, so the row follows each month's
contract with no config; `KALSHI_GAS_MARKET` pins a ticker, `KALSHI_GAS_STRIKE`
changes the strike.

## S&P all-time-high anchor (since 2026-09-06 17:40 PDT)
`sp_drawdown` and the -10/-20/-30 deployment tranches key off a RUNNING record
close held in meta `sp_ath_close` / `sp_ath_date`, updated only by the 13:05
close snapshot when a close exceeds it (Deployment Triggers Rule 2: the actual
ATH, never intraday). Seeded 7798.99 (2026-08-13). The workbook constants
`opp_ath_close` / `opp_ath_date` (7609.78, 2026-06-02) are the SELL-OUT
reference the Opportunity Cost page compares against and never move. Before
this fix the anchor was frozen at 7609.78 while the index closed 2.5% higher,
so every tranche sat ~2.5% too low. The Opportunity Cost page derives the S&P level
from the drawdown row: it must use the RUNNING anchor for that derivation
(compute.opportunity_cost, fixed 2026-09-22) while still comparing against the
sell-out reference — mixing the two understated the index by the gap between
the anchors and flipped the scoreboard's sign for 16 days.

## Excel export
Dashboard → "⬇ Excel". Loads the pristine seed as template, updates values
(in workbook units — see scale note below), appends `Source: {source}, {date}`
to notes for changed rows, appends new Update Log rows, sets
full-recalc-on-open, saves with a date suffix to
`Claude Drive/Projects/recession-tracker/exports/` (falls back to
`data/exports/` if Drive is unmounted). If LibreOffice (`soffice`) is ever
installed, exports get a true headless recalc pass automatically.

## Unit scales
The workbook stores rates as fractions (0.043) while sources serve percents
(4.3) or thousands. Each indicator's `scale` is calibrated ONCE, on its first
successful fetch, by snapping seed÷fetched to an allowed power of ten (0.01,
100, 1000, 1e6…; ×10 is deliberately excluded — a 10× ratio is real drift,
e.g. Hormuz transits 34→10). All stored observations are workbook-units.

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
