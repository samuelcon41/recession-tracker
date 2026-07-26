"""Central config. Secrets live in .env (KEY=VALUE lines), never in code."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_DIR = ROOT / "seed"
SEED_FILENAME = "Recession_Indicators_Tracker.xlsx"
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "tracker.db"
BACKUP_DIR = DATA_DIR / "backups"

# Durable xlsx artifacts belong in Claude Drive (Sam's standing preference), but
# Claude Drive moved to Tank on 2026-07-25 and this app runs under launchd, which
# cannot write /Volumes/Media (TCC). So exports are written locally and PUBLISHED
# to the Drive via loopback WebDAV — see publish_export() below. The old
# CloudStorage path is a FROZEN mirror as of 07-25; writing there stranded
# exports outside the backed-up drive.
_LOCAL_EXPORTS = DATA_DIR / "exports"
DRIVE_EXPORTS_REL = "Projects/recession-tracker/exports"
_PUBLISH_BIN = Path.home() / "bin/claude-drive-put"


def export_dir():
    _LOCAL_EXPORTS.mkdir(parents=True, exist_ok=True)
    return _LOCAL_EXPORTS


def publish_export(path):
    """Push a finished export into Claude Drive. Never fatal: the local copy is
    the real artifact, so a Drive hiccup must not fail the export."""
    import logging
    import subprocess
    if not _PUBLISH_BIN.exists():
        return False
    try:
        p = subprocess.run([str(_PUBLISH_BIN), str(path),
                            "%s/%s" % (DRIVE_EXPORTS_REL, Path(path).name)],
                           timeout=180, capture_output=True)
    except Exception as e:
        logging.getLogger(__name__).warning("drive publish failed: %r", e)
        return False
    if p.returncode != 0:
        logging.getLogger(__name__).warning(
            "drive publish failed: %s",
            (p.stdout or b"").decode("utf-8", "replace").strip())
        return False
    return True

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
