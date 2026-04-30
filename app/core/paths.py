import logging
from pathlib import Path

from app.core.config import DATA_DIR

logger = logging.getLogger(__name__)


def _safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name
