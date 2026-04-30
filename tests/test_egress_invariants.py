"""Egress + telemetry invariant tests — REQ SAFE-01 + SAFE-03 (Phase 6).

SAFE-01: only app/core/ai.py may import httpx / requests / urllib.request.
SAFE-03: no telemetry / Sentry / analytics SDKs in dep manifests.
"""
import re
from pathlib import Path


_REPO_ROOT = Path(__file__).resolve().parents[1]
_AI_MODULE = _REPO_ROOT / "app" / "core" / "ai.py"

# Walk targets: every .py under app/core + app/api EXCEPT ai.py.
_NON_AI_BACKEND_SOURCES = [
    p for p in (_REPO_ROOT / "app").rglob("*.py")
    if "__pycache__" not in p.parts
    and p.name != "__init__.py"
    and p != _AI_MODULE
]

# Anchored regex per RESEARCH §3 — catches top-level + lazy-inside-function imports.
# Permits: comments, docstrings, string literals (intentional misses for V1).
_EGRESS_PATTERNS = [
    re.compile(r"^[ \t]*(?:import\s+httpx|from\s+httpx)\b", re.MULTILINE),
    re.compile(r"^[ \t]*(?:import\s+requests|from\s+requests)\b", re.MULTILINE),
    re.compile(r"^[ \t]*(?:import\s+urllib\.request|from\s+urllib\.request)\b", re.MULTILINE),
]

# SAFE-03 banlist — hardcoded substring scan (rationale per CONTEXT D-16).
_BANNED_TELEMETRY = (
    "sentry-sdk", "opentelemetry", "posthog", "mixpanel", "analytics-python",
    "segment-analytics", "amplitude", "google-analytics", "gtag",
    "@sentry/", "@datadog/", "@vercel/analytics",
)


def test_no_egress_outside_ai():
    """REQ SAFE-01: only app/core/ai.py may import httpx / requests / urllib.request."""
    offenders = []
    for path in _NON_AI_BACKEND_SOURCES:
        text = path.read_text(encoding="utf-8")
        for pat in _EGRESS_PATTERNS:
            matches = pat.findall(text)
            if matches:
                offenders.append((str(path.relative_to(_REPO_ROOT)), pat.pattern, len(matches)))
    assert not offenders, (
        f"SAFE-01 violation: egress imports found outside app/core/ai.py: {offenders!r}. "
        f"Only ai.py may reach localhost:11434 — no other module may import httpx / requests / urllib.request."
    )


def test_ai_module_has_legitimate_httpx_import():
    """Sanity check: ai.py:204 lazy `import httpx` is the ONE permitted match."""
    text = _AI_MODULE.read_text(encoding="utf-8")
    matches = _EGRESS_PATTERNS[0].findall(text)
    assert len(matches) >= 1, (
        "Expected at least one `import httpx` in ai.py (lazy import inside ollama_status). "
        "If this assertion fails, the SAFE-01 lint above is too strict — verify the regex."
    )


def test_no_telemetry_packages():
    """REQ SAFE-03: no telemetry / Sentry / analytics SDKs in requirements.txt or app/web/package.json."""
    requirements = (_REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")
    package_json = (_REPO_ROOT / "app" / "web" / "package.json").read_text(encoding="utf-8")
    found = [pkg for pkg in _BANNED_TELEMETRY if pkg in requirements or pkg in package_json]
    assert not found, (
        f"SAFE-03 violation: banned telemetry packages present: {found!r}. "
        f"Genomic data is re-identifying — no analytics, Sentry, or remote error reporting allowed."
    )
