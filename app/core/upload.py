import logging
from pathlib import Path
from typing import BinaryIO

logger = logging.getLogger(__name__)


class UploadSizeCapExceeded(Exception):
    pass


def copy_with_size_cap(
    src: BinaryIO,
    dest: Path,
    max_bytes: int,
    chunk_size: int = 1024 * 1024,
) -> int:
    """Stream src to dest, raising UploadSizeCapExceeded if byte count exceeds max_bytes.

    On abort or unexpected error the partial dest file is deleted.
    Returns total bytes written on success.
    """
    written = 0
    try:
        with dest.open("wb") as handle:
            while True:
                chunk = src.read(chunk_size)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    handle.close()
                    dest.unlink(missing_ok=True)
                    raise UploadSizeCapExceeded(written)
                handle.write(chunk)
        return written
    except UploadSizeCapExceeded:
        raise
    except Exception:
        dest.unlink(missing_ok=True)
        raise
