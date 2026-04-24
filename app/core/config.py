from pathlib import Path
import os


APP_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = APP_ROOT / "app" / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "helixarchive.duckdb"

DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = os.getenv("HELIXARCHIVE_OLLAMA_MODEL", "llama3")

RESEARCH_DISCLAIMER = (
    "For Research and Educational Use Only. Not for Clinical or Diagnostic Use."
)


def ensure_local_storage() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
