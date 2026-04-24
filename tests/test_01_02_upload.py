"""Tests for copy_with_size_cap and UploadSizeCapExceeded in app/core/upload.py (plan 01-02, Task 2)."""
import io
import tempfile
from pathlib import Path

import pytest


def test_upload_module_importable():
    """copy_with_size_cap and UploadSizeCapExceeded are importable."""
    from app.core.upload import UploadSizeCapExceeded, copy_with_size_cap  # noqa: PLC0415
    assert callable(copy_with_size_cap)
    assert issubclass(UploadSizeCapExceeded, Exception)


def test_upload_size_cap_exceeded_is_exception_not_runtime_error():
    """UploadSizeCapExceeded extends Exception, not RuntimeError (control-flow signal)."""
    from app.core.upload import UploadSizeCapExceeded  # noqa: PLC0415
    assert issubclass(UploadSizeCapExceeded, Exception)
    assert not issubclass(UploadSizeCapExceeded, RuntimeError)


def test_copy_happy_path_returns_bytes_written():
    """Small file under cap: copy_with_size_cap returns byte count and dest exists."""
    from app.core.upload import copy_with_size_cap  # noqa: PLC0415
    data = b"x" * 512
    src = io.BytesIO(data)
    with tempfile.NamedTemporaryFile(delete=False) as f:
        dest = Path(f.name)
    n = copy_with_size_cap(src, dest, max_bytes=1024)
    assert n == 512, f"Expected 512 bytes written, got {n}"
    assert dest.exists(), "Dest file should exist on success"
    assert dest.read_bytes() == data, "Dest content should match source"
    dest.unlink()


def test_copy_over_cap_raises_and_deletes_dest():
    """File over cap: raises UploadSizeCapExceeded and dest file is deleted."""
    from app.core.upload import UploadSizeCapExceeded, copy_with_size_cap  # noqa: PLC0415
    src = io.BytesIO(b"x" * 1024)
    with tempfile.NamedTemporaryFile(delete=False) as f:
        dest = Path(f.name)
    with pytest.raises(UploadSizeCapExceeded):
        copy_with_size_cap(src, dest, max_bytes=512, chunk_size=256)
    assert not dest.exists(), "Partial dest file must be deleted on cap exceeded"


def test_copy_over_cap_with_small_chunks():
    """Cap exceeded mid-stream with chunk_size < max_bytes also cleans up."""
    from app.core.upload import UploadSizeCapExceeded, copy_with_size_cap  # noqa: PLC0415
    src = io.BytesIO(b"y" * 1024)
    with tempfile.NamedTemporaryFile(delete=False) as f:
        dest = Path(f.name)
    with pytest.raises(UploadSizeCapExceeded):
        copy_with_size_cap(src, dest, max_bytes=512, chunk_size=256)
    assert not dest.exists(), "Partial dest file must not persist after abort"


def test_copy_unexpected_exception_deletes_dest():
    """Unexpected exception from src.read() deletes dest and re-raises."""
    from app.core.upload import copy_with_size_cap  # noqa: PLC0415

    class BoomIO:
        def read(self, n: int) -> bytes:
            raise OSError("disk read error")

    with tempfile.NamedTemporaryFile(delete=False) as f:
        dest = Path(f.name)
    with pytest.raises(OSError, match="disk read error"):
        copy_with_size_cap(BoomIO(), dest, max_bytes=1024)
    assert not dest.exists(), "Dest must be deleted on unexpected error"


def test_logger_present_in_upload_module():
    """upload.py declares a module-level logger per CLAUDE.md conventions."""
    import app.core.upload as m  # noqa: PLC0415
    import logging
    assert isinstance(m.logger, logging.Logger)
