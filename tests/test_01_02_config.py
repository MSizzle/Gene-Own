"""Tests for MAX_UPLOAD_BYTES and _env_int in app/core/config.py (plan 01-02, Task 1)."""
import importlib
import os
import sys

import pytest


def _reload_config(env: dict | None = None):
    """Reload app.core.config with optional env overrides."""
    for mod_name in list(sys.modules.keys()):
        if "app.core.config" in mod_name:
            del sys.modules[mod_name]
    if env:
        for k, v in env.items():
            os.environ[k] = v
    try:
        import app.core.config as cfg
        return cfg
    finally:
        if env:
            for k in env:
                os.environ.pop(k, None)


def test_max_upload_bytes_default():
    """MAX_UPLOAD_BYTES defaults to 2 GiB when env var is unset."""
    os.environ.pop("HELIXARCHIVE_MAX_UPLOAD_BYTES", None)
    from app.core.config import MAX_UPLOAD_BYTES  # noqa: PLC0415
    assert MAX_UPLOAD_BYTES == 2 * 1024 * 1024 * 1024


def test_max_upload_bytes_env_override():
    """HELIXARCHIVE_MAX_UPLOAD_BYTES=1024 overrides the default."""
    cfg = _reload_config({"HELIXARCHIVE_MAX_UPLOAD_BYTES": "1024"})
    assert cfg.MAX_UPLOAD_BYTES == 1024


def test_max_upload_bytes_env_invalid_raises():
    """Non-numeric HELIXARCHIVE_MAX_UPLOAD_BYTES raises RuntimeError at import."""
    with pytest.raises(RuntimeError, match="HELIXARCHIVE_MAX_UPLOAD_BYTES"):
        _reload_config({"HELIXARCHIVE_MAX_UPLOAD_BYTES": "notanint"})


def test_env_int_helper_exists():
    """_env_int helper is importable from config module."""
    from app.core.config import _env_int  # noqa: PLC0415
    assert callable(_env_int)


def test_existing_symbols_unchanged():
    """Pre-existing config symbols are not modified."""
    from app.core.config import (  # noqa: PLC0415
        DATA_DIR,
        DB_PATH,
        DEFAULT_OLLAMA_BASE_URL,
        DEFAULT_OLLAMA_MODEL,
        UPLOAD_DIR,
        ensure_local_storage,
    )
    assert callable(ensure_local_storage)
    assert DEFAULT_OLLAMA_BASE_URL == "http://localhost:11434"
