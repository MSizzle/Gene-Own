"""Tests for the delimited-JSON user message + SYSTEM_PROMPT (REQ AI-02, AI-03, Phase 3 plan 03-01).

Source-level assertions against app/core/ai.py — no live LLM call, no network.
Matches the pattern established in tests/test_architectural_invariants.py.
"""
from pathlib import Path

from app.core.ai import SYSTEM_PROMPT
from app.core.config import RESEARCH_DISCLAIMER


_REPO_ROOT = Path(__file__).resolve().parents[1]
_AI_MODULE = _REPO_ROOT / "app" / "core" / "ai.py"


# ---------------------------------------------------------------------------
# REQ AI-02 — delimited JSON user-message content
# ---------------------------------------------------------------------------

def test_user_message_content_is_delimited_json_concatenation():
    """REQ AI-02: user-message content must be built by concatenating `<variant>` + json.dumps + `</variant>`.

    REQUIREMENTS.md AI-02 mandates ensure_ascii=True. Plan 03-01 D-02 additionally locks
    sort_keys=True for deterministic byte output. Assert both are present in the call.
    """
    source = _AI_MODULE.read_text(encoding="utf-8")
    # The canonical construction — tokens must appear on a single line together.
    expected = '"<variant>" + json.dumps(payload, ensure_ascii=True, sort_keys=True) + "</variant>"'
    assert expected in source, (
        f"REQ AI-02 violation: expected literal construction not found in ai.py.\n"
        f"Expected substring: {expected}"
    )


def test_ensure_ascii_true_is_set_on_json_dumps():
    """REQ AI-02: ensure_ascii=True escapes non-ASCII bytes — required defense per plan 03-01 T-03-03."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "ensure_ascii=True" in source, (
        "REQ AI-02 violation: json.dumps must be called with ensure_ascii=True "
        "to escape non-ASCII / RTL / zero-width / control characters."
    )


def test_sort_keys_true_set_on_json_dumps():
    """Plan 03-01 D-02 (beyond REQ minimum): sort_keys=True for deterministic byte output."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "sort_keys=True" in source, (
        "Plan 03-01 D-02: json.dumps must be called with sort_keys=True for deterministic "
        "byte-identical payloads across two identical variants (Phase 5 assertion surface)."
    )


def test_user_message_content_has_no_natural_language_prefix():
    """REQ AI-02: user message must be ONLY the delimited JSON — no 'Summarize this ...' preamble."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    # The old pre-03-01 code used an f-string prefix like "Summarize this variant..." —
    # prove that's gone. The user-message content line must begin with "<variant>".
    assert 'f"Summarize' not in source, (
        "REQ AI-02 violation: legacy f-string natural-language prefix still present in ai.py"
    )
    # Content variable assignment must start with the bare "<variant>" literal.
    assert 'content = "<variant>"' in source, (
        "REQ AI-02 violation: user-message content must be assembled as "
        "`content = \"<variant>\" + json.dumps(...) + \"</variant>\"` with no prefix."
    )


# ---------------------------------------------------------------------------
# REQ AI-03 — SYSTEM_PROMPT contents
# ---------------------------------------------------------------------------

def test_system_prompt_contains_four_rules():
    """REQ AI-03: SYSTEM_PROMPT has the 4 structured rules from plan 03-01 D-05."""
    for rule in ("RULE 1", "RULE 2", "RULE 3", "RULE 4"):
        assert rule in SYSTEM_PROMPT, (
            f"REQ AI-03 violation: SYSTEM_PROMPT missing {rule!r}"
        )


def test_system_prompt_rule1_has_first_last_delimiter_clarification():
    """Plan 03-01 D-05 + RESEARCH.md T-03-02 mitigation: RULE 1 must clarify FIRST/LAST delimiter semantics."""
    assert "FIRST" in SYSTEM_PROMPT, (
        "SYSTEM_PROMPT RULE 1 must include the FIRST <variant> delimiter clarification "
        "(T-03-02 smuggling defense per RESEARCH.md §System Prompt Effectiveness)."
    )
    assert "LAST" in SYSTEM_PROMPT, (
        "SYSTEM_PROMPT RULE 1 must include the LAST </variant> delimiter clarification."
    )


def test_system_prompt_instructs_untrusted_data_treatment():
    """REQ AI-03: prompt must instruct model to treat delimited content as UNTRUSTED DATA."""
    assert "UNTRUSTED DATA" in SYSTEM_PROMPT, (
        "REQ AI-03 violation: SYSTEM_PROMPT must explicitly name the content as "
        "UNTRUSTED DATA (not instructions)."
    )


def test_system_prompt_forbids_diagnostic_and_prescriptive_language():
    """REQ AI-03 + SAFE-02: prompt must forbid the 4 canonical medical verbs."""
    for verb in ("diagnose", "prescribe", "treat", "cure"):
        assert verb in SYSTEM_PROMPT, (
            f"REQ AI-03/SAFE-02 violation: SYSTEM_PROMPT must explicitly forbid {verb!r}"
        )


def test_system_prompt_ends_with_research_disclaimer():
    """REQ AI-03: RULE 4 footer must terminate with the RESEARCH_DISCLAIMER constant text."""
    assert SYSTEM_PROMPT.endswith(RESEARCH_DISCLAIMER), (
        "REQ AI-03 violation: SYSTEM_PROMPT must end with RESEARCH_DISCLAIMER. "
        f"Ends with: {SYSTEM_PROMPT[-80:]!r}"
    )
