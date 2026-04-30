"""Tests for main.py startup behavior — REQ PLAT-07 port-collision catch."""
import errno
from unittest.mock import patch

import pytest


def test_port_collision_message(capsys):
    """OSError(errno=EADDRINUSE) from uvicorn.run must produce stderr message + exit 1."""
    import main as main_module  # noqa: PLC0415

    fake_oserror = OSError(errno.EADDRINUSE, "Address already in use")
    with patch("main.uvicorn.run", side_effect=fake_oserror):
        with pytest.raises(SystemExit) as exc_info:
            main_module._serve()
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "Port" in captured.err
    assert "already in use" in captured.err


def test_port_collision_macos_errno_48(capsys):
    """Belt-and-suspenders: errno=48 (macOS literal) also triggers the catch path."""
    import main as main_module  # noqa: PLC0415

    fake_oserror = OSError(48, "Address already in use")
    with patch("main.uvicorn.run", side_effect=fake_oserror):
        with pytest.raises(SystemExit) as exc_info:
            main_module._serve()
    assert exc_info.value.code == 1


def test_other_oserror_reraises():
    """Non-EADDRINUSE OSError must re-raise (no swallow, no exit)."""
    import main as main_module  # noqa: PLC0415

    fake_oserror = OSError(13, "Permission denied")  # EACCES
    with patch("main.uvicorn.run", side_effect=fake_oserror):
        with pytest.raises(OSError) as exc_info:
            main_module._serve()
    assert exc_info.value.errno == 13
