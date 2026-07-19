"""SQLite system of record.

Hard rules enforced here:
  - every observation carries source + timestamps (NOT NULL)
  - update_log is append-only (no update/delete helpers exist)
  - manual/judgment writes must carry a non-blank note (checked in web layer too)
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS indicators (
    id INTEGER PRIMARY KEY,
    label TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    threshold_raw TEXT,            -- as shown in the workbook (may be text like '2.0M')
    threshold_num REAL,            -- parsed numeric form when derivable
    direction TEXT,                -- 'above' | 'below' | NULL (informational rows)
    seed_note TEXT,
    fetcher TEXT,                  -- key into fetchers.WIRING; NULL = manual/judgment row
    is_manual INTEGER NOT NULL DEFAULT 0,
    scale REAL NOT NULL DEFAULT 1, -- source units -> workbook units
    calibrated INTEGER NOT NULL DEFAULT 0, -- scale locked after first good fetch
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY,
    indicator_id INTEGER NOT NULL REFERENCES indicators(id),
    value REAL,                    -- numeric value when the row is numeric
    value_text TEXT,               -- textual value for judgment rows (e.g. Strait 0.75 DETERIORATING)
    source TEXT NOT NULL,
    source_count INTEGER NOT NULL DEFAULT 1,
    asof TEXT NOT NULL,            -- the data's own date (YYYY-MM-DD)
    fetched_at TEXT NOT NULL,      -- wall-clock ISO timestamp of the write
    is_close INTEGER NOT NULL DEFAULT 0,  -- 1 = permanent daily-close snapshot
    CHECK (value IS NOT NULL OR value_text IS NOT NULL),
    CHECK (source <> '')
);
CREATE INDEX IF NOT EXISTS obs_by_ind ON observations(indicator_id, fetched_at);
CREATE TABLE IF NOT EXISTS update_log (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,            -- col B
    title TEXT NOT NULL,           -- col C
    type TEXT NOT NULL,            -- col D
    note TEXT NOT NULL             -- col E
);
CREATE TABLE IF NOT EXISTS falsifiers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT,
    detail TEXT,
    ruling TEXT,
    ruled_at TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL,             -- rule identity, e.g. 'gas-recross'
    message TEXT NOT NULL,
    fired_at TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def now_iso():
    return datetime.now(ZoneInfo(config.TZ)).isoformat(timespec="seconds")


def today():
    return datetime.now(ZoneInfo(config.TZ)).strftime("%Y-%m-%d")


@contextmanager
def conn():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with conn() as c:
        c.executescript(SCHEMA)


def log(c, title, type_, note, date=None):
    """Append-only Update Log write. Mirrors workbook cols B–E."""
    c.execute(
        "INSERT INTO update_log(date,title,type,note) VALUES(?,?,?,?)",
        (date or today(), title, type_, note),
    )


def record(c, indicator_id, *, value=None, value_text=None, source, source_count=1,
           asof=None, is_close=0):
    """Write one observation. Refuses sourceless writes by schema CHECK."""
    c.execute(
        "INSERT INTO observations(indicator_id,value,value_text,source,source_count,"
        "asof,fetched_at,is_close) VALUES(?,?,?,?,?,?,?,?)",
        (indicator_id, value, value_text, source, source_count,
         asof or today(), now_iso(), is_close),
    )


def latest(c, indicator_id):
    return c.execute(
        "SELECT * FROM observations WHERE indicator_id=? "
        "ORDER BY fetched_at DESC, id DESC LIMIT 1",
        (indicator_id,),
    ).fetchone()


def history(c, indicator_id, limit=120):
    rows = c.execute(
        "SELECT value, asof, fetched_at FROM observations "
        "WHERE indicator_id=? AND value IS NOT NULL "
        "ORDER BY fetched_at DESC, id DESC LIMIT ?",
        (indicator_id, limit),
    ).fetchall()
    return list(reversed(rows))


def get_meta(c, key, default=None):
    row = c.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(c, key, value):
    c.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )
