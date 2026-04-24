from pathlib import Path
import os


APP_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = APP_ROOT / "app" / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "helixarchive.duckdb"

DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = os.getenv("HELIXARCHIVE_OLLAMA_MODEL", "llama3")


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(
            f"Environment variable {name}={raw!r} is not a valid integer."
        ) from exc


MAX_UPLOAD_BYTES: int = _env_int(
    "HELIXARCHIVE_MAX_UPLOAD_BYTES",
    2 * 1024 * 1024 * 1024,   # 2 GiB
)

RESEARCH_DISCLAIMER = (
    "For Research and Educational Use Only. Not for Clinical or Diagnostic Use."
)


def ensure_local_storage() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
