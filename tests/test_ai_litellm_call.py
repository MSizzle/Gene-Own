"""Tests for LiteLLM call shape (REQ AI-05, Phase 3 plan 03-01).

Source-level assertions against app/core/ai.py — no live LLM invocation, no network.
REQ AI-05 mandates: ollama_chat/<model> prefix (hits /api/chat), explicit
api_base=DEFAULT_OLLAMA_BASE_URL, timeout=60.
"""
from pathlib import Path


_REPO_ROOT = Path(__file__).resolve().parents[1]
_AI_MODULE = _REPO_ROOT / "app" / "core" / "ai.py"


def test_litellm_call_uses_ollama_chat_prefix():
    """REQ AI-05: model arg must use the `ollama_chat/` prefix to route to Ollama's /api/chat."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert 'f"ollama_chat/{selected_model}"' in source, (
        "REQ AI-05 violation: litellm.completion must be called with "
        '`model=f"ollama_chat/{selected_model}"` to route to Ollama /api/chat endpoint.'
    )


def test_litellm_call_has_no_legacy_ollama_prefix():
    """REQ AI-05: the bare `ollama/<model>` legacy prefix must NOT remain in the call site."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    # The bare legacy prefix `"ollama/"` (with quotes and trailing slash) routes to Ollama's
    # /api/generate endpoint, which is the pre-03-01 state we're asserting is gone. The
    # `ollama_chat/` prefix contains no slash-after-ollama, so the substring `"ollama/"`
    # must be absent from the file.
    assert '"ollama/' not in source, (
        "REQ AI-05 violation: legacy `ollama/` prefix still present in ai.py. "
        "Must be `ollama_chat/` (routes to /api/chat, not /api/generate)."
    )


def test_litellm_call_passes_explicit_api_base():
    """REQ AI-05: api_base must be passed explicitly — not fall back to a LiteLLM default."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "api_base=DEFAULT_OLLAMA_BASE_URL" in source, (
        "REQ AI-05 violation: litellm.completion must be called with "
        "`api_base=DEFAULT_OLLAMA_BASE_URL` as a keyword argument."
    )


def test_litellm_call_has_sixty_second_timeout():
    """REQ AI-05: explicit `timeout=60` bounds LiteLLM's default 600s wait on Ollama hangs."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "timeout=60" in source, (
        "REQ AI-05 violation: litellm.completion must be called with `timeout=60` "
        "to bound wait from LiteLLM default 600s to 60s."
    )


def test_litellm_call_uses_completion_method():
    """REQ AI-05: invocation uses `litellm.completion(...)` (NOT `litellm.acompletion`)."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "litellm.completion(" in source, (
        "REQ AI-05 violation: must call `litellm.completion` (synchronous) — "
        "CONVENTIONS.md forbids async in app/core/*."
    )
