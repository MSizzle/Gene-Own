---
phase: 3
slug: explanation-layer-hardening
status: verified
threats_open: 0
asvs_level: 1
created: 2026-04-24
---

# Phase 3 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| VCF upload → DuckDB ingest | Untrusted file bytes become structured rows; `INFO/GENE` is attacker-influenceable and flows into Phase 3 via the DAL row. Phase 1 transactional ingest bounds this. | Parsed VCF fields (incl. attacker-controlled INFO values) |
| DAL row → `explain_variant(row)` | `app/api/routes.py::explain` pre-fetches a `dict[str, Any]` and passes it into `ai.py`. `ai.py` treats input as untrusted and never re-queries the DB from inside the Explanation Layer (REQ AI-08 architectural invariant). | Pre-fetched variant row (dict) |
| `explain_variant` → local LLM (Ollama) | 9-field whitelisted payload crosses the process boundary to `localhost:11434`. The `<variant>…</variant>`-delimited JSON is the only content besides the system prompt. | Whitelisted 9-field JSON (≤ 4.5 KB) |
| Ollama response → API → React UI | LLM output is untrusted text. Post-hoc scans (`_scan_for_forbidden_verbs`, `_detect_refusal`) run before the boundary is crossed into the API response. FastAPI passes the dict through unchanged (REQ AI-06 honest disclosure); UI branches on `refusal` + `warnings.length`. | `{explanation, disclaimer, warnings, refusal, fallback}` |

---

## Threat Register

| Threat ID | Category | Component | Disposition | Mitigation | Status |
|-----------|----------|-----------|-------------|------------|--------|
| T-03-01 | T (Tampering — INFO/GENE prompt injection) | `ai.py::build_variant_payload` + `explain_variant` | mitigate | 9-field whitelist (`app/core/ai.py:105-127`); `_cap_string` 500-char cap (`:83-86`); `json.dumps(ensure_ascii=True, sort_keys=True)` + `<variant>…</variant>` wrap (`:138`); SYSTEM_PROMPT RULE 1 untrusted-data-boundary (`:21-27`) | closed |
| T-03-02 | T (Tampering — `</variant>` smuggling) | `ai.py` SYSTEM_PROMPT RULE 1 | mitigate (layered) | RULE 1 FIRST/LAST delimiter language (`:21-27`); residual covered by verb regex (`:53-59`) + refusal fallback (`:165-172`) | closed |
| T-03-03 | T (Tampering — non-ASCII bytes) | `json.dumps` call site | mitigate | `ensure_ascii=True` escapes all non-ASCII to `\uXXXX` incl. RTL overrides, zero-width joiners, control chars (`app/core/ai.py:138`) | closed |
| T-03-04 | I (Info Disclosure — echoed instructions) | `_scan_for_forbidden_verbs` + UI advisory | mitigate | `_FORBIDDEN_VERB_RE` compiled regex (`app/core/ai.py:53-59`); `_scan_for_forbidden_verbs` (`:89-97`); UI advisory banner rendered alongside explanation per REQ AI-06 (`app/web/src/main.tsx:431-439`) | closed |
| T-03-05 | I (Info Disclosure — semantic clinical framing w/o forbidden verbs) | regex exact-verb only | accept | Exact-verb regex only; semantic phrasing ("consult a specialist") not caught. Accepted per PROJECT.md v1 scope; rationale in `app/core/ai.py:49-52`. V2-AI-04 may add a semantic classifier. | closed |
| T-03-06 | D (DoS — hung LLM / refusal UX) | LiteLLM call + fallback panel | mitigate | `litellm.completion(..., timeout=60)` (`app/core/ai.py:149-158`); `_detect_refusal` (`:100-102`); fallback panel with whitelisted variant (`:166-172`); UI render (`app/web/src/main.tsx:412-430`) | closed |
| T-03-07 | D (DoS — payload inflation) | whitelist + per-field cap | mitigate | 9-field whitelist excludes raw INFO (`app/core/ai.py:105-127`); 500-char cap × 9 fields → payload ≤ 4.5 KB worst case (`:122-126`) | closed |
| T-03-08 | R (Repudiation — privacy tradeoff in logs) | module logger | accept | `logger = logging.getLogger(__name__)` at module scope (`app/core/ai.py:9`); payload NEVER logged; `variant_id` only. Privacy > traceability for re-identifying genomic data (Pitfall 10). | closed |
| T-03-09 | T (Tampering — future regression, ai → database import) | architectural invariant | mitigate | Grep-verifiable comment (`app/core/ai.py:12-15`); test asserts both import forms absent (`tests/test_architectural_invariants.py:13-34`, `2 passed`); runtime signature `explain_variant(variant: dict)` takes pre-fetched row (`app/api/routes.py:107-117`) | closed |
| T-03-10 | I (Info Disclosure — browser cache) | `/api/*` Cache-Control header | mitigate | **Reclassified from accept-deferred to CLOSED:** Phase 4 PLAT-09 shipped `NoStoreApiMiddleware` setting `Cache-Control: no-store` on all `/api/*` responses (`main.py:25-47`, registered at `:96`, commit `355663d`). | closed |
| T-03-11 | T (Tampering — case-variant verb bypass) | `_FORBIDDEN_VERB_RE` flags | mitigate | `re.IGNORECASE` flag (`app/core/ai.py:58`); `\b` word boundaries on all verb roots (`:54-57`) | closed |
| T-03-12 | T (Tampering — novel refusal phrases) | `_REFUSAL_PHRASES` tuple | accept | 14-phrase substring match covers observed llama3/mistral/gemma patterns (`app/core/ai.py:65-80`, cites RESEARCH.md §Refusal Phrase Survey). Residual LOW: explanation still rendered alongside refusal flag (`:174-180`) so UX never collapses. | closed |
| T-03-13 | I (Info Disclosure — fallback leaks) | `fallback["variant"]` | mitigate-by-design | `fallback["variant"] = payload` = the 9-field whitelist object only (`app/core/ai.py:171`); UI renders only whitelisted fields (`app/web/src/main.tsx:416-422`). No upload_id / record_id / raw INFO ever leaks via the fallback path. | closed |
| T-03-14 | R (Repudiation — untraceable output signals) | logger.info/warning in explain_variant | mitigate | `logger.warning("Forbidden-verb count=%d …")` (`app/core/ai.py:163`); `logger.info("LLM refusal detected …")` (`:168`); neither logs payload, explanation text, nor refusal phrase itself. | closed |
| T-03-15 | I (Info Disclosure — browser cache of adversarial output) | `/api/*` Cache-Control header | mitigate | **Reclassified from accept-deferred to CLOSED:** Same `NoStoreApiMiddleware` as T-03-10 (`main.py:25-47`, `:96`). `/api/variants/{id}/explain` responses now carry `Cache-Control: no-store`. | closed |

*Status: open · closed*
*Disposition: mitigate (implementation required) · accept (documented risk) · transfer (third-party)*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-03-01 | T-03-05 | Exact-verb regex is a structural control; semantic clinical framing without forbidden verbs is a residual MEDIUM risk accepted for v1. Layered defenses (SYSTEM_PROMPT RULE 2+3, `<variant>` delimiter, RESEARCH_DISCLAIMER footer, persistent safety copy) cover most steady-state cases. V2-AI-04 scoped to add a semantic classifier. | project owner | 2026-04-24 |
| AR-03-02 | T-03-08 | Module logger deliberately does NOT log variant payload, explanation text, or refusal phrase. Only counts/facts and `variant_id` are logged. Privacy-over-traceability is the correct default for a single-user tool handling re-identifying genomic data (Pitfall 10). Residual LOW. | project owner | 2026-04-24 |
| AR-03-03 | T-03-12 | 14-phrase `_REFUSAL_PHRASES` tuple validated against the 10-case probe in RESEARCH.md §Refusal Phrase Survey; covers observed llama3 / mistral / gemma patterns. A model refusing with a novel phrase is possible — but because the explanation is rendered alongside the refusal flag per REQ AI-06, worst-case failure is a missed fallback render, not an empty panel. Residual LOW. Phase 5 tests may expand the tuple as patterns emerge. | project owner | 2026-04-24 |

*Accepted risks do not resurface in future audit runs.*

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-04-24 | 15 | 15 | 0 | gsd-security-auditor |

### 2026-04-24 Audit Notes

- **Reclassifications:** T-03-10 and T-03-15 were originally `accept-deferred` pending Phase 4 PLAT-09. Phase 4 commit `355663d` landed `NoStoreApiMiddleware` in `main.py:25-47` (registered at `:96`). Both reclassified to CLOSED with evidence.
- **Verification gates:** all plan-specified greps returned expected counts (ollama_chat=1, timeout=60=1, ensure_ascii=True≥1, sort_keys=True≥1, `<variant>`/`</variant>`=3/3, re.IGNORECASE=2, `_FORBIDDEN_VERB_RE`=2, `_REFUSAL_PHRASES`=2, `_cap_string`=3, `_scan_for_forbidden_verbs`=2, `_detect_refusal`=2, `from app.core.database` in ai.py = 0, `import app.core.database` in ai.py = 0).
- **Architectural invariant test:** `tests/test_architectural_invariants.py` exists and the 2 assertions pass (per 03-01-SUMMARY git log gate).
- **Frontend contract:** `app/web/src/types/api.ts:76-99` declares `ExplainResponse {explanation, disclaimer, warnings, refusal, fallback}`; `app/web/src/main.tsx:404-444` implements three-way `FindingCards` render (loading / refusal-fallback / advisory / normal).
- **Scope:** read-only audit. No implementation files modified.
- **Non-goals:** new threats outside the PLAN.md register were not surfaced; this audit verifies coverage of the declared register only.

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-04-24
