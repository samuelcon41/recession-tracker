#!/bin/zsh
# recession-tracker watchdog — liveness + data-pipeline freshness backstop.
# Runs daily 07:30 (com.sam.recession-watchdog), after the 05:45-06:15 jobs.
# Emails via ~/bin/server-alert (headless host convention — Notification
# Center is invisible). The in-process scheduler contains per-source failures
# itself; this catches what it can't: dead process, wedged event loop, or a
# silently-stalled scheduler.
set -u
DB=/Users/samuelcondon/recession-tracker/data/tracker.db
URL=http://100.89.15.83:8330/api/summary
ALERT=/Users/samuelcondon/bin/server-alert

fail() { "$ALERT" "recession-tracker: $1" "$2"; exit 1 }

code=$(curl -s -m 15 -o /dev/null -w '%{http_code}' "$URL" || true)
[[ "$code" == "200" ]] || fail "dashboard down" \
    "GET $URL returned '$code' (expected 200). com.sam.recession-tracker on :8330 is dead or wedged — try: launchctl kickstart -k gui/501/com.sam.recession-tracker"

# query a copy: the live DB is WAL and read-only opens need -shm access
tmp=$(mktemp /tmp/rt-watchdog-XXXXXX.db)
trap 'rm -f "$tmp"' EXIT
cp "$DB" "$tmp"

# gas/polymarket insert every day (their asof advances daily), so a healthy
# scheduler always writes within any 30h window
age_h=$(sqlite3 "$tmp" "SELECT CAST((julianday('now')-julianday(MAX(fetched_at)))*24 AS INT) FROM observations")
[[ -n "$age_h" && "$age_h" -lt 30 ]] || fail "pipeline stalled" \
    "Newest observation is ${age_h:-unknown}h old (limit 30h). The 06:00/06:15 daily jobs write every day when healthy — the APScheduler loop is likely stuck. Check ~/recession-tracker/data/server.log."

# FRED daily series (DFF, OAS, yield curves) delta most weekdays; 5-day limit
# tolerates holiday weekends without paging
fred_d=$(sqlite3 "$tmp" "SELECT CAST(julianday('now')-julianday(MAX(o.fetched_at)) AS INT) FROM observations o JOIN indicators i ON i.id=o.indicator_id WHERE i.fetcher LIKE 'fred%'")
[[ -n "$fred_d" && "$fred_d" -lt 5 ]] || fail "FRED group stale" \
    "No FRED-group write in ${fred_d:-unknown} days (limit 5). Check ~/recession-tracker/data/server.log for 'fetcher fred:' warnings."

# Nightly 05:45 export must exist for TODAY in the local (authoritative) dir.
# Only the local copy is checkable here: the Tank publish target is TCC-gated
# against launchd, and this outage class already went silent once (07-27 →
# 08-02, stale in-process code). Publish failures log 'drive publish failed'
# in server.log via claude-drive-put's nonzero exit.
exp="/Users/samuelcondon/recession-tracker/data/exports/Recession_Indicators_Tracker_$(date '+%Y-%m-%d').xlsx"
[[ -s "$exp" ]] || fail "nightly export missing" \
    "No local export for today: $exp. The 05:45 job's export.build() failed or the service is running stale code (commits need launchctl kickstart -k gui/501/com.sam.recession-tracker). Check ~/recession-tracker/data/server.log."

# Success heartbeat. Without this the script is SILENT on success, so its
# StandardOutPath never changes mtime and an external "did this job run?"
# check (~/bin/job-watchdog) cannot distinguish healthy-and-quiet from dead.
print -r -- "$(date '+%Y-%m-%d %H:%M:%S') ok — dashboard 200, pipeline <30h, FRED <5d, export today"
exit 0
