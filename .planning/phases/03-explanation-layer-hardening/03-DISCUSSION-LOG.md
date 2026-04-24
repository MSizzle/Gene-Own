# Phase 3: Explanation-Layer Hardening - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-04-24
**Phase:** 03-explanation-layer-hardening
**Mode:** `--auto` (all gray areas auto-selected to recommended defaults)
**Areas discussed:** Payload whitelist; Delimiter format; INFO length cap; LiteLLM invocation; System prompt; Output verb filter; Refusal detection; API response shape; UI hookup; Architectural invariant; Temperature documentation.

---

## Payload Whitelist (AI-01)

| Option | Description | Selected |
|--------|-------------|----------|
| Full rebuild with REQ AI-01's 9 fields: chrom, pos, ref, alt, gene, consequence, qual, filter, impact_flags | Matches REQ verbatim; current `ai.py:15-24` uses wrong field names (gene/chromosome/position vs chrom/pos/ref) | ✓ (recommended) |
| Keep existing keys, rename minimally | Minimizes diff but violates REQ AI-01 vocabulary | |
| Add optional `info_json` passthrough (capped) | Scope creep; REQ AI-01 explicitly lists the 9 fields as a closed set | |

**User's choice:** Full rebuild to REQ AI-01's 9 fields (auto-selected recommended). See D-01.

---

## Delimiter Format (AI-02)

| Option | Description | Selected |
|--------|-------------|----------|
| `<variant>…</variant>` XML-like tags | REQ AI-02 specifies verbatim; ARCHITECTURE.md §Anti-Pattern 3 prescribes this shape | ✓ (recommended) |
| OWASP 2025 Random Sequence Enclosure (RSE) | Stronger theoretical guarantee but adds per-call salt + implementation complexity | |
| Custom delimiter (e.g., `===VARIANT===`) | No ecosystem precedent; harder for the model to recognize | |

**User's choice:** `<variant>…</variant>` (auto-selected recommended). See D-02.

---

## INFO Length Cap Strategy (AI-04)

| Option | Description | Selected |
|--------|-------------|----------|
| 500 chars per string field + U+2026 (`…`) suffix on truncation | REQ AI-04 verbatim; per-field not per-payload | ✓ (recommended) |
| Truncate full JSON at N bytes | Loses field-level granularity; model sees a truncated mid-string | |
| No cap | Contradicts REQ AI-04 | |

**User's choice:** Per-field 500-char cap with U+2026 ellipsis (auto-selected recommended). See D-03.

---

## LiteLLM Invocation Parameters (AI-05)

| Option | Description | Selected |
|--------|-------------|----------|
| `model="ollama_chat/<m>"` + `api_base="http://localhost:11434"` + `timeout=60` | REQ AI-05 verbatim; hits correct `/api/chat` endpoint | ✓ (recommended) |
| Keep legacy `model="ollama/<m>"` (hits `/api/generate`) | Contradicts REQ AI-05; deprecated in LiteLLM; response shape differs | |
| No explicit timeout | LiteLLM default is 600s — 10-minute UI spinner on Ollama hang | |

**User's choice:** `ollama_chat/` prefix + explicit api_base + 60s timeout (auto-selected recommended). See D-04.

---

## System Prompt Rewrite (AI-03 + SAFE-02)

| Option | Description | Selected |
|--------|-------------|----------|
| 4-rule structured prompt: untrusted-data boundary, research-only framing, forbidden-verb list, required footer | Maximizes safety lift per Pitfall 12 (prompt engineering is the biggest safety lever) | ✓ (recommended) |
| Keep existing 5-line free-form framing + rely on output verb filter | Filter alone misses injection — prompt boundary is the primary defense | |
| Minimal single-line prompt | Too loose; REQ AI-03 + SAFE-02 require explicit untrusted-data framing | |

**User's choice:** 4-rule structured prompt (auto-selected recommended). See D-05.

---

## Output Verb Filter (AI-06)

| Option | Description | Selected |
|--------|-------------|----------|
| Regex scan returns `warnings: list[{verb, offset, context}]`; explanation text UNMODIFIED | REQ AI-06: "the explanation is **not** silently hidden or rewritten" — only non-destructive scan is legal | ✓ (recommended) |
| Silent rewrite or redaction of forbidden verbs | Explicitly forbidden by REQ AI-06 | |
| Hard block (return 503 on forbidden verb) | Would hide the model's genuine output; REQ AI-06 wants transparency, not gate-keeping | |

**User's choice:** Regex scan + non-destructive `warnings` field (auto-selected recommended). See D-06.

---

## Refusal Detection (AI-07)

| Option | Description | Selected |
|--------|-------------|----------|
| Heuristic phrase match (14 phrases) → `refusal: bool` + `fallback: {message, variant}` | Matches Pitfall 11 recommendation; graceful UX without re-prompting | ✓ (recommended) |
| Secondary LLM classifier call | Doubles LiteLLM latency + cost (of CPU, since local); overkill for v1 | |
| No refusal handling; show empty panel | Violates REQ AI-07 success criterion #3 | |

**User's choice:** Heuristic substring match + Truth-Layer fallback (auto-selected recommended). See D-07.

---

## API Response Shape (D-08)

| Option | Description | Selected |
|--------|-------------|----------|
| Backward-compatible extension: add `warnings` (list), `refusal` (bool), `fallback` (dict or null) alongside existing `explanation`/`disclaimer` | TS types grow additively; handler is a pass-through | ✓ (recommended) |
| Discriminated union: `{outcome: "explained" \| "flagged" \| "refusal", data: ...}` | Larger refactor; mismatches the existing `ExplainResponse` expectations in the UI | |
| Separate endpoint per outcome | Violates REST one-resource-one-shape convention; 2x UI code | |

**User's choice:** Backward-compatible extension (auto-selected recommended). See D-08.

---

## UI Hookup for Banner + Fallback (D-09)

| Option | Description | Selected |
|--------|-------------|----------|
| Minimal FindingCards render: three outcome states (normal / flagged / refusal); Tailwind utilities only | Needed for SC2 + SC3; scope-bounded to ~50 LoC in main.tsx | ✓ (recommended) |
| Defer all UI to Phase 4 / Phase 6 | Leaves SC2 and SC3 unverifiable end-to-end; REQ AI-06/AI-07 explicitly mention "the UI" | |
| Full polish with new shadcn components + icons | Scope creep; Phase 6 polishes the visual layer | |

**User's choice:** Minimal inline banner + fallback render (auto-selected recommended). See D-09.

---

## Architectural Invariant Enforcement (AI-08)

| Option | Description | Selected |
|--------|-------------|----------|
| Grep-verifiable comment in ai.py + `tests/test_architectural_invariants.py` skeleton for Phase 5 to wire into pytest | REQ AI-08 specifies "architectural invariant verifiable by grep"; lightweight; no new deps | ✓ (recommended) |
| Ruff plugin + CI workflow | Heavier tooling; violates DELV-01 (no compiler toolchain); unnecessary for a 1-line invariant | |
| Import-time assertion inside ai.py (`assert "database" not in sys.modules["app.core.ai"].__dict__`) | Fragile; would fire at import-time in any situation where the test happens to have loaded database first | |

**User's choice:** Grep + skeleton test (auto-selected recommended). See D-10.

---

## Temperature Documentation (AI-09)

| Option | Description | Selected |
|--------|-------------|----------|
| Inline `ai.py` comment + CONVENTIONS.md section, both quoting PMC 2025 research | REQ AI-09 specifies BOTH locations; Pitfall 12 mandates the "reproducibility knob, NOT safety knob" framing | ✓ (recommended) |
| Docstring-only in `explain_variant` | Misses the CONVENTIONS.md project-wide documentation requirement | |
| CONVENTIONS.md only, no inline comment | Misses in-file discoverability during code review | |

**User's choice:** Both locations with PMC citation (auto-selected recommended). See D-11.

---

## Claude's Discretion (deferred to planner)

- `impact_flags` curated allow-list content (HIGH/MODERATE/LOW/MODIFIER vs DefaultAnnotator cue set)
- Exact forbidden-verb regex inflection list length
- Exact refusal-phrase tuple content
- Placement of safety helpers (private in ai.py vs new _safety.py module)
- Exact Tailwind classes for banner/fallback
- Whether AI-08 test uses subprocess vs importlib — subprocess recommended
- Whether PMC URL appears in D-11 inline comment — recommended yes

---

## Deferred Ideas (noted for future phases)

- Persisted explanations per variant_id → V2-AI-01
- Streamed LLM tokens via SSE → V2-AI-02
- In-UI Ollama model picker → V2-AI-03
- OWASP Random Sequence Enclosure delimiters → revisit if threat model upgrades
- Secondary LLM classifier for refusal → overkill for local tool
- "Show INFO fields only" button bypassing LLM → covered by refusal fallback
- Ruff plugin for Truth↔Explanation boundary → grep is sufficient
- nltk/WordNet lemmatization for verb filter → explicit regex covers common inflections
- Multi-turn LLM chat → explicit scope-out (increases injection surface)
- Session-scoped disclaimer acknowledgment modal → Phase 6 polish
- Output auto-rewriting of flagged sentences → explicitly forbidden by REQ AI-06
- Temperature tuning beyond 0.2 → out of scope; treated as reproducibility constant
