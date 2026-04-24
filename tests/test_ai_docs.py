"""Tests for temperature-as-reproducibility documentation (REQ AI-09, Phase 3 plan 03-01).

Source-level substring assertions against BOTH app/core/ai.py and
.planning/codebase/CONVENTIONS.md — matches the pattern established by
tests/test_architectural_invariants.py. No network, no execution of ai.py.

Note: the planning-file CONVENTIONS.md ships inside the repo and is a first-class
source-of-truth artifact, not an out-of-band doc. Treating it as a test fixture
is consistent with plan 03-01 D-11 (the documentation IS the requirement).
"""
from pathlib import Path


_REPO_ROOT = Path(__file__).resolve().parents[1]
_AI_MODULE = _REPO_ROOT / "app" / "core" / "ai.py"
_CONVENTIONS = _REPO_ROOT / ".planning" / "codebase" / "CONVENTIONS.md"


def test_ai_module_documents_temperature_as_reproducibility_knob():
    """REQ AI-09: app/core/ai.py must carry an inline comment naming temperature a reproducibility knob."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    # Case-insensitive match — plan 03-01 deliberately uses the uppercase form
    # "REPRODUCIBILITY knob" inline but the intent-level phrase matches lowercase.
    assert "reproducibility knob" in source.lower(), (
        "REQ AI-09 violation: app/core/ai.py must contain 'reproducibility knob' "
        "(case-insensitive) in the temperature comment block."
    )


def test_conventions_documents_temperature_as_reproducibility_knob():
    """REQ AI-09: .planning/codebase/CONVENTIONS.md must include the same reproducibility-knob framing."""
    source = _CONVENTIONS.read_text(encoding="utf-8")
    assert "reproducibility knob" in source.lower(), (
        "REQ AI-09 violation: CONVENTIONS.md must document temperature as a "
        "'reproducibility knob' (case-insensitive) in the Safety documentation section."
    )


def test_ai_module_cites_pmc_research():
    """REQ AI-09: app/core/ai.py inline comment must cite PMC (peer-reviewed evidence)."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "PMC" in source, (
        "REQ AI-09 violation: app/core/ai.py must cite 'PMC' in the temperature comment "
        "block (peer-reviewed evidence for the reproducibility-not-safety claim)."
    )


def test_conventions_cites_pmc_research():
    """REQ AI-09: CONVENTIONS.md must carry the same PMC citation."""
    source = _CONVENTIONS.read_text(encoding="utf-8")
    assert "PMC" in source, (
        "REQ AI-09 violation: CONVENTIONS.md must cite 'PMC' in the Safety documentation "
        "section (cross-reference to the in-code citation)."
    )


def test_conventions_has_safety_documentation_section():
    """REQ AI-09 scaffold: CONVENTIONS.md must have the `## Safety documentation` H2 section."""
    source = _CONVENTIONS.read_text(encoding="utf-8")
    assert "## Safety documentation" in source, (
        "REQ AI-09 violation: CONVENTIONS.md must have an H2 section titled "
        "'## Safety documentation' (plan 03-01 Task 3 deliverable)."
    )
