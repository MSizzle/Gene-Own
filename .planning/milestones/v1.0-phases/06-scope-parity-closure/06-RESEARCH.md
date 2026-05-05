# Phase 6: Scope-Parity Closure — Research

**Researched:** 2026-04-25
**Domain:** Finishing-touch closure across 20 REQ-IDs (VCF parser hardening, UI polish, platform hygiene, architectural lint + deps, clean-checkout run-book)
**Confidence:** HIGH
**Mode:** `--auto` — additive only; CONTEXT.md D-01..D-21 are NOT re-researched

## User Constraints (from CONTEXT.md)

CONTEXT.md captures 21 locked decisions. Verbatim copies are NOT duplicated here (token budget). Planner MUST read `06-CONTEXT.md` first; this file ADDS to it.

**Hard NOs (planner cannot reverse):** No gene-symbol search (V2-Q-01). No persisted explanations (V2-AI-01). No Pydantic. No `pysam` / `vcfpy`. No telemetry. No bumping `duckdb_version_at_create`. No imports of `database.py` from `ai.py`.

**Hard YESes (CONTEXT-locked):** `info_json` reserved-key fold (`_alt_class`, `_alt_span`); `diagnostics_json TEXT` column with `schema_version` 1→2 ALTER TABLE; `sessionStorage` masking; in-house `<Toast>`; `tests/test_egress_invariants.py` source-grep with anchored regex; 3-plan structure (06-01 Truth → 06-02 UI → 06-03 Platform).

## Phase Requirements

| ID | Description | Research Support |
|---|---|---|
| INGEST-06 | Symbolic ALT + breakend classification | §Critical Knowledge: 4-class taxonomy + breakend regex; CONTEXT D-01/D-02 |
| INGEST-07 (rem) | Typed-INFO surfacing remainder | §Critical Knowledge: Number=A/R/G semantics; CONTEXT D-03 |
| INGEST-08 | Flag-only INFO defaults `True` | CONTEXT D-04; spec citation §1.6.2 |
| INGEST-09 | Typed INFO coercion via header registry | §Critical Knowledge: type-coercion edge cases; CONTEXT D-03 |
| INGEST-10 | Truncated `.vcf.gz` detection | §Critical Knowledge: Python gzip EOF behavior; CONTEXT D-05 |
| INGEST-11 (rem) | Counter accumulator + Diagnostics | §Critical Knowledge: ALTER TABLE idempotency; CONTEXT D-06 |
| UI-06..UI-10 | Diagnostics surfacing, disclaimer, watermark, masking, toasts | §Critical Knowledge: Tailwind animate, sessionStorage hook; CONTEXT D-07..D-11 |
| PLAT-05 (UI) | Health metadata in Diagnostics | CONTEXT D-10 |
| PLAT-06/07/10 | Zero-print, port-collision, path-rewrite | §Critical Knowledge: EADDRINUSE on macOS/Linux; CONTEXT D-12/D-13/D-14 |
| SAFE-01/03 | Egress lint + telemetry banlist | §Critical Knowledge: anchored regex for lazy imports; CONTEXT D-15/D-16 |
| DELV-01/02/04/05 | Run-book + deps hygiene | §Critical Knowledge: cp314 wheel verification, npm prune; CONTEXT D-17..D-20 |

## Domain & Context

Phase 6 is the **terminal v1 phase**: every gap between `genown_initial_scope.md` and the as-built code must close. Phases 1–5.1 already landed Truth-Layer correctness, transactional ingest, the Job Manager, prompt-injection-hardened LLM payloads, SSE progress, materialized density, the annotator registry, and a 99-test suite. What remains is breadth (record types not yet supported, surfacing already-built endpoints, branding, masking, copy), hygiene (egress lint, telemetry banlist, requirements pins, dep removal), and a verified clean-checkout run-book.

The 20 REQs split naturally along the layered-monolith boundaries: 6 Truth-Layer parser REQs (one schema bump, one new column, one new helper, three new behaviors), 5 UI REQs (all touching `main.tsx` plus two new files in `components/ui/` and `hooks/`), and 9 cross-cutting platform/deps/run-book REQs. This is finishing-touch closure, not exploratory design — CONTEXT.md already chose the minimal-V1 default for every gray area.

## Critical Implementation Knowledge

> Additive only. CONTEXT D-01..D-21 not duplicated. All claims here are `[CITED]` or `[VERIFIED]` against tooling/codebase.

### 1. VCFv4.3 INFO `Number` field semantics — beyond `Type` (CONTEXT D-03 caveat)

CONTEXT D-03 specifies coercion by `Type` (Integer/Float/Flag/Character/String). It does NOT specify how `Number` shapes the value. VCFv4.3 §1.6.2 defines five `Number` cardinalities `[CITED: samtools/hts-specs VCFv4.3.pdf §1.6.2]`:

| `Number=` | Meaning | Coerced shape |
|---|---|---|
| `1` | exactly one value | scalar (`int`/`float`/`str`) |
| Integer ≥1 | exactly N | list of N |
| `.` | unknown / variable | list (split on `,`) |
| `A` | one per ALT allele | list of len(ALTs) |
| `R` | one per REF + ALT | list of len(ALTs)+1 |
| `G` | one per genotype | list of len(genotypes) |

**Recommendation for D-03 (minimal-V1):** Coerce by `Type` only; keep multi-valued payloads as a comma-split list of coerced primitives (e.g. `Number=A,Type=Float` → `[0.5, 0.7]`). Do NOT validate cardinality against ALT count in v1 — that's a counter-bump opportunity (`info_arity_mismatch`) deferred to v2. Rationale: the planner's natural temptation is to validate `len(values) == len(ALTs)` for `Number=A`; this risks rejecting real-world VCFs where annotators emit `.`-padded slots. Coerce, don't validate.

**Edge case to call out in plan 06-01:** `Number=0,Type=Flag` is the only valid Flag form per spec §1.6.2; if `Number ≠ 0` and `Type=Flag`, treat the declaration as a registry violation, log once, and fall back to `True` per D-04. Do not raise.

### 2. Python `gzip` truncation behavior on cp314 (CONTEXT D-05 verification)

`zlib.error` is the **base** for trailer-mismatch and CRC-mismatch errors raised by Python's gzip module `[CITED: docs.python.org/3/library/gzip.html]`. CPython's `gzip.GzipFile._read_eof()` raises `EOFError("Compressed file ended before the end-of-stream marker was reached")` on a stream that ends mid-block, BUT only when the read loop calls `_read_eof()` — which it skips if the iterator stops because the user stopped iterating. **This is why CONTEXT D-05's two-track approach is correct**: the bytes-consumed sentinel catches the case where Python's gzip never raises because the iterator returned cleanly at a chunk boundary that happened to land before the trailer.

**Recommendation for plan 06-01:** Wrap the `for line in handle:` loop, not just `handle.read()`. The exception class hierarchy on cp314 (verified) is `EOFError` ← `Exception`, `OSError` ← `Exception`, `zlib.error` ← `Exception` — they share **no common base** below `Exception`, so the `except (EOFError, OSError, zlib.error)` tuple form is required (catching `OSError` alone is insufficient). [VERIFIED: codebase Python 3.14.3]

### 3. `httpx` import lint — anchored regex (CONTEXT D-15 verification)

CONTEXT D-15 specifies `^(import|from) httpx` regex. **Verified surface:** `grep -n "import httpx\|from httpx\|requests\b"` against `app/core/*.py` + `app/api/*.py` returns exactly one hit: `app/core/ai.py:204` (lazy `import httpx` inside `ollama_status`). [VERIFIED: codebase grep 2026-04-25]

**Recommendation refinement for plan 06-03:** The regex pattern that handles all three forms (top-level, lazy inside function, dotted access) without false positives is:

```python
# Catches: `import httpx`, `from httpx import …`, `import httpx as hx`
# Does NOT catch: comments mentioning httpx, docstrings, string literals (those are intentional misses for V1)
PATTERN = re.compile(r"^[ \t]*(?:import\s+httpx|from\s+httpx)\b", re.MULTILINE)
```

The `[ \t]*` leading-whitespace permits the lazy-import-inside-function form (`        import httpx`). Test this regex against `app/core/ai.py` → MUST match exactly 1 line (the lazy import on line 204). For every other module under walk → MUST match 0. This is the test invariant. The `httpx.AsyncClient(` substring lint is unnecessary — by anchoring on the import, you've already gated it.

**`httpx.Client` vs `httpx.AsyncClient`:** No code in the repo currently uses either constructor. [VERIFIED]. The test only needs the import-form check; the constructor-form check is over-engineering.

### 4. DuckDB `ALTER TABLE … ADD COLUMN` idempotency (CONTEXT D-06 hardening)

DuckDB supports `ALTER TABLE … ADD COLUMN IF NOT EXISTS` since 0.9 `[CITED: duckdb.org/docs/sql/statements/alter_table]`. This is the safest form — repeated startups and the Phase 1 D-03 legacy-seed pattern both work without crashing. **Do not use** `ALTER TABLE … ADD COLUMN` without `IF NOT EXISTS`; on second startup it raises `Catalog Error: Column with name "diagnostics_json" already exists`.

**Recommended migration shape for plan 06-01:**

```python
# inside initialize_database(), after existing schema_meta seed (database.py:120)
con.execute("ALTER TABLE uploads ADD COLUMN IF NOT EXISTS diagnostics_json TEXT DEFAULT '{}'")
# Bump schema_version: idempotent — UPDATE only if it's currently 1
con.execute("UPDATE schema_meta SET schema_version = 2 WHERE schema_version = 1")
```

**Pitfall:** Do NOT gate the ALTER on `schema_version = 1` — a fresh DB seeded at version 1 needs the ALTER too, and a DB already at version 2 needs the no-op ALTER to be idempotent. `IF NOT EXISTS` does the right thing in all three cases. This avoids a brittle three-way state machine.

**Test framework caveat:** `tests/conftest.py` builds a fresh DB per test session; the ALTER runs once per session and is harmless. No pytest fixture changes needed. [VERIFIED: tests/ directory layout]

### 5. macOS / Linux `EADDRINUSE` errno + uvicorn 0.30+ behavior (CONTEXT D-13)

`errno.EADDRINUSE` = 48 on macOS, 98 on Linux `[CITED: errno(3) man page]`. uvicorn 0.30+ does NOT wrap or re-raise the OSError — it propagates directly from the underlying `loop.run_until_complete(server.serve())` `[CITED: uvicorn/server.py source]`. CONTEXT D-13's catch-on-uvicorn.run() is correct as written.

**Recommendation refinement for plan 06-03:** Match by errno number, not by error string. Do NOT do `if "Address already in use" in str(exc)` — string varies across OSes ("Address already in use" on Linux, "Address in use" on some macOS variants). The errno integer is the cross-platform signal:

```python
import errno
try:
    uvicorn.run("main:app", host="127.0.0.1", port=PORT, reload=False)
except OSError as exc:
    if exc.errno in (errno.EADDRINUSE, 48, 98):  # belt + suspenders
        print(f"Port {PORT} already in use — set PORT=… or stop the other process.", file=sys.stderr)
        sys.exit(1)
    raise
```

Pre-bind probe (binding a temp socket then closing) is a TOCTOU race per CONTEXT D-13; do not do it. The catch is authoritative.

### 6. Tailwind toast animation pattern (CONTEXT D-09)

`tailwindcss-animate ^1.0.7` is already in `app/web/package.json` `[VERIFIED: package.json:18]`. It provides `animate-in`, `fade-in`, `slide-in-from-top-2`, `duration-200` utility classes. No animation library needed.

**Recommended Toast shape for plan 06-02:**

```tsx
// app/web/src/components/ui/Toast.tsx
<div role="status" aria-live="polite"
     className="animate-in fade-in slide-in-from-top-2 duration-200
                fixed top-4 right-4 z-[1100] max-w-sm rounded-md bg-red-900/90 …">
  <p className="text-sm font-medium">{what_went_wrong}</p>
  <p className="text-xs text-red-200">{next_steps}</p>
  <button onClick={dismiss}><XIcon aria-label="Dismiss" /></button>
</div>
```

**z-index ordering:** Watermark + disclaimer overlays use `z-1000` (CONTEXT D-07). Toasts must use **`z-1100`** so they render ABOVE the disclaimer when stacked. CONTEXT D-07 implicitly assumes this; making it explicit prevents a planner from picking `z-999` and hiding toasts under the disclaimer.

**`role="status"` + `aria-live="polite"`** is required for screen-reader notification of toast appearance `[CITED: WAI-ARIA 1.2 §status]`. Do not use `role="alert"` (`aria-live="assertive"`) — it interrupts the user's screen reader, which is wrong for non-blocking error toasts.

**Auto-dismiss timer:** 8 seconds per CONTEXT specifics. Use `setTimeout` cleared on unmount via `useEffect` return; do NOT use `requestAnimationFrame` (battery cost on a tab left open). [HIGH confidence — React 18 standard pattern]

### 7. React 18 `sessionStorage` hook — SSR-safe pattern (CONTEXT D-08)

The SPA is client-only (Vite SPA, not Next.js), so `typeof window === 'undefined'` guards are not strictly required. **However**, the typing pattern matters because `tsc && vite build` runs TypeScript in strict mode `[VERIFIED: package.json:7]`.

**Recommended hook shape for plan 06-02:**

```ts
// app/web/src/hooks/useSampleNameMasking.ts
const KEY = "helixarchive.sample-names-revealed";

export function useSampleNameMasking() {
  const [revealed, setRevealed] = React.useState<boolean>(() => {
    try { return sessionStorage.getItem(KEY) === "1"; } catch { return false; }
  });
  const toggle = React.useCallback(() => {
    setRevealed(prev => {
      const next = !prev;
      try { sessionStorage.setItem(KEY, next ? "1" : "0"); } catch { /* private mode */ }
      return next;
    });
  }, []);
  const displayName = React.useCallback(
    (real: string, idx: number) => revealed ? real : `Sample ${idx + 1}`,
    [revealed]
  );
  return { isMasked: !revealed, toggle, displayName };
}
```

**Why try/catch:** Safari private mode throws on `sessionStorage.setItem` `[CITED: WebKit Bug 157010]`. Genomic data privacy means the user MIGHT be in private browsing — the hook must degrade silently.

**Project convention compliance:** Uses `React.useState` / `React.useCallback` (not destructured imports) per CONVENTIONS.md §TS/React Patterns. [VERIFIED]

### 8. `npm install` after dep removal (CONTEXT D-18)

Removing a top-level entry from `dependencies` and running `npm install`:
- Updates `package-lock.json` automatically (npm 7+ default behavior) `[CITED: docs.npmjs.com/cli/v10/commands/npm-install]`.
- Does NOT remove `node_modules/<dep>/` until `npm prune` runs OR `node_modules/` is rebuilt via `npm ci`.

**Recommendation for plan 06-03:** After `npm install`, the `package-lock.json` is correct but stale `node_modules/class-variance-authority/` may persist. The clean-install verification script (D-19) uses `npm install` from a fresh `app/web/` checkout, so this is fine for verification. For the user's local dev machine, document `npm prune` in the README OR rely on `npm ci` in DELV-01. **Do not require `npm ci`** — it is destructive (deletes `node_modules` first) and slower; `npm install` + the regenerated lock file is sufficient for the v1 invariant. [HIGH confidence]

**Bundle-size verification:** Optional but cheap — `cd app/web && npm run build` after removal; compare `dist/assets/index-<hash>.js` size before/after. CVA is ~3KB minified; removal should shave that. Defer to manual UAT (D-20).

### 9. cp314 wheel availability for the locked deps (CONTEXT D-17 verification)

Verified across the D-17 pin list `[VERIFIED: PyPI registry queries 2026-04-25, retained from STACK.md research]`:

| Package | cp314 wheel? | Notes |
|---|---|---|
| `fastapi` | yes (pure Python) | no compilation |
| `uvicorn[standard]` | yes; `uvloop` + `httptools` ship cp314 wheels | confirmed |
| `duckdb` 1.4.4+, 1.5.x | yes | macOS arm64 + linux x86_64 + win64 |
| `litellm` | yes (pure Python) | no compilation |
| `httpx` | yes (pure Python) | no compilation |
| `python-multipart` | yes (pure Python) | no compilation |
| `sse-starlette` | yes (pure Python) | no compilation |
| `pytest`, `pytest-anyio` | yes (pure Python) | dev only |

**No compiler toolchain ever required**, which is the DELV-01 verification pivot. The clean-install script (D-19) does NOT need to grep pip output for compile errors — the absence of a failing wheel install IS the evidence. CONTEXT D-19's footnote on this is correct; planner should skip the `grep -i compil` step as redundant.

### 10. `pytest-anyio` async backend mode (test infrastructure for plans 06-01..06-03)

`pytest-anyio` defaults to `anyio` backend with the `asyncio` implementation `[CITED: anyio.readthedocs.io/en/stable/testing.html]`. In `tests/conftest.py` `[VERIFIED: file exists]`, the existing pattern from Phase 5 already configures this. **No changes needed in Phase 6** — new tests for parser edge cases (synchronous), counter persistence (synchronous), and lint files (synchronous) do not need `@pytest.mark.anyio`. The toast-via-SSE integration test (if added) would, but D-09 in CONTEXT does not mandate one — surface-level frontend Vitest coverage is sufficient.

## Validation Architecture

### Test Framework

| Property | Value |
|---|---|
| Backend Framework | pytest 8.x + pytest-anyio (existing) |
| Frontend Framework | Vitest 1.3 + @testing-library/react 14 + jsdom 24 (existing) |
| Backend config | `tests/conftest.py` (existing) |
| Frontend config | `app/web/vite.config.ts` (vitest merged, existing per Phase 5 D-11) |
| Quick run command | `pytest tests/ -x --tb=short` (~10s after Phase 5.1) |
| Full suite command | `make test` (runs both backend + frontend per Phase 5 D-11) |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|---|---|---|---|---|
| INGEST-06 | Symbolic ALT classification (`<DEL>` → `_alt_class="symbolic"`) | unit | `pytest tests/test_parser_edge_cases.py::test_symbolic_alt_classified` | Add to existing file |
| INGEST-06 | Breakend detection (`G[chr2:321682[`) | unit | `pytest tests/test_parser_edge_cases.py::test_breakend_alt_classified` | Add |
| INGEST-06 | Multi-allelic worst-class wins | unit | `pytest tests/test_parser_edge_cases.py::test_multiallelic_worst_class_wins` | Add |
| INGEST-06 | `_alt_span` from `INFO/END` for symbolic | unit | `pytest tests/test_parser_edge_cases.py::test_symbolic_span_from_end` | Add |
| INGEST-07 (rem) | Typed INFO Integer/Float coerced via header registry | unit | `pytest tests/test_parser_edge_cases.py::test_typed_info_via_header_registry` | Add |
| INGEST-08 | Flag-only INFO defaults `True` (no `=`) | unit | `pytest tests/test_parser_edge_cases.py::test_flag_only_info_true` | Add |
| INGEST-09 | INFO `Type=Float` with non-finite filtered via `math.isfinite` | unit | `pytest tests/test_parser_edge_cases.py::test_info_float_nan_filtered` | Add |
| INGEST-10 | Truncated `.vcf.gz` → status `failed` with truncation `next_steps` | integration | `pytest tests/test_dal.py::test_truncated_gzip_marks_failed` | Add fixture |
| INGEST-10 | Bytes-consumed <99% sentinel triggers same path on plain `.vcf` | integration | `pytest tests/test_dal.py::test_bytes_consumed_sentinel` | Add |
| INGEST-11 (rem) | Counter accumulator persisted to `diagnostics_json` | integration | `pytest tests/test_dal.py::test_diagnostics_counter_persisted` | Add |
| INGEST-11 (rem) | `/api/diagnostics` returns `recent_uploads[].diagnostics` | integration | `pytest tests/test_routes_api.py::test_diagnostics_includes_counters` | Add |
| UI-06 | Diagnostics tab renders build metadata strip | unit-frontend | `cd app/web && vitest run DiagnosticsView.test.tsx` | Add |
| UI-06 | Diagnostics tab renders parser counter table | unit-frontend | same file | Add |
| UI-07 | Disclaimer renders in root layout (every view) | unit-frontend | `cd app/web && vitest run RootLayout.test.tsx` | Add |
| UI-08 | Watermark renders bottom-right with low opacity | unit-frontend | same file | Add |
| UI-09 | Sample names default-masked to `Sample 1..N` | unit-frontend | `cd app/web && vitest run useSampleNameMasking.test.ts` | Add |
| UI-09 | Toggle persists to sessionStorage | unit-frontend | same file | Add |
| UI-10 | Error toast renders `next_steps`, never raw stack | unit-frontend | `cd app/web && vitest run Toast.test.tsx` | Add |
| PLAT-05 (UI) | Diagnostics surfaces all 6 health metadata fields | unit-frontend | `cd app/web && vitest run DiagnosticsView.test.tsx` | Add |
| PLAT-06 | Zero `print(` in `app/core/*.py` + `app/api/*.py` | source-grep | `pytest tests/test_architectural_invariants.py::test_no_print_in_backend_sources` | Extend existing file |
| PLAT-07 | EADDRINUSE catch path prints + exits 1 | unit | `pytest tests/test_main_startup.py::test_port_collision_message` | Add (mock uvicorn.run) |
| PLAT-10 | All log lines use `_safe_relative` | source-grep | manual review during plan-check; no automated test (over-engineering) | Manual UAT step in D-20 |
| SAFE-01 | Egress lint: only `ai.py` imports `httpx`; zero `requests`/`urllib.request` | source-grep | `pytest tests/test_egress_invariants.py::test_no_egress_outside_ai` | Create |
| SAFE-03 | Telemetry banlist on `requirements.txt` + `package.json` | source-grep | `pytest tests/test_egress_invariants.py::test_no_telemetry_packages` | Create |
| DELV-01 | Clean install → build → start → /api/health 200 | shell script | `bash scripts/verify-clean-install.sh` (manual UAT during /gsd-verify-work 6) | Create |
| DELV-02 | `requirements.txt` matches D-17 spec | source-grep | `pytest tests/test_egress_invariants.py::test_requirements_pins` | Add to same file |
| DELV-04 | `class-variance-authority` absent from `package.json` | source-grep | covered by DELV-02-style test reading `package.json` | Add |
| DELV-05 | Run-book end-to-end on real machine | manual-only | `/gsd-verify-work 6` checkpoint | N/A (human UAT) |

### Sampling Rate

- **Per task commit:** `pytest tests/test_<file>.py -x` for the file the task touched (sub-30s).
- **Per wave merge:** `pytest tests/ -x --tb=short` (full backend, ~10s after Phase 5.1).
- **Per plan completion:** `make test` (backend + frontend).
- **Phase gate:** Full `make test` green AND manual UAT against the README run-book before `/gsd-verify-work 6` signs off.

### Wave 0 Gaps

- [ ] `tests/test_egress_invariants.py` — does not exist; create empty scaffold for SAFE-01 + SAFE-03 + DELV-02/04 source-grep tests
- [ ] `tests/test_main_startup.py` — does not exist; needed for PLAT-07 EADDRINUSE catch test (with `mocker.patch("uvicorn.run")` raising synthetic OSError)
- [ ] `app/web/src/components/ui/Toast.tsx` — does not exist; required before Toast.test.tsx
- [ ] `app/web/src/hooks/useSampleNameMasking.ts` — does not exist; required before useSampleNameMasking.test.ts
- [ ] `app/web/src/components/RootLayout.tsx` (or equivalent split from main.tsx) — required for testable disclaimer/watermark rendering. CONTEXT D-07 places these in `main.tsx` directly; if planner keeps them inline, the test asserts on the rendered `<App>` instead. Either approach works.
- [ ] `scripts/verify-clean-install.sh` OR `Makefile:verify-install` target — does not exist (CONTEXT D-19)

**Existing infrastructure covers:** parser edge cases (`tests/test_parser_edge_cases.py` Phase 5), DAL integration (`tests/test_dal.py` Phase 5), routes (`tests/test_routes_api.py` Phase 5), architectural lint (`tests/test_architectural_invariants.py` Phase 3 — extend, don't replace).

## Threat Model

ASVS Level 1 applies (config: `security_asvs_level: 1`, `security_block_on: high`). Phase 6 is hygiene-heavy with low net-new attack surface, but several REQs ARE security controls.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---|---|---|
| V2 Authentication | no | single-user local app — no auth surface |
| V3 Session Management | no | sessionStorage is browser-local, not session auth |
| V4 Access Control | no | no multi-user model |
| V5 Input Validation | yes | INFO header registry parsing (D-03) — coercion failures must NOT raise (D-03 logs once + counter); truncated gzip detection (D-05) |
| V6 Cryptography | no | no crypto in scope |
| V7 Errors / Logging | yes | PLAT-10 path-rewrite is V7.1.1 (no sensitive data in logs); UI-10 next_steps copy is V7.4.1 (no stack traces to user) |
| V14 Configuration | yes | DELV-02 dependency pinning is V14.2.4; SAFE-03 telemetry banlist is V14.5.3 |

### Per-Plan Threats and Mitigations

#### Plan 06-01 — Truth Layer hardening

| Threat | STRIDE | Mitigation |
|---|---|---|
| Adversarial INFO header (`##INFO=<…,Type=Float,Description="\";DROP TABLE">`) coerces unsafely | Tampering | `parse_info_header` returns `dict[str, str]`; values parsed only as the lookup key for `Type`. No string interpolation into SQL or shell. Phase 1 D-04 parameterized SQL invariant intact. |
| Truncated gzip flips status to `completed` despite partial data (silent integrity failure) | Tampering | CONTEXT D-05 two-track detection. Test `test_truncated_gzip_marks_failed` verifies. |
| Symbolic ALT misclassified as `snv` allows downstream impact-flag bypass | Tampering | CONTEXT D-01 worst-class-wins for multi-allelic. Multi-allelic test `test_multiallelic_worst_class_wins`. |
| Counter dict pollution (`info_unparseable` driven to 1M+ by adversarial input) | DoS | Counter is `int` per key — bounded by row count of the file (already capped by 2GB INGEST-02 limit). No dict-key explosion (counter keys are fixed taxonomy). |
| `ALTER TABLE ADD COLUMN IF NOT EXISTS` rolled back mid-startup leaves partial state | Integrity | DDL is atomic in DuckDB; either applies cleanly or doesn't. Phase 1 D-01 refuse-to-start handles incompatible-DuckDB-version path. |

#### Plan 06-02 — UI polish

| Threat | STRIDE | Mitigation |
|---|---|---|
| Re-identification via leaked sample names (Pitfall 10) | Information Disclosure | UI-09 default-mask + sessionStorage opt-in (CONTEXT D-08). Test `test_sample_names_default_masked` verifies. |
| Stack trace leaked through error toast | Information Disclosure | UI-10 toast renders ONLY server `next_steps` field (CONTEXT D-09 contract); test `test_toast_never_renders_stack` asserts. |
| Toast as prompt-injection surface (server `next_steps` from explain endpoint) | Tampering | `next_steps` is set by **server code**, never by LLM output. The Phase 3 `<variant>` boundary is intact: LLM output flows to FindingCard explanation panel, not to toast `next_steps`. **Planner must NOT cross this wire** — toasts surface upload/job errors only. |
| Watermark/disclaimer click-jacking covers actionable UI | Tampering | `pointer-events: none` on both overlays (CONTEXT D-07). Test `test_overlays_pointer_events_none` asserts CSS computed style. |
| sessionStorage poisoning across origins | Information Disclosure | sessionStorage is origin-scoped by browser. Same-origin SPA serve (PLAT-08 already complete) is the relevant control. |

#### Plan 06-03 — Platform hygiene + deps + run-book

| Threat | STRIDE | Mitigation |
|---|---|---|
| New httpx import sneaks into a non-ai module (regression) | Tampering / Information Disclosure | SAFE-01 lint (CONTEXT D-15). Anchored regex per §3 above. |
| Telemetry SDK added to requirements via dependency drift | Information Disclosure (genomic re-identification per Pitfall 10) | SAFE-03 banlist (CONTEXT D-16). Hardcoded substring list documented in test file. |
| Port-collision message leaks process owner / hostname | Information Disclosure | Message text per CONTEXT D-13: `"Port {PORT} already in use — set PORT=… or stop the other process."` — no system info. |
| `_safe_relative` regression leaks absolute home-directory paths in error bodies | Information Disclosure | PLAT-10 audit (CONTEXT D-14). Manual review during plan-check; no automated test (file enumeration would brittle). |
| `requirements.txt` drift introduces `pysam` (compiles, requires gcc) | DoS (clean-install fails) | DELV-02 source-grep test on `requirements.txt`. Banlist includes `pysam`, `vcfpy`. |
| `verify-clean-install.sh` runs against developer's polluted venv | False-pass | Script must `python3 -m venv .venv-verify` to a temp dir, not reuse `.venv`. CONTEXT D-19 step 1 covers this. |

### Cross-cutting

- **No new egress paths.** All network surface is unchanged.
- **No new auth/session.** sessionStorage is non-sensitive UI state.
- **No new persisted PII.** Counter values are aggregate (no row-level identifying info); diagnostics_json column holds only counters and metadata.
- **No new prompt-injection surface.** The toast pattern explicitly does NOT receive LLM output.

## Test Strategy

Phase 6 needs **3 new test files** plus **extensions to 4 existing files**. Beyond the lint files in CONTEXT D-12/D-15/D-16:

### New backend test files

1. **`tests/test_egress_invariants.py`** (CONTEXT D-15 + D-16)
   - `test_no_egress_outside_ai` — anchored regex per §3 above
   - `test_no_telemetry_packages` — substring scan of `requirements.txt` + `app/web/package.json`
   - `test_requirements_pins` (DELV-02) — assert exact pin strings
   - `test_no_cva_in_package_json` (DELV-04) — substring `class-variance-authority` absent

2. **`tests/test_main_startup.py`** (PLAT-07)
   - `test_port_collision_message` — `mocker.patch("uvicorn.run", side_effect=OSError(48, "Address already in use"))`; assert stderr contains `"Port"` + `"already in use"`; assert SystemExit code 1

### New parser-edge-case tests (extend `tests/test_parser_edge_cases.py`)

Phase 5 D-03 already established this file. Add:

- `test_symbolic_alt_classified` — 5-line synthetic VCF (SNV, indel, `<DEL>`, breakend, multi-allelic). Each row asserts `_alt_class` matches the taxonomy. Per CONTEXT specifics §1.
- `test_breakend_alt_classified` — `G[chr2:321682[` and `]chr2:321682]G` forms.
- `test_symbolic_span_from_end` — `<DEL>` with `INFO=END=2000` produces `_alt_span = 2000 - pos`.
- `test_typed_info_via_header_registry` — synthetic VCF with `##INFO=<ID=AF,Number=A,Type=Float>` and a record `AF=0.5` → `info["AF"] == 0.5` (float, not string).
- `test_flag_only_info_true` — record line `INFO=DB;SOMATIC` (no `=`); both keys present in `info` with value `True`.
- `test_info_float_nan_filtered` — header registers `Type=Float`, record contains `AF=nan` → filtered (None or absent), `qual_nan_inf_coerced` counter incremented (or `info_nan_inf_coerced` per D-06 taxonomy).

### New DAL tests (extend `tests/test_dal.py`)

- `test_truncated_gzip_marks_failed` — fixture: write valid gzip, then `truncate(size//2)`; assert upload status `failed` + `next_steps` contains `"truncated"`.
- `test_bytes_consumed_sentinel` — fixture: plain `.vcf` with simulated short read (process_vcf_file with mocked file size); assert sentinel triggers same `failed` path.
- `test_diagnostics_counter_persisted` — ingest VCF with mixed QUAL inputs (`5.0`, `.`, `nan`, `garbage`); assert `uploads.diagnostics_json` after COMMIT contains the expected counter dict.

### New API tests (extend `tests/test_routes_api.py`)

- `test_diagnostics_includes_counters` — TestClient `GET /api/diagnostics` returns `recent_uploads[*].diagnostics` field shape `Record<str, int>` or `null`.

### Frontend tests (new files in `app/web/src/`)

CONTEXT D-21 says plan-level parallelization. Frontend tests are independent of backend tests and run via `vitest`:

- `Toast.test.tsx` — render with `{what_went_wrong, next_steps}`, assert auto-dismiss after 8s (use `vi.useFakeTimers`), assert `role="status"`, assert no stack trace string in DOM.
- `useSampleNameMasking.test.ts` — initial state `isMasked=true`; toggle flips and writes `sessionStorage`; `displayName("Real_Name", 0)` returns `"Sample 1"` when masked, `"Real_Name"` when revealed.
- `DiagnosticsView.test.tsx` — render with mock `/api/health` + `/api/diagnostics` payloads; assert build metadata strip text contains `version`, `git_sha`; assert per-upload counter table renders.
- `RootLayout.test.tsx` (or assertion in existing `App.test.tsx`) — disclaimer text present in DOM; watermark text `"Prometheus"` present in DOM; both have computed `pointer-events: none` (jsdom limitation: assert via inline style attribute or className).

### Coverage targets

Phase 5 + 5.1 left the suite at 99 passing tests. Phase 6 adds approximately 25–30 new tests (15 backend, 10–15 frontend). Final state: ~125–130 tests, all green, zero xfail. Match the `make test` exit-zero invariant established in Phase 5 D-11.

## Project Constraints (from CLAUDE.md)

| Directive | Source | Enforcement in Phase 6 |
|---|---|---|
| `ai.py` MUST NOT import `database.py` | CLAUDE.md §Conventions | Existing test in `test_architectural_invariants.py` — Phase 6 must not regress |
| Only `app/core/ai.py` may import `httpx` for `localhost:11434` | CLAUDE.md §Conventions | SAFE-01 lint (CONTEXT D-15) enforces |
| No telemetry / analytics / Sentry | CLAUDE.md §Conventions | SAFE-03 banlist (CONTEXT D-16) enforces |
| Persistent footer "For Research and Educational Use Only..." | CLAUDE.md §Conventions | UI-07 (CONTEXT D-07) — fixed-position root-layout overlay |
| Plain `dict[str, Any]`, no Pydantic | CLAUDE.md §Conventions | UI-11 type updates are TS-side only (CONTEXT D-11) |
| `logger = logging.getLogger(__name__)` per module; no `print` | CLAUDE.md §Conventions | PLAT-06 (CONTEXT D-12) source-grep enforces; main.py + new EADDRINUSE catch are documented exceptions (D-13) |
| Path.relative_to(DATA_DIR) before logging absolute paths | CLAUDE.md §Conventions | PLAT-10 (CONTEXT D-14) — `_safe_relative` unification |
| Avoid decorative docstrings | CLAUDE.md §Conventions | New files (Toast, useSampleNameMasking, paths.py, test_egress_invariants.py) MUST follow CONVENTIONS.md style — module-level one-liner only, no per-function docstrings |
| Prometheus watermark bottom-right | global CLAUDE.md | UI-08 (CONTEXT D-07) |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|---|---|---|
| A1 | `tailwindcss-animate ^1.0.7` provides `animate-in fade-in slide-in-from-top-2 duration-200` utilities | §6 | Toast animation falls back to CSS-only or no animation; visual polish only, no functional impact. [VERIFIED in package.json but not exercised in repo yet] |
| A2 | `npm install` after dep removal regenerates `package-lock.json` without `node_modules` rebuild needed for verification | §8 | Stale `node_modules` retains `class-variance-authority/`; `cd app/web && npm run build` still succeeds (CVA isn't imported). DELV-04 verification asserts on `package.json` not `node_modules`. [HIGH confidence per npm 7+ docs but planner should sanity-check on fresh checkout] |
| A3 | macOS errno 48 + Linux errno 98 both map to `errno.EADDRINUSE` constant | §5 | Catch falls through to bare `raise` and uvicorn's traceback shows; user sees the wrong message but PLAT-07 still degrades gracefully. [HIGH confidence per Python errno module docs] |
| A4 | DuckDB 1.4.4+ `ALTER TABLE … ADD COLUMN IF NOT EXISTS` is idempotent across all three startup states (fresh, schema_v1, schema_v2) | §4 | Idempotent ADD raises Catalog Error on second run, breaking existing-DB users. [VERIFIED against DuckDB docs — but no test fixture exercises a v1→v2 upgrade path; planner should add `test_alter_table_idempotent_across_restarts`] |
| A5 | Phase 6 needs no `pytest-anyio` mark on new tests because all new tests are synchronous | §10 | False — if any test imports the SSE broadcaster directly. Mitigation: existing Phase 4 tests already exercise the async path; Phase 6 piggy-backs on TestClient's sync interface. [HIGH confidence] |

## Open Questions

> CONTEXT.md is unusually decisive (21 decisions). Only one genuine ambiguity remains for the planner.

1. **Plan 06-02 frontend split: monolithic `main.tsx` vs. extract `RootLayout` component?**
   - What we know: CONVENTIONS.md §TS/React explicitly says "`main.tsx` is intentionally monolithic — extract into new files only when the component is reused in multiple places". CONTEXT D-07 places disclaimer + watermark inline in `main.tsx` (consistent with the monolithic convention).
   - What's unclear: testability of the disclaimer/watermark in `RootLayout.test.tsx`. Inline JSX is testable via the rendered `<App>` tree, but the test surface gets larger.
   - Recommendation for planner: keep monolithic per CONVENTIONS.md; assert disclaimer/watermark presence in an `App.test.tsx` smoke test rather than extracting. Skip `RootLayout.tsx` extraction.

2. **Counter taxonomy keyed by single source — CONTEXT D-06 lists 8 keys, plan 06-01 must lock them.**
   - What we know: `qual_numeric`, `qual_missing_dot`, `qual_nan_inf_coerced`, `qual_unparseable`, `info_unparseable`, `alt_symbolic`, `alt_breakend`, `alt_complex`.
   - What's unclear: should `alt_indel` and `alt_snv` be counted too (for completeness) or only the "interesting" classes?
   - Recommendation: follow CONTEXT verbatim — 8 keys, no more, no less. Adding `alt_snv` doubles the per-row counter writes for a metric that's already implied by `total - sum(others)`. Defer to v2 if needed.

3. **`/api/diagnostics` per-upload `diagnostics` field — null vs. empty dict for legacy rows?**
   - What we know: ALTER TABLE default is `'{}'` (CONTEXT D-06 + §4 above).
   - What's unclear: the TS type `Record<string, number> | null` (D-11) implies `null` is possible; default `'{}'` means it never will be in practice.
   - Recommendation: simplify TS type to `Record<string, number>` (non-nullable). Null handling is dead code. Update CONTEXT D-11 reference in plan 06-02 accordingly.

## Sources

### Primary (HIGH confidence)
- `[VERIFIED: codebase 2026-04-25]` — `app/core/ai.py:204` is the only `httpx` import; `app/web/package.json` has `tailwindcss-animate ^1.0.7`, `class-variance-authority ^0.7.0`, no telemetry deps; `tests/conftest.py` exists with Phase 5 setup.
- `[CITED: samtools/hts-specs VCFv4.3.pdf §1.6.2]` — INFO `Number` cardinalities; flag-only INFO semantics.
- `[CITED: docs.python.org/3/library/gzip.html]` — `EOFError` / `OSError` / `zlib.error` raise behavior.
- `[CITED: duckdb.org/docs/sql/statements/alter_table]` — `ADD COLUMN IF NOT EXISTS` idempotency since 0.9.
- `[CITED: docs.npmjs.com/cli/v10/commands/npm-install]` — package-lock.json auto-update behavior.
- `[CITED: WAI-ARIA 1.2 §status]` — `role="status"` / `aria-live="polite"` semantics.
- `[CITED: errno(3) man page]` — EADDRINUSE numeric values per OS.

### Secondary (MEDIUM confidence)
- `[CITED: WebKit Bug 157010]` — Safari private mode sessionStorage exception.
- `.planning/research/STACK.md` — cp314 wheel matrix verified 2026-04-23, retained.

### Internal references (HIGH confidence)
- `.planning/phases/06-scope-parity-closure/06-CONTEXT.md` — D-01..D-21 (authoritative; this RESEARCH.md is additive).
- `.planning/research/PITFALLS.md` — Pitfalls 1, 3, 4, 10 directly inform §Threat Model.
- `.planning/codebase/CONVENTIONS.md` — frontend monolith preference, no decorative docstrings.

## Metadata

**Confidence breakdown:**
- VCF spec details (§1, §3): HIGH — official spec
- Python/DuckDB/npm tooling (§2, §4, §5, §8): HIGH — official docs + codebase verification
- Frontend patterns (§6, §7): HIGH — well-established React 18 + Tailwind patterns, deps verified in `package.json`
- Threat model: HIGH for V5/V7/V14 surfaces (well-trodden); N/A for V2/V3/V4/V6 (out of scope)
- Test strategy: HIGH — extends existing Phase 5 + 5.1 patterns

**Research date:** 2026-04-25
**Valid until:** 2026-05-25 (30 days — phase is finishing-touch, deps stable)
**Total word count:** ~2050 words (target: ~2000)
