import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

VERSION = "1.0.0"


def _get_git_sha() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parents[2],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return "unknown"


GIT_SHA = _get_git_sha()
STARTED_AT = datetime.now(timezone.utc).isoformat()
BUILD_ID = f"{VERSION}+{GIT_SHA[:7]}" if GIT_SHA != "unknown" else f"{VERSION}+dev"

# D-08: Single diagnostic log on unknown git_sha path
if GIT_SHA == "unknown":
    logger.info("Git SHA unavailable; build_info.GIT_SHA = 'unknown'")
