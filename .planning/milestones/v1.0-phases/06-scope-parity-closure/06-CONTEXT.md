# Phase 6: Scope-Parity Closure — Context

**Gathered:** 2026-04-25
**Status:** Ready for planning
**Mode:** `--auto` (Claude selected the recommended minimal-V1 default for every gray area; user can override before `/gsd-plan-phase 6`)

<domain>
## Phase Boundary

Close every remaining gap between `genown_initial_scope.md` and the as-built code. With Phases 1–5 + 5.1 landed (Truth Layer correct, Job Manager owning ingest, Explanation Layer hardened, real-time UX live, tests + registry in place, ESCALATE-5.1 bugs flipped from `xfail` to passing), the surface still missing is broader VCF record support, privacy/branding defaults, observability, deps hygiene, and a verified clean-checkout run-book.

**In scope (20 REQs):**
- **VCF parser hardening** — INGEST-06 (symbolic ALT + breakend classification), INGEST-07 remainder (typed-INFO surfacing beyond the multi-sample FORMAT sliver Phase 5.1 closed), INGEST-08 (flag-only INFO → True), INGEST-09 (typed INFO coercion via `##INFO=<...>` header registry), INGEST-10 (truncated-gzip detection), INGEST-11 remainder (`nan_inf_coerced` counter + Diagnostics surfacing).
- **UI polish** — UI-06 (Diagnostics tab surfaces health metadata + parser counters), UI-07 (persistent bottom-center research disclaimer), UI-08 (Prometheus watermark bottom-right), UI-09 (sample-name default-mask + per-session reveal toggle), UI-10 (error toasts use server `next_steps` copy, never raw stack traces).
- **Platform hygiene** — PLAT-06 (`logger = logging.getLogger(__name__)` everywhere; zero `print` calls in backend src outside the one documented `main.py` exception), PLAT-07 (port-in-use → "Port 3003 already in use — set PORT=… or stop the other process" with non-zero exit), PLAT-10 (`Path.relative_to(DATA_DIR)` rewrite for every logged or API-error-body filesystem path; unifies the `_safe_relative` duplication left by Plan 02-01).
- **Architectural + deps** — SAFE-01 (architectural test asserting no module outside `app/core/ai.py` imports `requests` / `httpx.Client` / `urllib.request`), SAFE-03 (telemetry-package banlist test on `requirements.txt` + `app/web/package.json`), DELV-02 (pin `requirements.txt` to the exact REQUIREMENTS.md DELV-02 bounds; `pysam` / `vcfpy` stay absent), DELV-04 (remove unused `class-variance-authority` from `app/web/package.json`).
- **Run-book** — DELV-01 (clean-checkout install → build → start verified), DELV-05 (README end-to-end run-book — ingest `examples/sample.vcf` → click Finding Card → see explanation → view Diagnostics).
- **PLAT-05 surfacing only** — endpoint shape closed in Phase 5.1; this phase wires the four metadata fields (`version`, `git_sha`, `started_at`, `build_id`) into the Diagnostics tab via UI-06.

**Out of scope (deferred or already closed):**
- Gene-symbol search (V2-Q-01, ROADMAP §Phase 6 research flag — resolved deferred).
- Persistent LLM explanations (V2-AI-01).
- BCF support, ClinVar/dbSNP live annotation, multi-turn chat, anatomical chromosome rendering, Docker/cloud deploy (REQUIREMENTS.md §Out of Scope — hard-blocked).
- Pydantic response models / OpenAPI→TS codegen (REQUIREMENTS.md §OOS — drift not painful enough yet).
- INGEST-07 multi-sample FORMAT capture (closed Phase 5.1, D-01 — surfaces here only via UI-09 sample-name masking).
- INGEST-11 nan/inf coercion logic (closed Phase 5.1, D-04 — counter + Diagnostics surfacing remain here).
- PLAT-05 endpoint shape (closed Phase 5.1, D-05/D-07 — UI surfacing remains here via UI-06).
- New annotators (V2-ANN-01/02). Registry shipped Phase 5; no new implementations in v1.

**Non-goals:**
- No new features beyond REQ-listed scope. No refactors beyond what unifies obvious duplication (`_safe_relative`). No touching the AI / Truth-Layer architectural boundary.

</domain>

<decisions>
## Implementation Decisions

All decisions below are Claude's recommended-default selections under `--auto`. Each is the **minimal-V1, narrow-fix** option consistent with the user's documented "trust your minimal-V1 recommendation" preference (Phase 5 + 5.1 CONTEXTs; user_role memory). The phase is large by REQ count but each REQ is a finishing-touch closure, not exploratory design.

### A. VCF parser hardening (INGEST-06, 07-rem, 08, 09, 10, 11-rem)

- **D-01 (INGEST-06 — symbolic ALT classification):** Classify ALT in `parse_vcf_line` into one of `{"snv", "indel", "symbolic", "breakend", "complex"}` and store the verdict under reserved key `_alt_class` in the existing `info_json` blob — same fold-into-info_json pattern as Phase 5.1 D-01. **No DB schema change** (`schema_meta.schema_version` stays put — refuse-to-start migration would be triggered for a single-column win).
  - **Why:** Schema bump is too expensive for one classification field. The `info_json` blob is already a free-form structured payload, reserved-underscore-prefix keys (`_alt_class`, `_alt_span`, see D-02) are conventionally distinguishable from VCF INFO keys (which are upper-case alphanumeric per VCFv4.3 §1.6.1). Phase 5.1 D-01 set the precedent; Phase 6 reuses it.
  - **How to apply:** Branch on `alt.startswith("<")` → `"symbolic"`; on `"[" in alt or "]" in alt` → `"breakend"`; on `len(ref) == len(alt) == 1` → `"snv"`; on `len(ref) != len(alt)` and both literal → `"indel"`; else `"complex"`. Multi-allelic (`alt = "A,T,<DEL>"`) is split on `,` and the worst class wins (symbolic > breakend > complex > indel > snv).

- **D-02 (INGEST-06 — span derivation):** For symbolic ALT, derive span from `INFO/END` when present; fall back to `max(len(REF), len(ALT))` for literal variants. Store under `_alt_span` (int) in `info_json`. Density map (Phase 4 already shipped) is a binned visualization on `pos`, not span — UI consumption of `_alt_span` is **not** wired in Phase 6 (added when a future phase needs it).
  - **Why:** Pitfall 1 (Symbolic ALTs silently dropped) calls out that span must come from `INFO/END` for symbolic alleles. Storing the span now is cheap insurance; rendering it later is a separate phase.

- **D-03 (INGEST-07 remainder + INGEST-09 — typed INFO via header registry):** Parse `##INFO=<ID=…,Number=…,Type=…>` declarations from the VCF header into an in-memory `dict[str, str]` (`info_types`) at the start of each ingest. `parse_vcf_line` accepts an optional `info_types: dict[str, str] | None = None` parameter and coerces INFO values per declared `Type`: `Integer` → `int`, `Float` → `float` (with `math.isfinite` filter — Phase 5.1 D-04 pattern reused), `Flag` → `True`, `Character` → 1-char str, `String` → str. Unknown / missing-from-registry keys stay as raw strings (current behavior).
  - **Why:** Pitfall 2 INFO grammar permits arbitrary types; without the registry, every value is a string and downstream consumers (search, filtering, density) can't compare numerically. Phase 5.1 D-03 already added the optional-parameter pattern (`sample_names=None`); same shape extends naturally.
  - **How to apply:** New helper `parse_info_header(header_lines: list[str]) -> dict[str, str]` in `vcf_parser.py`. `iter_vcf_records` captures `##INFO=` lines as it sees them and passes the registry to `parse_vcf_line`. Coercion failures (`"abc"` declared `Integer`) → log `logger.warning` once per (upload_id, key), keep raw string, increment `unparseable` counter (D-06).

- **D-04 (INGEST-08 — flag-only INFO):** Already handled implicitly by D-03 (`Flag` type coerces to `True`). Standalone behavior: if a VCF has no `##INFO=<ID=DB,Type=Flag>` declaration but the line contains `INFO=DB;` (no `=`), default to `True` (the VCFv4.3 §1.6.2 implicit-flag convention).
  - **Why:** Real-world VCFs ship without complete `##INFO` headers; defensive default matches the spec.

- **D-05 (INGEST-10 — truncated-gzip detection):** Two-track detection (Pitfall 3 verbatim recommendation):
  1. **Exception capture:** Wrap the gzip iterator's `for line in fh:` in `try/except (EOFError, OSError, zlib.error)` → mark upload `failed` with `next_steps = "File appears truncated. Re-download and retry."`.
  2. **Bytes-consumed sentinel:** Tally `bytes_consumed` during ingest; at clean-EOF, compare against `os.path.getsize(path)`. If consumed < 99% of input, mark `failed` with the same `next_steps`. (Both `.vcf` plain and `.vcf.gz` apply — for plain `.vcf` the comparison is byte-exact, so the 99% threshold is effectively 100%.)
  - **Why:** Python stdlib `gzip` does not always raise on trailer mismatch; bytes-consumed is the only reliable streaming sentinel. Matches Pitfall 3 mitigation exactly.
  - **How to apply:** `iter_vcf_records` becomes a generator that wraps the read loop in try/except and yields a sentinel tuple `("__truncated__", reason)` on exception or short-byte-count. `process_vcf_file` catches the sentinel, sets `status="failed"` with the prescribed `next_steps`, ROLLBACKs the transaction (Phase 1 D-04 pattern reused).

- **D-06 (INGEST-11 remainder — counter accumulator + Diagnostics surfacing):** A single mutable `Counter` dict threaded through `process_vcf_file`, accumulating: `qual_numeric`, `qual_missing_dot`, `qual_nan_inf_coerced`, `qual_unparseable`, `info_unparseable`, `alt_symbolic`, `alt_breakend`, `alt_complex`. Stored on the `uploads` row under a new column `diagnostics_json TEXT` (nullable, default `'{}'`). Surfaced via `/api/diagnostics` per-upload entry → consumed by Diagnostics tab (UI-06, see D-12).
  - **Why minimal-V1:** A `diagnostics_json` column on `uploads` adds one nullable TEXT column — DuckDB ALTER TABLE is a forward-only schema bump, not a refuse-to-start (Phase 1 PLAT-01 is for DuckDB-version mismatches, not schema_version bumps within the same DuckDB MAJOR.MINOR). Schema_version bumps from `1` to `2`; existing legacy DBs (Phase 1 D-03 seed) ALTER TABLE on startup as part of `initialize_database`.
  - **Schema-bump policy clarification:** Phase 1 PLAT-01 refuses on **DuckDB library** version mismatch (e.g. `1.4` → `1.5`), not on **app schema_version** bumps within the same library version. This is the single intentional schema_version bump in v1 — only because the counter UI consumption is REQ-mandated. If the planner finds a way to surface counters without persistence (e.g. transient in-memory keyed by upload_id, recomputed on Diagnostics fetch), that's also acceptable; persistence is the simpler answer.
  - **How to apply:** ALTER TABLE in `initialize_database` guarded by `schema_version` check; counter dict written to `diagnostics_json` at COMMIT inside the existing long-lived transaction (Plan 01-03 D-04 pattern reused — atomic with variant insert / rollback). `/api/diagnostics` includes `recent_uploads[].diagnostics` in its response shape.

### B. UI polish (UI-06, 07, 08, 09, 10)

- **D-07 (UI-07 + UI-08 — disclaimer + watermark placement):** Both render in the **root layout** of `app/web/src/main.tsx` (not per-view, not in components/) as fixed-position elements. Disclaimer: `position: fixed; bottom: 0; left: 50%; transform: translateX(-50%); padding: 4px 12px; font-size: 11px; color: rgba(255,255,255,0.55); background: rgba(0,0,0,0.45); pointer-events: none; z-index: 1000;`. Watermark: `position: fixed; bottom: 4px; right: 8px; font-size: 10px; color: rgba(255,255,255,0.30); pointer-events: none; z-index: 1000;` with text `"Prometheus"`.
  - **Why root-layout once:** UI-07 and UI-08 say "every view" — fixed-position root render satisfies this with a single render path. The current SPA already declares `DISCLAIMER` constant at `main.tsx:11` but renders it in StatsStrip, not as a persistent overlay; switch the rendering location, keep the constant.
  - **Why pointer-events:none:** The overlays must not steal clicks from underlying UI (the bottom-right corner is currently visually open per scout).
  - **Watermark color:** Subtle per global Prometheus rule (CLAUDE.md user-global). 30% opacity matches "low opacity" intent without breaking dark-theme contrast.

- **D-08 (UI-09 — sample-name masking):** Default-masked. Reveal opt-in via a small "Reveal sample names" link at the top of the sample column / variant detail (wherever sample-keyed values appear). Toggle state lives in **`sessionStorage`** (per-tab, cleared on tab close — the privacy-conservative default for genomic data). No confirmation modal; the link itself is the friction (single-click reveal).
  - **Why sessionStorage not localStorage:** Genomic data is re-identifying (PROJECT.md §Constraints — 30–80 SNPs uniquely identify). A reveal that survives across browser sessions defeats the masking intent if the user closes the tab and a different person opens it. Per-tab is the right granularity.
  - **No confirmation modal:** The user is alone (single-user local app); modal friction is overkill. The visible "(masked)" label + click-to-reveal is sufficient signal.
  - **How to apply:** New `useSampleNameMasking()` hook in `app/web/src/hooks/`. Returns `{ isMasked: bool, toggle: () => void, displayName: (real: string, idx: number) => string }`. `displayName` returns `"Sample {idx+1}"` when `isMasked`, else `real`. Sample names from `info_json._samples` (Phase 5.1 D-01) feed into this hook before render.

- **D-09 (UI-10 — error toast pattern):** Lightweight new `<Toast>` component in `app/web/src/components/ui/Toast.tsx` (matches existing `components/ui/` layout from Phase 5 component extraction). Stack of toasts in top-right; each toast renders `{ what_went_wrong: string, next_steps: string }` with a dismiss button. Failed `useUploadProgress` events publish to a `ToastContext`; consumers (UploadProgress, polling fetch error handlers) push entries with the server's `next_steps` field as the body. **Never** stringify `error.stack` or `error.message` directly into the toast body.
  - **Why new component (not extending an existing one):** No toast pattern exists yet (scout result). Building it small-and-purpose-built beats adopting a third-party toast library which adds a runtime dep with no real benefit at single-user scale.
  - **Server contract:** `/api/uploads/<id>/status` and the SSE error frames already include a `next_steps` field where applicable (Plan 02-02 set the convention). For polling failures with no server response, fall back to `"Lost connection — retrying automatically."` (matches Plan 04-03 D-21 polling-hardening intent).

- **D-10 (UI-06 — Diagnostics tab surfacing):** Extend the existing `DiagnosticsView` in `main.tsx:296`. Add three blocks:
  1. **Build metadata** (PLAT-05 surfacing): consumes `/api/health` `{version, git_sha, started_at, build_id}` — display as a muted-text strip ("HelixArchive 1.0.0 · sha 1a2b3c4 · started 2026-04-25T00:00:00Z").
  2. **Per-upload parser counters** (INGEST-11 remainder): for each entry in `recent_uploads[]`, render the `diagnostics` dict from D-06 as a small key:value table ("3,201 numeric · 12 nan/inf coerced · 4 unparseable · 18 symbolic ALTs").
  3. **Ollama status** is already rendered (`StatsStrip:261`); leave alone.
  - **Why one tab not two:** Splitting into Build/Parser/AI tabs is over-engineering for a single-user dashboard. One scrollable Diagnostics view with sectioned blocks is sufficient and matches PROJECT.md "minimal UI preferred" (Phase 2 prior decision).

- **D-11 (UI-09 + types — TS type updates):** `Diagnostics` type in `app/web/src/types/api.ts` gains `recent_uploads[].diagnostics: Record<string, number> | null`. `UploadStatus` gains `next_steps?: string`. Variant type gains `_alt_class?: string` and `_samples?: Record<string, string>[]` (read-through from `info_json`). All hand-maintained per CLAUDE.md "no pydantic / TS hand-maintained" rule.

### C. Platform hygiene (PLAT-06, 07, 10)

- **D-12 (PLAT-06 — zero-print enforcement):** Source-grep test in `tests/test_architectural_invariants.py` (extends the existing file — same pattern as `test_ai_does_not_import_database`). Walks `app/core/*.py` and `app/api/*.py`, asserts `re.search(r"^\s*print\(", line, re.MULTILINE)` matches zero lines per file. **`main.py`** is NOT in the walked set — its single `print(str(exc), file=sys.stderr)` for the refuse-to-start path is the documented exception (CLAUDE.md §Conventions; Plan 01-04 deliberate-print decision).
  - **Why pathlib + grep, not AST walk:** Plan 03-01 D-10 set the precedent — pathlib + substring is the convention for source-level invariant tests in this codebase. AST walk is over-engineering for a 4-file lint.
  - **How to apply:** Re-use the `_REPO_ROOT` / `_AI_MODULE` pattern from existing test; add `_BACKEND_SOURCES = list((_REPO_ROOT / "app").rglob("*.py"))` minus `__init__.py` and `__pycache__`. Loop and assert.

- **D-13 (PLAT-07 — port-collision message):** Catch `OSError(errno=EADDRINUSE)` raised by uvicorn at startup. In `main.py`, wrap `uvicorn.run(...)` in try/except, on collision print `"Port 3003 already in use — set PORT=… or stop the other process."` to stderr and `sys.exit(1)`. **PORT env-var read:** `int(os.environ.get("PORT", "3003"))`, falls through to default if unset/invalid (existing convention from `_env_int` Plan 01-02 D-12).
  - **Why catch-OSError, not pre-bind probe:** Pre-bind probe is racy (TOCTOU between probe and bind). `EADDRINUSE` from uvicorn is the authoritative signal. Single try/except is simpler and correct.
  - **PLAT-06 print() exemption:** Same documented exception as Plan 01-04 — startup-failure messaging via stderr-print is the only sane way for the message to land above uvicorn's auto-traceback, OR uvicorn is never reached because the bind fails. Update the existing CLAUDE.md / CONVENTIONS.md exception list to cite this second deliberate print.

- **D-14 (PLAT-10 — `_safe_relative` unification):** Extract `_safe_relative(path: str | Path) -> str` into a new `app/core/paths.py` (one helper module — keeps the import surface clean). Both `app/core/jobs.py:22` and `app/core/vcf_parser.py:59` import from `paths.py`; the duplicate definitions are deleted. Audit every `logger.*` and `raise *Exception` call in `app/core/` and `app/api/` for absolute filesystem paths and route them through `_safe_relative`.
  - **Why new module not utils.py:** No `utils.py` exists in `app/core/`; introducing it as a junk-drawer is a worse precedent than a single-purpose `paths.py`.
  - **How to apply:** Audit pass: `grep -rn "Path\|str(.*path" app/core/ app/api/` for log/error candidates. The known callsites (jobs.py:22, vcf_parser.py:59) are the seed; expand to `database.py`, `ai.py`, `routes.py`, `events.py`, `upload.py` as needed. API error bodies routed through FastAPI HTTPException `detail=` strings get the same treatment.
  - **Closes Plan 02-01 Pitfall 10** ("`_safe_relative` is duplicated into `jobs.py` rather than imported from `vcf_parser.py` — Phase 6 PLAT-10 will unify"). Audit-trail confirmation.

### D. Architectural lint + deps (SAFE-01, SAFE-03, DELV-02, DELV-04)

- **D-15 (SAFE-01 — egress lint):** New test `tests/test_egress_invariants.py`. Source-grep walks `app/core/*.py` and `app/api/*.py`, asserts `import requests`, `from requests`, `import urllib.request`, `from urllib.request`, `httpx.Client(`, `httpx.Client.` (the **sync** httpx client) match zero lines per file **except `app/core/ai.py`**.
  - **`httpx.AsyncClient` exemption:** LiteLLM uses `httpx.AsyncClient` internally; explicit imports in our code don't currently exist (verified via scout: `grep "import httpx"` matches one line in `ai.py:204` for fallback). The lint asserts the **sync** `httpx.Client` is absent — `httpx.AsyncClient` is permitted in `ai.py` only.
  - **Lazy imports:** The `import httpx` inside `ai.py:204` is inside a function body — the lint must permit this (substring match on `import httpx` would catch top-level only when the assertion is `re.search(r"^(import|from) httpx", line, re.MULTILINE)`). Use that anchored regex for the egress lint.
  - **Why pathlib + regex:** Same precedent as D-12 / Plan 03-01 D-10.

- **D-16 (SAFE-03 — telemetry banlist):** Same `tests/test_egress_invariants.py` file gets a second test. Reads `requirements.txt` and `app/web/package.json` as text, asserts none of the following substrings appear: `sentry-sdk`, `opentelemetry`, `posthog`, `mixpanel`, `analytics-python`, `segment-analytics`, `amplitude`, `google-analytics`, `gtag`, `@sentry/`, `@datadog/`, `@vercel/analytics`. Banlist is hardcoded in the test; if a new SDK ever becomes a banlist concern, a new line is added.
  - **Why hardcoded list:** Allowlist of known-safe SDKs would be massive and change frequently; banlist of known-bad SDKs is short and rarely changes. Same logic as how the project already chose not to maintain an allowlist of acceptable LLM models in CONVENTIONS.md.

- **D-17 (DELV-02 — requirements.txt pins):** Rewrite `requirements.txt` to exactly match REQUIREMENTS.md DELV-02 spec:
  ```
  fastapi>=0.115,<1.0
  uvicorn[standard]>=0.30,<1.0
  duckdb>=1.4,<2
  litellm>=1.80,<2
  httpx>=0.27,<1.0
  python-multipart>=0.0.9
  sse-starlette>=2,<4
  ```
  - **`pysam` / `vcfpy` not added:** Per REQUIREMENTS.md OOS table and PROJECT.md key decision — hand-rolled parser path is locked. Lint test in D-16 already de-facto covers this since neither would be in the banlist; a separate explicit absence-test is overkill.
  - **Sse-starlette pin:** Already at `>=2,<4` from Plan 04-01; preserved verbatim.
  - **STATE.md flip:** PROJECT.md key decision "Hand-rolled VCF parser retained — Status: ⚠️ Revisit" flips to "Decided — hand-rolled hardened" as part of this phase's doc commit (per ROADMAP.md plan-note).

- **D-18 (DELV-04 — class-variance-authority removal):** Delete from `app/web/package.json` `dependencies`. Run `npm install` to regenerate `package-lock.json`. **No imports exist** (verified via scout: `grep "class-variance-authority\|cva\|VariantProps" app/web/src/` matches zero lines), so removal is a one-line dep change with no source impact.
  - **Why now:** The CONCERNS.md M7 entry has been open since the rebuild started; closing it here keeps the deps surface honest for DELV-01 verification.

### E. Run-book (DELV-01, DELV-05)

- **D-19 (DELV-01 — clean-checkout verification):** New shell script `scripts/verify-clean-install.sh` (or alternative: a `make verify-install` target appended to the existing Makefile from Phase 5). Steps:
  1. `python3 -m venv .venv` (target a temp directory in CI; in dev, scripted but optional).
  2. `.venv/bin/pip install -r requirements.txt`.
  3. `cd app/web && npm install && npm run build && cd ../..`.
  4. `.venv/bin/python main.py` → background, then `curl -fsS http://127.0.0.1:3003/api/health` → assert HTTP 200 + JSON has 6 fields → kill server.
  5. Exit non-zero on any step failure.
  - **Why a script not just doc:** Manual verification rots; scripted verification is the single source of truth. The Phase 5 Makefile already establishes the single-command pattern.
  - **Compiler toolchain assertion:** The pip install step must succeed without invoking `gcc` / `clang` / `make` for any wheel. If a future dep tries to compile (a `pysam` regression sneaks in), this step fails the test. Verification: `grep -i "compil\|gcc\|clang\|build_meta" $(.venv/bin/pip install -r requirements.txt 2>&1)` in CI mode. **Optional, not required for V1** — the absence of failing wheels in actual install output is the proof.

- **D-20 (DELV-05 — README run-book):** Update README.md with verbatim run-book matching DELV-01 + DELV-05 success criteria:
  ```
  1. python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
  2. cd app/web && npm install && npm run build && cd ../..
  3. .venv/bin/python main.py
  4. Open http://127.0.0.1:3003
  5. Click Upload → select examples/sample.vcf → wait for "completed"
  6. Click any Finding Card → click "Explain" → wait for the local-LLM summary
  7. Click the Diagnostics tab → confirm parser counters and build metadata render
  ```
  - **Manual UAT step:** A `/gsd-verify-work 6` checkpoint after this plan lands → user runs the run-book end-to-end on their actual machine (not a CI environment) and confirms each step works. This is the DELV-05 closure signal.
  - **`examples/sample.vcf` existence:** Verified via scout (already present). If absent, planner adds a small synthetic VCF as part of this phase.

### Plan structure (planner discretion — recommended layout)

- **D-21:** ROADMAP target is 3 plans. Recommend **3 atomic plans** structured by domain layer:
  - **Plan 06-01 — Truth Layer hardening** (D-01 through D-06): symbolic ALT classification + breakend + INFO header registry + flag-only INFO + truncated-gzip + counter accumulator + diagnostics column. Single plan; DAL changes (counter persistence) and parser changes are tightly coupled and benefit from a single transaction-level review.
  - **Plan 06-02 — UI polish** (D-07 through D-11): disclaimer + watermark + sample masking + error toast + Diagnostics surfacing + TS type updates. Single plan; all five UI REQs touch `main.tsx` and `components/ui/`.
  - **Plan 06-03 — Platform hygiene + deps + run-book** (D-12 through D-20): zero-print lint + port-collision + path rewrite + egress lint + telemetry banlist + requirements pins + cva removal + clean-install script + README run-book. Single plan; all are cross-cutting hygiene with no internal dependencies — parallelizable at the task level within the plan.
  - **Why three not four (one per area-cluster):** Splitting platform hygiene from architectural-lint is a false separation — they're both source-grep tests landing in the same `tests/test_*_invariants.py` files. Splitting deps from run-book is also artificial — the run-book proves the deps work. Three plans is the natural granularity.
  - **Plan ordering inside the phase:** 06-01 → 06-02 → 06-03 sequential is recommended (counter persistence in 06-01 must precede UI surfacing in 06-02; UI must be in place for the run-book in 06-03 to verify the Diagnostics-tab step). Parallelization at the **task** level inside each plan is allowed per `config.json:parallelization.task_level=false` (currently false; planner can flip if needed for task-level parallelism within a wave).
  - **Alternative the planner may consider:** Split 06-03 into 06-03a (lint + deps) + 06-03b (run-book) if the lint coverage proves heavy enough to deserve isolated review. Either is valid.

### Claude's Discretion

All D-01 through D-21 above were selected by Claude under `--auto`. Downstream planner has authority to:
- Reverse D-06 schema_version bump → counter-as-transient-memory if planner-time research finds the ALTER TABLE adds friction (e.g. running tests build a fresh DB on every test, surfacing migration order issues). Transient-memory counter recomputed on-demand from `info_json` aggregations is the fallback.
- Replace D-09 in-house Toast with a tiny library (e.g. `react-hot-toast` is ~3 KB gz) IF the planner finds the in-house version costs >100 LoC. The dep budget is not zero, just very tight.
- Reorganize D-21 into 4 or 2 plans if dependency analysis shows otherwise.
- Adjust the exact reserved key names (`_alt_class` / `_alt_span` / `_samples` / `_format`) if there's an existing convention in `info_json` we missed (Phase 5.1 D-01 used `_format` / `_samples` — this phase extends with `_alt_class` / `_alt_span` to match).
- Decide between `scripts/verify-clean-install.sh` and `make verify-install` for D-19 (both work; pick by team preference).

Downstream planner should NOT:
- Add gene-symbol search (V2-Q-01 deferred; PROJECT.md key decision).
- Change the AI ↔ Truth-Layer architectural invariant (`ai.py` does not import `database.py`).
- Bump `schema_meta.duckdb_version_at_create` or trigger a refuse-to-start migration (Phase 1 D-01 is for DuckDB-library-version mismatch only; D-06 schema_version bump within the same library version does NOT trigger refuse-to-start by design).
- Adopt `pysam` / `vcfpy` (REQUIREMENTS.md OOS table; PROJECT.md key decision).
- Add Pydantic response models (REQUIREMENTS.md OOS table).
- Persist LLM explanations (V2-AI-01 deferred; preserves Explanation-Layer-never-writes invariant).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements + roadmap
- `.planning/REQUIREMENTS.md` §Ingest — INGEST-06, INGEST-07 (remainder: typed-INFO surfacing), INGEST-08, INGEST-09, INGEST-10, INGEST-11 (remainder: counter + Diagnostics).
- `.planning/REQUIREMENTS.md` §UI — UI-06, UI-07, UI-08, UI-09, UI-10.
- `.planning/REQUIREMENTS.md` §Platform — PLAT-06, PLAT-07, PLAT-10 (PLAT-05 endpoint shape Phase 5.1; surfacing here only).
- `.planning/REQUIREMENTS.md` §Safety — SAFE-01, SAFE-03.
- `.planning/REQUIREMENTS.md` §Delivery — DELV-01, DELV-02, DELV-04, DELV-05.
- `.planning/REQUIREMENTS.md` §Out of Scope — non-goals to enforce (no pysam, no Pydantic, no telemetry, no gene search, no persisted explanations).
- `.planning/ROADMAP.md` §Phase 6 — goal, dependencies, 5 success criteria, plan-target note.
- `.planning/PROJECT.md` §Constraints + §Key Decisions — hand-rolled parser, no egress, sample-name re-identifiability, minimal UI.

### Research synthesis
- `.planning/research/SUMMARY.md` §Implications — phase ordering rationale, scope-parity-last principle.
- `.planning/research/PITFALLS.md` Pitfall 1 (symbolic ALT) — D-01 / D-02 verbatim mitigation.
- `.planning/research/PITFALLS.md` Pitfall 3 (gzip truncation) — D-05 verbatim mitigation.
- `.planning/research/PITFALLS.md` Pitfall 4 (QUAL semantics) — D-06 counter taxonomy.
- `.planning/research/STACK.md` — pinned version policy (FastAPI / DuckDB / LiteLLM / httpx upper bounds for D-17).
- `.planning/research/ARCHITECTURE.md` — single-process / clean-install constraints (D-19 compiler-toolchain absence).

### Codebase intel
- `.planning/codebase/CONCERNS.md` M3 (silently dropped record types — D-01 closes), M7 (CVA installed-but-unused — D-18 closes), M8 (Prometheus watermark missing — D-07 closes), L1 (docstrings — out of scope), L2 (health metadata — closed Phase 5.1; surfacing D-10), L3 (parse_qual silent NULL — closed Phase 5.1 + D-06 counter), L6 (no logging — D-12 enforces).
- `.planning/codebase/CONVENTIONS.md` — `logger = logging.getLogger(__name__)`, no decorative docstrings, PEP 604 types, `## Safety documentation`. D-12 lint enforces.
- `.planning/codebase/ARCHITECTURE.md` — Truth Layer / Explanation Layer boundary; D-15 egress lint protects.
- `.planning/codebase/STRUCTURE.md` — file-per-subject test convention (D-15/D-16 follow).
- `.planning/codebase/TESTING.md` — pytest organization for D-15/D-16 placement.

### Phase continuity (decision context)
- `.planning/phases/01-truth-layer-correctness/01-CONTEXT.md` D-01 / D-02 — refuse-to-start migration policy (D-06 clarifies it does NOT trigger on schema_version bumps within same DuckDB library version). D-04 transactional-ingest pattern (D-06 reuses for counter persistence).
- `.planning/phases/02-background-job-primitive/02-CONTEXT.md` Pitfall 10 (`_safe_relative` duplication; D-14 unifies). Job-Manager `next_steps` field convention (D-09 consumes).
- `.planning/phases/03-explanation-layer-hardening/03-CONTEXT.md` D-08 (5-key explain_variant return shape; D-09 toast does NOT extend this — separate concern).
- `.planning/phases/04-real-time-ux/04-CONTEXT.md` SSE error-frame contract (D-09 polling-failure path).
- `.planning/phases/05-pluggable-annotator-registry-test-suite/05-CONTEXT.md` D-07 (ESCALATE pattern; not used here — Phase 6 is finishing work, not bug-discovery).
- `.planning/phases/05.1-escalate-bug-closure/05.1-CONTEXT.md` D-01 (info_json fold pattern; D-01 + D-06 reuse), D-04 (math.isfinite QUAL coercion; D-06 counter taxonomy reuses), D-05/D-06/D-07 (build_info constants; D-10 surfaces).
- `.planning/STATE.md` Decisions list — exhaustive prior-decision archive; consult before reversing any D-NN here.

### Production code (touch surface)
- `app/core/vcf_parser.py:160-228` — `iter_vcf_records` + `parse_vcf_line` + `parse_qual` (D-01 / D-02 / D-03 / D-04 / D-05 / D-06).
- `app/core/database.py:55-80` — `variants` + `uploads` table DDL (D-06 ALTER TABLE for `diagnostics_json` column; `schema_version` bump from 1 → 2).
- `app/core/database.py:_row_to_params` — `info_json` injection of `_alt_class` / `_alt_span` per D-01/D-02; counter persistence at COMMIT per D-06.
- `app/core/jobs.py:22, 113` — `_safe_relative` duplicate (D-14 deletes; imports from new `app/core/paths.py`).
- `app/core/vcf_parser.py:59` — `_safe_relative` duplicate (D-14 deletes; imports from new `app/core/paths.py`).
- `app/api/routes.py:128` — `/api/diagnostics` endpoint (D-06 surfacing — `recent_uploads[].diagnostics`).
- `app/api/routes.py:30-32` — `health()` endpoint (D-10 surfacing source — already returning 6 fields per Phase 5.1).
- `main.py:67-79` — lifespan + uvicorn.run (D-13 port-collision wrap).
- `app/web/src/main.tsx:11` — DISCLAIMER constant (D-07 relocates rendering to root layout).
- `app/web/src/main.tsx:296-340` — DiagnosticsView (D-10 extends with build metadata + parser counters).
- `app/web/src/types/api.ts` — Diagnostics + UploadStatus + Variant types (D-11 updates).
- `app/web/src/components/ui/` — target dir for new `Toast.tsx` (D-09).
- `app/web/src/hooks/` — target dir for new `useSampleNameMasking.ts` (D-08).
- `app/web/package.json:11` — `class-variance-authority` line to delete (D-18).
- `requirements.txt` — full rewrite per D-17 spec.
- `tests/test_architectural_invariants.py` — extend with D-12 zero-print test.
- `tests/test_egress_invariants.py` — new file for D-15 + D-16.
- `README.md` — D-20 run-book update.
- New file: `app/core/paths.py` — D-14 unified `_safe_relative`.
- New file: `scripts/verify-clean-install.sh` OR `Makefile:verify-install` — D-19.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- **`info_json` JSON column** (`app/core/database.py:72`): host for `_alt_class` / `_alt_span` per D-01/D-02 (Phase 5.1 D-01 already established the reserved-key fold pattern with `_format` / `_samples`).
- **`math.isfinite()`** in `parse_qual` (Phase 5.1 D-04): D-03 typed-INFO Float coercion reuses this filter.
- **`_safe_relative` helpers** (`app/core/jobs.py:22`, `app/core/vcf_parser.py:59`): D-14 unifies — already-tested logic, just relocated.
- **`tests/test_architectural_invariants.py`** (Phase 3): pathlib + substring grep convention; D-12 / D-15 extend.
- **`logger = logging.getLogger(__name__)` already in 7/9 modules** (verified via scout). D-12 lint enforces the remaining 2 (none missing — re-verified `app/core/config.py:42` uses inline getLogger; trivial cleanup).
- **`DiagnosticsView`** (`app/web/src/main.tsx:296`): extends naturally for D-10; existing rendering scaffold in place.
- **`StatsStrip`** (`app/web/src/main.tsx`): existing rendering pattern; D-07 disclaimer relocates from here to root layout but constant stays.
- **`useUploadProgress` SSE hook** (Plan 04-01): error-event surface that D-09 ToastContext consumes.
- **`/api/diagnostics`** endpoint (already exists; routes.py:128): D-06 extends response shape backward-compatibly.
- **`tests/test_routes_api.py`** (Phase 5 + 5.1): TestClient + mocking convention for D-15 / D-16 lint tests.
- **`Makefile`** (Phase 5 D-11): single-target convention; D-19 adds `verify-install` target alongside existing `test`.

### Established Patterns
- **Phase 5.1 reserved-key fold-into-info_json** (D-01 there): D-01 / D-02 here extend with `_alt_class` / `_alt_span`. **Do NOT bump schema for these.**
- **Phase 5.1 build_info module** (D-05/D-06 there): D-10 surfacing reuses constants verbatim.
- **Phase 1 transactional ingest** (D-04 there): D-06 counter persistence rides inside the same transaction (atomic with variant insert / rollback).
- **Phase 1 refuse-to-start on DuckDB-library mismatch** (D-01 there): explicitly NOT triggered by D-06 schema_version bump within the same DuckDB MAJOR.MINOR — clarified above.
- **Phase 4 SSE error-frame** (Plan 04-01): D-09 toast consumes the `error` named event.
- **No pydantic, plain dict + hand-maintained TS types** (CLAUDE.md): D-11 follows.
- **No print except documented exception** (CLAUDE.md): D-12 enforces; D-13 adds the second documented exception.
- **No egress except `app/core/ai.py` → localhost:11434** (CLAUDE.md): D-15 enforces.
- **Subprocess for one-shot startup probes** (Plan 02-02 verify, Plan 05.1-03 git-sha): not relevant to Phase 6 (no new subprocess calls planned).

### Integration Points
- `app/core/vcf_parser.py` — three functions changed (`iter_vcf_records`, `parse_vcf_line`, `parse_qual`); one new helper (`parse_info_header`); behavior matrix grows from "header-discard, line-only" to "header-capture, line-with-types, eof-aware".
- `app/core/database.py` — DDL ALTER + `_row_to_params` injection; counter persistence at COMMIT.
- `app/core/paths.py` — new module; 1 helper, 0 deps beyond stdlib pathlib + `app.core.config.DATA_DIR`.
- `app/core/jobs.py` + `app/core/vcf_parser.py` — `_safe_relative` deletions, import from `paths.py`.
- `app/api/routes.py` — `/api/diagnostics` response shape extension; no signature change.
- `main.py` — port-collision wrap on `uvicorn.run`.
- `app/web/src/main.tsx` — root-layout overlays (disclaimer + watermark) + DiagnosticsView extension.
- `app/web/src/components/ui/Toast.tsx` — new component.
- `app/web/src/hooks/useSampleNameMasking.ts` — new hook.
- `app/web/src/types/api.ts` — type extensions.
- `tests/test_architectural_invariants.py` — extended with D-12.
- `tests/test_egress_invariants.py` — new file with D-15 + D-16.
- `requirements.txt` — full rewrite.
- `app/web/package.json` — one dep removal.
- `README.md` — run-book update.

### What does NOT change
- DuckDB library version (PLAT-01 refuse-to-start contract intact).
- AI / Truth Layer architectural boundary (`ai.py` does not import `database.py` — D-15 reinforces).
- Job Manager / SSE infrastructure (Phases 2 + 4 land verbatim).
- Annotator registry (Phase 5 D-01 / D-04 — `vcf_parser.py:61` keeps direct `DefaultAnnotator()` until a future migration).
- Test runner / `Makefile:test` target (Phase 5 D-11; only adds `verify-install` per D-19).
- LLM payload shape / system prompt (Phase 3 lockdown intact).

</code_context>

<specifics>
## Specific Ideas

- **Synthetic test VCFs for D-01/D-02:** A 5-line VCF inline fixture covering: SNV (`A→T`), indel (`AT→A`), symbolic DEL (`<DEL>` with `INFO=END=2000`), breakend (`G[chr2:321682[`), multi-allelic (`A→T,<DEL>`). Each row asserts the expected `_alt_class` and (for symbolic) `_alt_span`. Lives in `tests/test_parser_edge_cases.py` (Phase 5 location).
- **Truncated-gzip fixture (D-05):** Phase 5 D-fixture pattern — `pytest.fixture(tmp_path)` creates a real `.vcf.gz` then `with open(p, "r+b") as f: f.truncate(size // 2)` to simulate. Asserts upload status `failed` + `next_steps == "File appears truncated. Re-download and retry."`.
- **Diagnostics counter test (D-06):** Ingest a VCF with a known mix of `QUAL=numeric`, `QUAL=.`, `QUAL=nan`, `QUAL=garbage`. Assert `uploads.diagnostics_json` after COMMIT has the exact counter values matching the input distribution.
- **Watermark "Prometheus" font:** Match the global Prometheus rule (CLAUDE.md user-global) — small, low-opacity, fixed bottom-right. No specific font; inherits from the SPA's body font (already a system stack per Vite/Tailwind defaults). Clay-color or near-white at 30% opacity reads correctly on both the light and dark variants of the existing Tailwind theme.
- **Sample-name reveal UX (D-08):** The link reads `"Reveal sample names"` (clearer than icon-only). When revealed: `"Hide sample names"`. Tooltip on hover: `"Genomic data is re-identifying. Hide before sharing your screen."` — single behavioral nudge, no modal.
- **Error-toast copy (D-09):** Toasts auto-dismiss after 8 seconds OR on click. Manual dismiss button in top-right of each toast (X icon from lucide-react, already a dep). No animation library — fade-in via Tailwind `animate-in fade-in duration-200` (tailwindcss-animate is already a dep).
- **README run-book step ordering (D-20):** `npm install` precedes `npm run build` (npm needs deps to build); `pip install` precedes `python main.py` (Python needs deps to run). Order is enforced by causality, not stylistic preference.
- **PROJECT.md key-decision flip:** As part of the doc commit (D-17), the "Hand-rolled VCF parser retained" key decision in PROJECT.md flips from "⚠️ Revisit" to "Decided — hand-rolled hardened" to close the audit-trail loop. Single-line edit.
- **`/api/diagnostics` backward compat:** New `recent_uploads[].diagnostics` field is **additive** — existing TS consumers that don't read it still parse cleanly. CLAUDE.md "no pydantic, plain dict" rule means there's no schema-validation gate to fail.

</specifics>

<deferred>
## Deferred Ideas

- **Gene-symbol search (V2-Q-01):** PROJECT.md key decision + ROADMAP §Phase 6 research flag — explicitly out of scope for this milestone.
- **Persistent LLM explanations (V2-AI-01):** Phase 3 architectural invariant ("Explanation Layer never writes") preserved.
- **In-UI Ollama model picker (V2-AI-03):** Single-model assumption locked for v1.
- **CSV export (V2-Q-02), upload comparison (V2-Q-03), bundled ClinVar/dbSNP (V2-ANN-01/02):** Deferred to v1.1/v2.
- **First-launch research-only modal (V2-OPS-02):** Out of scope; the persistent disclaimer (D-07) provides equivalent friction without modal interruption.
- **"Delete all data" destructive action (V2-OPS-01):** Out of scope; user can delete the DB file directly per the README.
- **Coverage reporting (`pytest-cov` / `vitest` `--coverage`):** Not REQ-mandated; defer to operational polish or v2.
- **CI / GitHub Actions integration:** Single-machine delivery target — CI is not a v1 requirement.
- **Pydantic response models + OpenAPI→TS codegen:** REQUIREMENTS.md OOS — drift is not painful enough yet to justify the 30-file refactor.
- **Span-driven density rendering for symbolic ALTs:** D-02 stores `_alt_span` but doesn't surface it in the UI density map. Future enhancement when SV-heavy VCF use cases land.
- **Multi-tab sample-name reveal sync:** D-08 uses sessionStorage (per-tab) deliberately. If users open multiple tabs and want sync, future work via BroadcastChannel API.
- **`importlib.metadata.version("helixarchive")`** (replacing hardcoded `__version__`): Requires `pyproject.toml` / `setup.py`. Project ships as bare `python main.py`, not as an installable package — defer until packaging changes.
- **`gh-actions`-style automated DELV-05 runner:** D-19 provides scripted clean-install verification; full E2E (including UI click-paths) requires Playwright (REQUIREMENTS.md OOS) or manual UAT (D-20).
- **AST-walk source lints:** D-12 / D-15 / D-16 use pathlib + regex per project precedent. AST is correct but over-engineered for the surface area.
- **Schema-version migration tooling:** Beyond the single forward-only ALTER TABLE in D-06, no migration framework. Project lifetime is single-user single-machine; out-of-band manual schema fixes (export → migrate → import) are acceptable.

</deferred>

---

*Phase: 06-scope-parity-closure*
*Context gathered: 2026-04-25*
*Auto-mode: every gray area resolved with the recommended minimal-V1 default; user can edit this file before `/gsd-plan-phase 6`*
