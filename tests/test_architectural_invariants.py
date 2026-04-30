"""Architectural invariant tests — enforce Truth-Explanation layer boundary (REQ AI-08, Phase 3).

Phase 5 (TEST-04) wires this into the test suite; Phase 3 ships it so the invariant is locked.
Phase 6 extends with PLAT-06 zero-print lint over app/core + app/api.
"""
import re
from pathlib import Path


# Resolve repo root regardless of test-runner invocation CWD (matches app/core/config.py:5 pattern).
_REPO_ROOT = Path(__file__).resolve().parents[1]
_AI_MODULE = _REPO_ROOT / "app" / "core" / "ai.py"


def test_ai_does_not_import_database():
    """REQ AI-08: app/core/ai.py MUST NOT import the database module.

    Explanation inputs arrive through the API handler only. This is the
    Python literal of the grep incantation in ai.py's architectural-invariant
    comment: matches against the canonical `from app.<dotted>` import form.
    """
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "from app.core.database" not in source, (
        "REQ AI-08 violation: app/core/ai.py imports the database module. "
        "Truth Layer (database.py) and Explanation Layer (ai.py) must stay separate. "
        "Explanation inputs arrive through the API handler (app/api/routes.py::explain) only."
    )


def test_ai_does_not_import_database_bare_module():
    """REQ AI-08 (defense-in-depth): block the bare `import app.core.database` form too."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "import app.core.database" not in source, (
        "REQ AI-08 violation: app/core/ai.py uses bare `import app.core.database`. "
        "No database import form is permitted in the Explanation Layer."
    )


_BACKEND_SOURCES = [
    p for p in (_REPO_ROOT / "app").rglob("*.py")
    if "__pycache__" not in p.parts and p.name != "__init__.py"
]


def test_no_print_in_backend_sources():
    """REQ PLAT-06: no print() calls in app/core or app/api source.

    main.py is the documented exception (refuse-to-start stderr-print +
    PLAT-07 EADDRINUSE stderr-print). It lives at repo root and is not under app/,
    so the walk excludes it.
    """
    pattern = re.compile(r"^\s*print\(", re.MULTILINE)
    offenders = []
    for path in _BACKEND_SOURCES:
        text = path.read_text(encoding="utf-8")
        matches = pattern.findall(text)
        if matches:
            offenders.append((str(path.relative_to(_REPO_ROOT)), len(matches)))
    assert not offenders, (
        f"PLAT-06 violation: print() calls found in backend sources: {offenders!r}. "
        f"Use logger.* instead. Documented exception is main.py (not in walk)."
    )
