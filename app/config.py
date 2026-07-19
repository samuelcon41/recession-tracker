"""Central config. Secrets live in .env (KEY=VALUE lines), never in code."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = ROOT / "seed"
SEED_FILENAME = "Recession_Indicators_Tracker.xlsx"
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "tracker.db"
BACKUP_DIR = DATA_DIR / "backups"

# Durable xlsx artifacts belong in Claude Drive (Sam's standing preference) —
# that folder gets nightly local backup + Backblaze. Fall back to local data/
# if Drive isn't mounted so an export never fails.
_DRIVE_EXPORTS = Path.home() / (
    "Library/CloudStorage/GoogleDrive-samuelcon41@gmail.com/My Drive/"
    "Claude Drive/Projects/recession-tracker/exports"
)
_LOCAL_EXPORTS = DATA_DIR / "exports"


def export_dir():
    if _DRIVE_EXPORTS.parent.exists():
        _DRIVE_EXPORTS.mkdir(exist_ok=True)
        return _DRIVE_EXPORTS
    return _LOCAL_EXPORTS

# Drive inbox watched for the seed workbook (Sam can drop it there from any device)
DRIVE_INBOX = Path.home() / (
    "Library/CloudStorage/GoogleDrive-samuelcon41@gmail.com/My Drive/ClaudeWorkspace-Inbox"
)

BIND_HOST = os.environ.get("RT_BIND", "100.89.15.83")  # tailnet interface only
PORT = int(os.environ.get("RT_PORT", "8330"))

TZ = "America/Los_Angeles"

# Sept 30, 2026 hard review (falsifier framework)
HARD_REVIEW_DATE = "2026-09-30"

# Opportunity-cost constants from the handoff spec. The seed workbook's
# Opportunity Cost tab is authoritative — parse_seed overwrites these in the
# meta table when it runs. Until then they are flagged provisional.
OPP_CASH_BASELINE = 363367.0
OPP_SGOV_RATE = 0.0391
OPP_ATH_CLOSE = 7609.78
OPP_ATH_DATE = "2026-06-02"
OPP_SELLOUT_DATE = "2026-06-02"  # provisional; corrected from workbook tab

GAS_THRESHOLD = 4.00
# Gas duration clock anchors (handoff spec §4); superseded by stored history
GAS_CROSS_UP = "2026-04-02"
GAS_CROSS_DOWN = "2026-06-17"


def load_env():
    """Load .env into os.environ (no external dep)."""
    envf = ROOT / ".env"
    if envf.exists():
        for line in envf.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())


load_env()
FRED_API_KEY = os.environ.get("FRED_API_KEY", "")
