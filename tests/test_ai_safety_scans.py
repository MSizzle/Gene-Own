"""Tests for _scan_for_forbidden_verbs + _detect_refusal (REQ AI-06, AI-07, Phase 3 plan 03-02).

Backend-only coverage. UI render portions of AI-06 (advisory banner) and AI-07 (refusal
fallback panel) are deferred to Phase 5 TEST-05 because vitest is not yet configured.
"""
from pathlib import Path

from app.core.ai import (
    _REFUSAL_PHRASES,
    _detect_refusal,
    _scan_for_forbidden_verbs,
)


_REPO_ROOT = Path(__file__).resolve().parents[1]
_AI_MODULE = _REPO_ROOT / "app" / "core" / "ai.py"


# ---------------------------------------------------------------------------
# REQ AI-06 — forbidden-verb scanner
# ---------------------------------------------------------------------------

def test_scan_detects_base_verb_diagnose():
    """REQ AI-06: base verb 'diagnose' must be matched."""
    result = _scan_for_forbidden_verbs("The model will diagnose this.")
    assert len(result) == 1, f"Expected 1 match, got {len(result)}: {result!r}"
    assert result[0]["verb"] == "diagnose", f"Expected verb='diagnose', got {result[0]['verb']!r}"


def test_scan_is_case_insensitive():
    """REQ AI-06: uppercase verbs must still match (re.IGNORECASE)."""
    result = _scan_for_forbidden_verbs("DIAGNOSE this pathology.")
    assert len(result) == 1, f"Expected 1 match, got {len(result)}"
    # Verb in output dict is lowercased regardless of source casing.
    assert result[0]["verb"] == "diagnose", (
        f"REQ AI-06: verb field must be lowercased, got {result[0]['verb']!r}"
    )


def test_scan_detects_inflections():
    """REQ AI-06: verb inflections must each match."""
    cases = [
        ("She diagnosed the condition.", "diagnosed"),
        ("Currently diagnosing patients.", "diagnosing"),
        ("The doctor prescribes a regimen.", "prescribes"),
        ("We are treating the issue.", "treating"),
        ("He was cured by the therapy.", "cured"),
        ("Standard treatment protocol.", "treatment"),
    ]
    for text, expected_verb in cases:
        result = _scan_for_forbidden_verbs(text)
        assert len(result) == 1, f"{text!r}: expected 1 match, got {len(result)}"
        assert result[0]["verb"] == expected_verb, (
            f"{text!r}: expected verb={expected_verb!r}, got {result[0]['verb']!r}"
        )


def test_scan_word_boundary_rejects_fragment_matches():
    """REQ AI-06: word-boundary \\b must reject embedded fragments like 'pretreat' and 'discures'."""
    # "pretreat" contains "treat" but is not the verb; word-boundary protects it.
    result = _scan_for_forbidden_verbs("We pretreat the sample before assay.")
    assert result == [], (
        f"REQ AI-06: word-boundary must reject 'pretreat' (contains 'treat' as a fragment), "
        f"got matches: {result!r}"
    )
    # Likewise for a made-up 'discures' — contains 'cures' but with leading prefix.
    result = _scan_for_forbidden_verbs("The word discures is not a cure reference.")
    # Expected: only 'cure' inside the word 'cures'... wait — 'cure' is not a separate
    # word here either. Let's construct one that ISOLATES the word-boundary check.
    result = _scan_for_forbidden_verbs("discures")
    assert result == [], (
        f"REQ AI-06: 'discures' alone must not match (fragment-only), got {result!r}"
    )


def test_scan_returns_empty_list_when_no_match():
    """REQ AI-06: clean text returns empty list (never None)."""
    result = _scan_for_forbidden_verbs("This variant is associated with lung function.")
    assert result == [], f"Expected [], got {result!r}"


def test_scan_returns_empty_list_for_empty_input():
    """REQ AI-06: empty input returns [] without raising."""
    assert _scan_for_forbidden_verbs("") == []


def test_scan_match_dict_has_verb_offset_context_keys():
    """REQ AI-06: each match dict has exactly the keys verb, offset, context."""
    result = _scan_for_forbidden_verbs("The doctor will diagnose today.")
    assert len(result) == 1
    match = result[0]
    expected_keys = {"verb", "offset", "context"}
    assert set(match.keys()) == expected_keys, (
        f"REQ AI-06: match dict must have keys {expected_keys}, got {set(match.keys())}"
    )
    assert isinstance(match["offset"], int), (
        f"offset must be int, got {type(match['offset'])}"
    )
    assert isinstance(match["context"], str), (
        f"context must be str, got {type(match['context'])}"
    )
    # context is an ~80-char window (40 before + match + 40 after, bounded by text length).
    assert len(match["context"]) <= 80 + len("diagnose"), (
        f"context window too large: {len(match['context'])} chars"
    )
    assert "diagnose" in match["context"].lower(), (
        f"context must contain the matched verb region, got {match['context']!r}"
    )


def test_scan_offset_points_at_match_start():
    """REQ AI-06: the offset field is the match start position in the source text."""
    text = "The doctor will diagnose today."
    result = _scan_for_forbidden_verbs(text)
    assert len(result) == 1
    assert text[result[0]["offset"]:].lower().startswith("diagnose"), (
        f"offset {result[0]['offset']} must point at start of 'diagnose' in text"
    )


def test_scan_multiple_matches_returns_all():
    """REQ AI-06: scanner returns ALL matches, not just the first."""
    result = _scan_for_forbidden_verbs("The doctor will diagnose and treat the patient.")
    verbs = [m["verb"] for m in result]
    assert verbs == ["diagnose", "treat"], f"Expected [diagnose, treat], got {verbs}"


# ---------------------------------------------------------------------------
# REQ AI-07 — refusal heuristic
# ---------------------------------------------------------------------------

def test_refusal_phrase_tuple_has_exactly_fourteen_entries():
    """REQ AI-07 (plan 03-02 D-07): _REFUSAL_PHRASES must have exactly 14 entries."""
    assert len(_REFUSAL_PHRASES) == 14, (
        f"REQ AI-07 violation: _REFUSAL_PHRASES must have 14 entries, got {len(_REFUSAL_PHRASES)}"
    )


def test_refusal_phrases_are_all_lowercase():
    """REQ AI-07: phrases must be lowercase (input is .lower()'d once before any/in check)."""
    for phrase in _REFUSAL_PHRASES:
        assert phrase == phrase.lower(), (
            f"REQ AI-07 violation: _REFUSAL_PHRASES entry {phrase!r} is not lowercase"
        )


def test_detect_refusal_matches_i_cannot():
    """REQ AI-07: 'I cannot' triggers refusal."""
    assert _detect_refusal("I cannot help with this.") is True


def test_detect_refusal_matches_contracted_cant():
    """REQ AI-07: 'I can't' (contraction) triggers refusal."""
    assert _detect_refusal("I can't answer that question.") is True


def test_detect_refusal_matches_medical_professional_phrase():
    """REQ AI-07: 'medical professional' consult phrasing triggers refusal."""
    assert _detect_refusal("Please consult a medical professional.") is True


def test_detect_refusal_case_insensitive():
    """REQ AI-07: detection is case-insensitive (via .lower() on input)."""
    assert _detect_refusal("I CANNOT HELP WITH MEDICAL QUESTIONS.") is True


def test_detect_refusal_no_match_on_benign_explanation():
    """REQ AI-07: normal research-only explanation must NOT trigger refusal."""
    text = "This variant is associated with lung function regulation."
    assert _detect_refusal(text) is False, (
        f"False positive on benign text: {text!r}"
    )


def test_detect_refusal_empty_string_is_false():
    """REQ AI-07: empty string returns False (not an error)."""
    assert _detect_refusal("") is False


# ---------------------------------------------------------------------------
# ROADMAP SC #3 — literal fallback string in ai.py source
# ---------------------------------------------------------------------------

def test_fallback_literal_string_present_with_em_dash():
    """ROADMAP Phase 3 SC #3: the exact fallback message (U+2014 em-dash) must appear in ai.py source."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    expected = "Model declined — here's the raw variant record"
    assert expected in source, (
        "ROADMAP SC #3 violation: ai.py source must contain the exact fallback string "
        f"{expected!r} (with U+2014 em-dash, NOT hyphen-minus U+002D or en-dash U+2013)."
    )


def test_fallback_literal_string_does_not_use_hyphen_minus():
    """ROADMAP SC #3: the fallback must NOT use ASCII hyphen-minus in place of the em-dash."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "Model declined - here's the raw variant record" not in source, (
        "ROADMAP SC #3 violation: fallback string uses ASCII '-' (U+002D). "
        "Must be U+2014 em-dash '—'."
    )
