# Feature Research

**Domain:** Local-first VCF research dashboard for hobbyists / self-researchers
**Researched:** 2026-04-23
**Confidence:** HIGH (scope doc is authoritative; ecosystem context from SCI-VCF, VCFshiny, BrowseVCF, VGC, IGV, Promethease corroborates category expectations)

> **Reading key for "As-Built" column:**
> ✓ already built · △ partial / buggy · ✗ missing

---

## Feature Landscape

### 1. VCF Ingest UX

#### Table Stakes

| Feature | Why Expected | Complexity | As-Built | Notes |
|---------|--------------|------------|----------|-------|
| File picker accepting `.vcf` and `.vcf.gz` | Hobbyists download compressed VCFs from 23andMe / Nebula / DNA Land; rejecting `.vcf.gz` is a showstopper | LOW | ✓ | `iter_vcf_records` uses `gzip.open` for `.vcf.gz` (`vcf_parser.py:76-93`). Extension validated in `routes.upload_vcf`. |
| Drag-and-drop upload zone | Every modern upload UI supports it; a bare `<input type=file>` feels dated | LOW | ✗ | React component renders a standard file input; no drop zone, no drag hover state. |
| Streaming ingest (no full-file memory load) | 30X WGS VCFs are multi-GB gzipped; loading into RAM = browser tab crash or OOM | MEDIUM | ✓ | Line-by-line streaming generator into batched DuckDB inserts. |
| Live progress indicator (records processed, % done) | Ingest can take minutes; silence looks like a hang | MEDIUM | △ | Upload rows have `processed_count` counters and the UI polls every 3s, but there's no total-estimate — bar fills by absolute count. Acceptable but unsatisfying. |
| Graceful error messages with "what went wrong" and "next steps" | Hobbyists don't read stack traces; mandated by scope §3.C.3 | MEDIUM | △ | `update_upload_status` stores `error_message` + `next_steps` and the Diagnostics tab surfaces them. BUT: on server crash mid-ingest, rows stay in `processing` forever with no reconciliation (CONCERNS M6). |
| Explicit upload size limit with a clear rejection | A mis-click on a 50 GB BAM file should not silently fill the disk | LOW | ✗ | No size check; `shutil.copyfileobj` is unbounded (CONCERNS H3). Needs 413 + `.vcf.gz` hint. |
| Document the supported VCF subset in the UI | Avoid confusion when a structural-variant VCF silently loses data | LOW | ✗ | Parser silently drops multi-sample FORMAT cols and stores symbolic ALTs verbatim (CONCERNS M3). No UI note. |

#### Differentiators

| Feature | Value Proposition | Complexity | As-Built | Notes |
|---------|-------------------|------------|----------|-------|
| Transactional ingest — partial ingest rolls back on error | Users who retry after a parse failure aren't polluted with duplicate rows. Huge trust signal. | MEDIUM | ✗ | Inserts are committed in 1000-row batches; failure mid-stream leaves orphans (CONCERNS H2). |
| Background ingest with immediate response | UI stays responsive; user can browse already-ingested variants while more land | MEDIUM | ✓ | FastAPI `BackgroundTasks` pattern. Enough for single-user local tool; not a worker queue. |
| Automatic cleanup of raw upload file post-ingest | Don't double-store 5 GB of VCF (once on disk, once in DuckDB) | LOW | ✗ | Uploads directory grows forever (CONCERNS M2). |
| Startup reconciliation of stale `queued`/`processing` jobs | Survives Ctrl-C'd previous sessions gracefully | LOW | ✗ | No reconciliation on startup (CONCERNS M6). |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| BCF (binary VCF) ingest | "Why not both?" — some pipelines emit BCF | Requires `pysam`/`bcftools`, breaks pure-pip install target for hobbyists (scope Constraints) | Document: convert with `bcftools view > file.vcf.gz` upstream. Explicit error on `.bcf` extension. |
| Cloud upload / "sync your genome" | Feels modern; enables cross-device | Violates local-only safety constraint hard-coded in scope §6 | Local-only, document-as-feature. "Your genome never leaves this machine." |
| In-browser VCF parsing (WASM pysam) | "No server needed!" | Conflicts with the single-process FastAPI delivery target; would fork the architecture | Keep parse on the server; the browser is just a view. |
| URL-based VCF ingestion ("paste a URL") | Convenience for remote samples | Requires outbound HTTP — violates local-only egress constraint | Download-then-upload. Unambiguous. |

---

### 2. Variant Querying + Display

#### Table Stakes

| Feature | Why Expected | Complexity | As-Built | Notes |
|---------|--------------|------------|----------|-------|
| Sort by genomic position (CHROM, POS) | The canonical ordering; every VCF tool defaults to it | LOW | △ | Default sort is `is_high_impact DESC, qual DESC NULLS LAST, chrom, pos` — prioritizes "interesting" over "canonical." Good default, but no toggle. |
| Filter by chromosome | Hobbyists wonder "what's on my MYH7?" | LOW | △ | Density map has chromosome buckets, but the variant list itself has no chromosome filter param on `/api/variants`. |
| Pagination / virtual scroll | A single 30X WGS VCF has 4M+ rows | MEDIUM | △ | `limit` capped at 500 with `offset` supported on backend; UI only requests top 80 and doesn't paginate (`main.tsx`). |
| High-impact flag visible on each row | Core value prop: "what should I look at first?" | LOW | ✓ | `is_high_impact` column surfaces a pill/badge on Finding Cards. `DefaultAnnotator` logic in `annotators.py:41-58`. |
| QUAL + FILTER column exposure | Users learn to distrust low-QUAL calls; FILTER=PASS is the sanity check | LOW | ✓ | Both stored in `variants` table and rendered on cards. |
| Per-variant detail view (REF, ALT, QUAL, FILTER, INFO) | The whole point is "show me what's in my VCF" | LOW | △ | Finding Card shows key fields; full INFO dict is stored as JSON but not fully expanded in UI. |
| "High impact only" toggle | Tames the firehose — most users only want the interesting rows | LOW | ✓ | `high_impact_only` query param wired through API + UI. |

#### Differentiators

| Feature | Value Proposition | Complexity | As-Built | Notes |
|---------|-------------------|------------|----------|-------|
| Free-text search (gene symbol, rsID) | Matches how hobbyists think: "search for BRCA1" | LOW | ✗ | Not implemented; would be a single LIKE on the `gene` column. Very high value per effort. |
| Filter by impact class (HIGH/MODERATE/LOW/MODIFIER) | Mirrors VEP/snpEff conventions users will encounter elsewhere | MEDIUM | ✗ | Current `is_high_impact` is a boolean; a 4-level classification would be a nice upgrade. |
| Click variant row → filter density map | Connects the viz to the data; feels integrated | MEDIUM | ✗ | Currently the density map and the card grid are decoupled views. |
| Click density band → filter variant list to that chromosome/region | Inverse of above; makes the map feel interactive not decorative | MEDIUM | ✗ | Map is render-only today. |
| Indexed lookup by `variant_id` | Foundational — every per-variant action (explain, detail, copy link) needs it | LOW | ✗ | Critical bug: explain does an O(500) scan (CONCERNS H1). Fix is a one-line `WHERE variant_id = ?` DAL helper. |
| Keyboard nav (j/k row navigation, `/` search) | Power-user polish, cheap to add with React key handlers | LOW | ✗ | Nice-to-have; ignore for v1. |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Ranking variants by "clinical significance" without annotation source | Sounds useful; looks like diagnosis | Requires ClinVar/SNPedia — out-of-scope per PROJECT.md; without source attribution it IS de-facto clinical advice | Rank by deterministic VCF signals (QUAL, FILTER, HIGH_IMPACT flag). Document the rules. |
| Polygenic risk scores | Every commodity-genomics tool advertises this | Requires population reference data + trait models; firmly clinical-adjacent; violates safety scope | Refuse; document as anti-feature. |
| Disease-risk percentile bar per variant | Feels like a 23andMe report | Converts "observation" into "prediction" — violates research-only framing | Show the raw evidence (QUAL, FILTER, INFO); let the LLM explanation (with disclaimer) do contextualization. |
| "Is this variant pathogenic?" Y/N column | Users ask for it; it's the question they actually have | No source can answer this without ClinVar + human curation; the column would be a lie | Hard refuse in UI copy. "We surface what's in your VCF; interpretation is research-only." |

---

### 3. Visualization (Symbolic DNA Map)

#### Table Stakes

| Feature | Why Expected | Complexity | As-Built | Notes |
|---------|--------------|------------|----------|-------|
| Per-chromosome variant density visualization | Mandated by scope §3.C.1 — the "centerpiece" | HIGH | ✓ | `SymbolicDnaMap` SVG component in `main.tsx:221-262`. |
| Symbolic / non-literal rendering (NOT anatomical ideograms) | Scope explicitly forbids real chromosome rendering to reinforce non-clinical framing | MEDIUM | ✓ | Preserved. Important to keep this way. |
| Legend / scale indicator | Without one, users don't know if a dark band means 10 variants or 10,000 | LOW | △ | Current density bands have visual weight but no explicit legend. |
| Responsive rendering | Dashboard is a web app; must survive window resize | LOW | ✓ | SVG-based, scales with viewport. |
| Cached density aggregation | Poll every 3s × full-genome GROUP BY = thrash on medium DBs | MEDIUM | ✗ | `variant_density` re-aggregates every call (CONCERNS M4). Materialize into a summary table on ingest completion. |

#### Differentiators

| Feature | Value Proposition | Complexity | As-Built | Notes |
|---------|-------------------|------------|----------|-------|
| Click-to-filter (chromosome band → variant list) | Makes the viz productive, not decorative | MEDIUM | ✗ | Highest-leverage UX upgrade for the visualization. Noted above. |
| Hover tooltip with region stats (variant count, % high-impact) | Discoverability without navigation | LOW | ✗ | Cheap upgrade. |
| Upload-scoped density view (only show variants from one upload) | Users who ingest multiple VCFs want to compare | MEDIUM | △ | Density endpoint doesn't filter by `upload_id` today; the UI has a `selectedUpload` state but it doesn't feed the map. |
| Zoomable / pan-to-region | Nice for exploring hotspots | HIGH | ✗ | Defer — over-engineering for a symbolic map. |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Realistic chromosome ideograms (G-banding, centromeres) | Looks more "professional" | Scope explicitly forbids (§3.C.1); literal rendering implies medical-grade tooling | Symbolic shapes, abstract density bands. Reinforce in UI copy. |
| 3D chromosome render | Flashy | Zero analytic value; adds a heavy WebGL dep; reinforces the wrong mental model | Flat 2D SVG, as-built. |
| Animated "DNA helix" loading screen | Looks cute | Conflates scientific fidelity with aesthetic theatre | Standard progress indicator. |
| Link-out to UCSC/Ensembl from a region | Users want context | Requires outbound HTTP — violates local-only constraint | Show local data only; user can copy chromosome:position and paste into a browser if they want. |

---

### 4. LLM Explanation Layer

#### Table Stakes

| Feature | Why Expected | Complexity | As-Built | Notes |
|---------|--------------|------------|----------|-------|
| Per-variant "Explain locally" button | Core differentiator of the product — AI explanation on top of deterministic data | LOW | ✓ | Button on each Finding Card; calls `POST /api/variants/<id>/explain`. |
| Research-only system prompt | Mandated by scope §3.B.3 and §6 | LOW | ✓ | System prompt in `ai.py:11` forbids medical diagnosis; `RESEARCH_DISCLAIMER` constant. |
| Structured payload (not raw VCF text) to the LLM | Reduces injection surface, scope §3.B.2 | MEDIUM | △ | `build_variant_payload` whitelists fields but `ai.py:40-46` interpolates via Python `str(payload)` — vulnerable to injection via VCF INFO text (CONCERNS H4). |
| Disclaimer returned in every explanation response | Can't rely on client to render; protects against API misuse | LOW | ✓ | `{explanation, disclaimer}` response shape. |
| Ollama availability indicator | If Ollama isn't running, the button needs to explain, not error-scroll | LOW | ✓ | Diagnostics tab + API surface `ollama_status`. |

#### Differentiators

| Feature | Value Proposition | Complexity | As-Built | Notes |
|---------|-------------------|------------|----------|-------|
| Token streaming (SSE / chunked) | 4-sentence summary at 20 tok/s is painful batch; streaming feels instant | MEDIUM | ✗ | Current call is batch. LiteLLM supports `stream=True`; would require SSE endpoint + client handling. Defer to v1.1. |
| Model selection UI (picker listing available Ollama models) | Hobbyists run mixes of llama3 / mistral / qwen | LOW | △ | Backend has `select_ollama_model` preference logic (exact → llama3* → first); no UI picker surfaces it. `/api/tags` already returns the model list. |
| Cached explanations per variant | Save tokens on re-clicks; make explanations feel "saved" not "regenerated" | MEDIUM | △ | React keeps explanations in a local Map but they evaporate on reload. Persisting to DuckDB (nullable `explanation` col on `variants` or a `variant_explanations` side table) would be a strong upgrade. |
| Injection-hardened prompting (delimiters + JSON serialization) | Treats VCF INFO as untrusted data; prevents a malicious VCF from inducing a "medical claim" output | LOW | ✗ | Documented fix in CONCERNS H4: `json.dumps` + `<variant>…</variant>` + system-prompt instruction. |
| Regenerate / copy / share explanation buttons | Table-stakes UX once explanations are persisted | LOW | ✗ | Only possible after explanations are persisted. |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| "Ask the LLM about your whole genome" open chat | Flashy; mirrors ChatGPT UX | Turns the tool into a chatbot; prompt surface explodes; safety controls much harder | Keep explanation scoped to a single, whitelisted, structured variant payload. |
| LLM-driven variant ranking ("which of my variants are most important?") | Users want the top-5 list | The LLM will hallucinate a ranking with confident tone; violates "deterministic first" core value | Rank deterministically in SQL. LLM only explains, never ranks. |
| Fine-tuning / RAG against user's genome | "Personalized model" | Training data = genome = privacy nightmare even locally; scope creep | Stateless explain calls with a whitelisted payload. |
| OpenAI / Anthropic cloud fallback | Users want "better" answers if Ollama is slow | Violates local-only egress constraint — hard scope boundary | Keep local-only. Explain clearly when Ollama is down. |
| "Chat with your variant" multi-turn conversation | Feels natural | Every turn is a new injection surface; disclaimers must be re-delivered; conversation history = state to safeguard | Single-shot explanation only. |

---

### 5. Diagnostics / Observability

#### Table Stakes

| Feature | Why Expected | Complexity | As-Built | Notes |
|---------|--------------|------------|----------|-------|
| Ollama connection status | If AI is broken, user needs to know without clicking Explain and waiting | LOW | ✓ | `ollama_status()` with 2.5s timeout; surfaced as a badge. |
| DuckDB storage footprint (file size, row counts) | Hobbyists on laptops notice disk usage | LOW | ✓ | `storage_stats()` reports bytes + counts. |
| Per-upload progress bar | Mandated by scope §3.C.3 | LOW | ✓ | Uploads tab shows processed/total and status. |
| Error log with human-readable "what went wrong" + "next steps" | Mandated by scope §3.C.3 | MEDIUM | △ | Stored on `uploads` table; surfaced as error cards. BUT: no reconciliation for stale `processing` rows, and parser warnings (dropped QUAL, multi-sample truncation) aren't logged anywhere (CONCERNS L3). |
| Health endpoint for programmatic probing | Scripts / other Prometheus tools may probe | LOW | △ | `/api/health` exists but lacks version, git_sha, started_at (CONCERNS L2). |

#### Differentiators

| Feature | Value Proposition | Complexity | As-Built | Notes |
|---------|-------------------|------------|----------|-------|
| Ingest warnings counter ("27 QUAL values dropped as non-numeric") | Surfaces parser forgiveness; builds trust through honesty | LOW | ✗ | Counter in `processing` status would be cheap (CONCERNS L3). |
| Structured logging (JSON lines to stderr) | Lets power users `tail -f` and grep | LOW | ✗ | Currently no `logging` module usage (CONCERNS L6). |
| Request log for LLM calls (model, latency, token count) | Hobbyists like to see their Ollama at work | LOW | ✗ | Would be purely additive; nice tuning signal. |
| Uptime / "started at" | Disambiguate stale tabs from fresh restarts | LOW | ✗ | Part of enhanced `/api/health`. |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| External metrics push (Prometheus scrape, Datadog) | "I want dashboards" | Outbound HTTP violates local-only | Keep diagnostics in-app. |
| Remote error reporting (Sentry) | Standard in modern apps | Outbound HTTP + leaks file contents / stack traces that may contain VCF data | Local error cards only. |
| Verbose debug mode that dumps full VCF records | Debug-friendly | Leaks personal genomic data to logs / UI | Structured, whitelisted diagnostic fields only. |

---

### 6. Safety UX

#### Table Stakes

| Feature | Why Expected | Complexity | As-Built | Notes |
|---------|--------------|------------|----------|-------|
| Persistent "Research and Educational Use Only" footer | Mandated by scope §6; legal posture; Promethease-lesson (false-positive risk) | LOW | ✓ | `main.tsx:143-145`; `RESEARCH_DISCLAIMER` constant. |
| LLM system prompt that forbids medical diagnosis | Mandated by scope §3.B.3 | LOW | ✓ | In `ai.py`. Should be hardened (H4) but semantics are correct. |
| Disclaimer in every `/api/*/explain` response | Server-side defense; can't trust client to render | LOW | ✓ | Response includes `disclaimer` field. |
| "Not a doctor" copy near Explain buttons | Reinforces in-context; disclaimer fatigue is real | LOW | △ | Footer exists; per-action context banner does not. Consider a one-line "Research only — not medical advice" under each Explain output. |
| Prometheus branding watermark | Global Prometheus rule (`~/.claude/CLAUDE.md`) | LOW | ✗ | Missing (CONCERNS M8). Bottom-right, small, low opacity. |

#### Differentiators

| Feature | Value Proposition | Complexity | As-Built | Notes |
|---------|-------------------|------------|----------|-------|
| First-launch "read me" modal (one-time) explaining research-only framing | New users understand the guardrails before they start clicking | LOW | ✗ | Persist dismissal in localStorage. Cheap, reinforcing, single-screen. |
| Export / copy warning ("this file contains personal genomic data") | Users about to email a CSV to themselves need the nudge | LOW | ✗ | Becomes relevant once export exists (see §8). |
| Delimiter/data-marker pattern in LLM prompt (`<variant>…</variant>`) | Prevents VCF-content-as-instructions | LOW | ✗ | Ties to CONCERNS H4. Categorized here because it's a safety UX not just a bug fix — the prompt contract is the safety surface. |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| "This variant is benign" badges | Convenience | Medical claim by another name; violates scope §6 | Show raw evidence + LLM summary (with disclaimer); never an adjudication. |
| "Risk score" / "health dashboard" framing | Looks modern | Reframes the tool as clinical; contradicts the whole scope | Frame as "research dashboard" throughout. Never "health." |
| "Share with your doctor" export button | Sounds helpful | Implies clinical utility; export without a geneticist-context warning is dangerous (Promethease has the same critique) | Plain CSV export (see §8) with explicit research-only header. |
| AI-generated PDF "report" styled like a clinical document | Hobbyists want something to print | Appearance = authority; styling matters for safety | If export is offered, keep it plain-text / CSV / raw JSON. No report chrome. |

---

### 7. Annotators (Architectural Posture, Not v1 Scope)

Even though pluggable annotators beyond `DefaultAnnotator` are **out of scope for v1** per PROJECT.md, the rebuild must preserve the hooks so future work doesn't require re-architecting.

#### Architecturally Preserved (already good)

| Concern | Status | Notes |
|---------|--------|-------|
| `BaseAnnotator` ABC | ✓ | `annotators.py:5-11`. Single-method contract `annotate(record) → dict`. |
| Annotator is injected into the parser pipeline | ✓ | `process_vcf_file` takes an annotator instance; default is `DefaultAnnotator`. |
| Extra annotation fields stored on `variants` rows | △ | Current schema has fixed columns (`gene`, `impact`, `is_high_impact`). Additional annotator fields go into the JSON `info` blob, which is fine for read but not for filtering. |

#### Differentiators (Future Work — Do Not Paint Into a Corner)

| Future Annotator | Shape | Scope Conflict | Design Stance |
|------------------|-------|----------------|---------------|
| ClinVar (bundled reference) | Offline TSV/SQLite bundled at install time; annotator looks up variant by chrom:pos:ref:alt | No egress issue; conflicts with "pure pip install, no compiler." Bundle would balloon install size. | v2+. Keep `BaseAnnotator` ABC flexible enough that `ClinVarAnnotator.__init__(clinvar_path)` fits naturally. |
| SNPedia (bundled dump) | Similar to ClinVar; requires reference data | Same as above; also SNPedia licensing is non-trivial (CC-BY-NC-SA) | v2+. Document licensing posture before building. |
| dbSNP rsID lookup (bundled) | Large reference (~20GB for full dbSNP); realistic only as a subset index | Install-size conflict | v2+. |
| gnomAD allele-frequency annotator | Bundled dump or on-demand download | On-demand = egress violation | Bundle-only; v2+. |
| VEP-style consequence prediction | Compute from transcript databases | Heavyweight; practically requires `pysam` + ref genome | Out of scope indefinitely; this is what users run upstream. |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Live API annotator (ClinVar REST, dbSNP REST) | Freshness, install size | Breaks local-only egress — hard constraint | Bundled offline dumps only. |
| Annotator that phones home for updates | Freshness | Same as above | Manual "download bundle" step the user initiates; tool remains egress-free at runtime. |
| Third-party annotator plugin marketplace | Ecosystem appeal | Plugins = arbitrary code = safety audit impossible for a hobbyist tool | Hard-coded annotator set, shipped with the app. |

---

### 8. Data Lifecycle

#### Table Stakes

| Feature | Why Expected | Complexity | As-Built | Notes |
|---------|--------------|------------|----------|-------|
| Persistent storage across restarts | DuckDB file on disk; users don't want to re-ingest | LOW | ✓ | `app/data/helixarchive.duckdb`. |
| Upload history / list of ingested files | See what's in the DB; disambiguate variants by source | LOW | ✓ | `uploads` table + `/api/uploads` + UI list. |
| Delete upload (and its variants) | Users will re-ingest corrected files; they need a "reset this upload" | LOW | △ | Backend has `delete_upload` helper patterns in the DAL but UI doesn't expose a delete button. Verify in DAL audit. |
| Graceful handling of schema changes across versions | Unclear behavior = silent data corruption | MEDIUM | ✗ | `CREATE TABLE IF NOT EXISTS` only; no version column (CONCERNS M1). |

#### Differentiators

| Feature | Value Proposition | Complexity | As-Built | Notes |
|---------|-------------------|------------|----------|-------|
| Multiple uploads side-by-side (per-upload scoping in every view) | Compare two sequencing runs; before/after WGS vs. imputed | MEDIUM | △ | API accepts `upload_id` query param; UI has `selectedUpload` state but filtering is inconsistent across views (density map in particular). |
| CSV / TSV export of current filtered view | Research workflow: pull variants into a spreadsheet for manual review | LOW | ✗ | Not implemented. Export CSV of the query behind the current view. Needs export warning (see §6). |
| JSON export of a single variant (for citation) | Reproducibility; copy into a research notes app | LOW | ✗ | Cheap addition. |
| "Delete all data" destructive action (with confirmation) | Privacy-first users want a one-click reset | LOW | ✗ | Delete the DuckDB file + uploads dir; show a confirmation modal. Important for a local-first tool's trust story. |
| Uploads directory cleanup on `completed` / `failed` | Don't double-store 5 GB of VCF | LOW | ✗ | CONCERNS M2. |
| Per-upload retention / "forget this upload" | Same as delete-upload but user-visible | LOW | △ | Depends on Delete Upload UI being surfaced. |

#### Anti-Features

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Auto-sync between machines | Convenience | Outbound egress = scope violation | Manual copy of the DuckDB file if user wants that. |
| Cloud backup | Safety of data | Same egress issue + privacy of genome | Document: "Back up `app/data/` to wherever you trust." |
| Encrypted-at-rest DuckDB with a password | Seems privacy-forward | False sense of security (the LLM still sees plaintext in-process); adds key management UX burden with no real threat model benefit for a single-user local tool | OS-level disk encryption (FileVault/BitLocker) is the right layer. Document it. |
| Multi-user support (auth, per-user DBs) | Household use | Conflicts with scope's local-only, single-user framing; auth is big scope creep | Separate installs per user, or separate OS accounts. |
| Share-a-link to a variant | Collaboration | Implies hosted mode; loopback-only binding | Copy the chrom:pos or raw variant JSON. |

---

## Feature Dependencies

```
Indexed variant lookup (H1 fix)
    └── unblocks ──> Reliable per-variant Explain
                         └── unblocks ──> Persisted explanations (cache)
                                              └── enables ──> Regenerate / copy explanation UX

Transactional ingest (H2 fix)
    └── unblocks ──> Safe retry after parse failure
                         └── enables ──> Multiple uploads side-by-side (trust in row counts)

Upload size limit (H3 fix)
    └── unblocks ──> Clear .vcf.gz guidance in upload UI

Injection-hardened prompt (H4 fix)
    └── reinforces ──> Safety UX (delimiter = safety surface, not just bug)

Cached density aggregation (M4 fix)
    └── unblocks ──> Click-to-filter density map (without thrashing DB)
                         └── enhances ──> Variant list filtering (bidirectional)

Schema versioning (M1 fix)
    └── unblocks ──> Shipping rebuilt version to existing users without data corruption

Stale-job reconciliation on startup (M6 fix)
    └── unblocks ──> Trustworthy Diagnostics tab

Per-upload scoping consistency
    └── enhances ──> Multiple uploads side-by-side comparison
    └── enhances ──> Density map filtering
    └── enhances ──> CSV export (export current upload only)

CSV/JSON export ──conflicts──> lack of export warning (needs Safety UX export copy first)
```

### Dependency Notes

- **Per-variant Explain requires indexed variant lookup (H1):** as-built Explain breaks at >500 variants silently. Every other explanation-layer feature (streaming, caching, regenerate) sits on top of this fix.
- **Multiple uploads side-by-side requires consistent `upload_id` scoping:** API accepts the param but not every view honors it (density map). Must be threaded through before comparison UX is meaningful.
- **CSV/TSV export requires export-warning copy:** hobbyists who export a VCF-derived CSV must be reminded it's personal data and research-only — otherwise the export itself becomes a clinical-framing vector.
- **Click-to-filter density map requires cached aggregation:** with 3s polling + full-genome GROUP BY, interactive filtering would compound the thrash.
- **Transactional ingest (H2) enables safe retry:** without it, re-ingesting a partially-failed file leaves orphan rows that corrupt downstream counts, density, and comparison views.

---

## MVP Definition

The milestone is a **brownfield fidelity rebuild**, so "MVP" means "what must land in this milestone to close scope gaps and be safe to ship." Features already ✓ built are assumed kept.

### Launch With (v1 / this milestone)

Must-have, in priority order:

- [ ] **Indexed `get_variant(variant_id)` DAL helper** — fixes Explain silently breaking past 500 rows (CONCERNS H1). Correctness, table stakes.
- [ ] **Transactional ingest with rollback on failure** — H2. Prevents orphan rows; enables trustworthy re-ingest.
- [ ] **Upload size limit + `.vcf.gz` hint on 413** — H3. One-line foot-gun.
- [ ] **Prompt-injection-hardened LLM payload** (JSON-serialized + `<variant>…</variant>` delimiter + system-prompt instruction) — H4. Safety surface.
- [ ] **Stale-job reconciliation on startup** — M6. "Failed (interrupted)" + `next_steps`.
- [ ] **Uploads directory cleanup** after `completed`/`failed` — M2.
- [ ] **Cached/materialized `variant_density`** — M4. Fix polling thrash.
- [ ] **Schema versioning with explicit mismatch behavior** — M1. Rebuild will ship to users with existing DBs.
- [ ] **Prometheus branding watermark** — M8, global Prometheus rule.
- [ ] **`AbortController` + error-swallowing polling** — M5. Survive network blips without UI reset.
- [ ] **VCF parser strategy decision + implementation** (`pysam`/`vcfpy` vs. hardened hand-rolled) — scope-vs.-code parity decision.
- [ ] **Broader VCF record support OR documented supported-subset UI copy** — M3. Choose; do not leave ambiguous.
- [ ] **Minimal test suite** (parser edge cases, annotator, DuckDB DAL, explain endpoint) — baseline safety net.
- [ ] **Run-book verification** — clean checkout → `python main.py` → ingest sample → density → explain → diagnostics.

### Add After Validation (v1.1)

Features to add once fidelity is locked:

- [ ] **Gene-symbol free-text search** — LIKE on `gene` column. High-value, low-cost.
- [ ] **Persisted LLM explanations** (DuckDB-backed cache). Triggered by: users complain about re-typing / regenerating explanations.
- [ ] **Click density band → filter variant list** (and vice versa). Triggered by: density map feels static.
- [ ] **Model selection UI** (picker over `/api/tags` results). Triggered by: users run mixed Ollama setups.
- [ ] **"Delete all data" destructive action** — privacy-trust feature.
- [ ] **CSV export of current filtered view** with research-only header. Triggered by: users request data portability.
- [ ] **Ingest warnings counter** ("QUAL drops: 27") — L3. Honest diagnostics.
- [ ] **Token streaming for Explain** — UX polish. Triggered by: users complain batch feels slow.
- [ ] **First-launch research-only modal** — safety reinforcement without footer fatigue.

### Future Consideration (v2+)

Deliberately deferred:

- [ ] **Bundled ClinVar / dbSNP / SNPedia annotators** — requires reference-data strategy + licensing review; install-size tradeoff.
- [ ] **Impact class (HIGH/MODERATE/LOW/MODIFIER) classification** — requires VEP-style data or an upstream assumption. Current boolean `is_high_impact` is the deterministic-only subset.
- [ ] **Pydantic request/response models + OpenAPI→TS codegen** — removes TS duplication (L4). Defer until drift becomes painful.
- [ ] **Worker queue for ingest** (vs. FastAPI BackgroundTasks) — overkill for single-user local tool. Revisit if files routinely exceed what BackgroundTasks handles gracefully.
- [ ] **Pluggable annotator loader** (drop a `.py` in a folder) — plugin systems are safety/audit hazards for a hobbyist tool; stick with hard-coded annotator set.

---

## Feature Prioritization Matrix

For this milestone (fidelity rebuild), priority = "criticality to closing scope gaps and meeting safety constraints." P1 features align 1:1 with Active requirements in PROJECT.md.

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Indexed variant lookup (H1 fix) | HIGH (Explain currently silently broken) | LOW | P1 |
| Transactional ingest rollback (H2) | HIGH (data integrity) | MEDIUM | P1 |
| Upload size limit + 413 (H3) | MEDIUM (local foot-gun) | LOW | P1 |
| LLM prompt injection hardening (H4) | HIGH (safety surface) | LOW | P1 |
| Stale-job reconciliation on startup (M6) | MEDIUM | LOW | P1 |
| Uploads directory cleanup (M2) | MEDIUM (disk hygiene) | LOW | P1 |
| Cached density aggregation (M4) | MEDIUM (polling cost) | MEDIUM | P1 |
| Schema versioning (M1) | HIGH (upgrade safety) | MEDIUM | P1 |
| Prometheus watermark (M8) | LOW (branding) | LOW | P1 |
| Hardened polling (M5) | MEDIUM | LOW | P1 |
| VCF parser strategy decision + impl | HIGH (scope parity) | HIGH | P1 |
| VCF supported-subset UI copy or broader support (M3) | MEDIUM (honesty) | MEDIUM | P1 |
| Minimal test suite | HIGH (regression safety) | MEDIUM | P1 |
| Run-book verification | HIGH (deliverable integrity) | LOW | P1 |
| Gene free-text search | HIGH (how hobbyists think) | LOW | P2 |
| Persisted LLM explanations | MEDIUM | MEDIUM | P2 |
| Click-to-filter density map ↔ list | HIGH (integration) | MEDIUM | P2 |
| Ollama model picker UI | MEDIUM | LOW | P2 |
| Delete-all destructive action | MEDIUM (privacy trust) | LOW | P2 |
| CSV export + research-only header | MEDIUM | MEDIUM | P2 |
| Ingest warnings counter | LOW | LOW | P2 |
| Streaming Explain (SSE) | MEDIUM (feel) | MEDIUM | P2 |
| First-launch research-only modal | MEDIUM | LOW | P2 |
| Bundled ClinVar annotator | HIGH | HIGH | P3 |
| Pydantic + OpenAPI→TS codegen | MEDIUM | MEDIUM | P3 |

**Priority key:**
- **P1:** Must have for this milestone (closes scope gaps / fixes High-severity CONCERNS / meets safety constraints).
- **P2:** Should have, add when possible (v1.1 after fidelity is locked).
- **P3:** Nice to have, future consideration (v2+).

---

## Competitor / Category Feature Analysis

The product category here is "local-first personal VCF dashboard." Closest analogues — none of which are direct competitors — illuminate what users import expectations from.

| Feature | Promethease | SCI-VCF / VCFshiny | IGV | HelixArchive (ours) |
|---------|-------------|--------------------|-----|---------------------|
| Local-only operation | ✗ (cloud service) | ✓ (R/Shiny; local option) | ✓ (desktop Java) | ✓ (loopback FastAPI) |
| VCF ingest | Limited — mostly 23andMe raw format | ✓ | ✓ | ✓ (`.vcf`, `.vcf.gz`) |
| Annotated output (ClinVar/SNPedia) | ✓ (core value prop) | ✓ (configurable) | ✓ (via tracks) | ✗ (scope-deferred; `BaseAnnotator` hook preserved) |
| Variant filtering / sort | ✓ (report sections) | ✓ | ✓ (powerful) | △ (high-impact toggle; no gene search yet) |
| Genome visualization | ✗ (report-only) | ✓ (plots, not browsers) | ✓ (full browser) | ✓ (symbolic density map only) |
| Per-variant interpretation | ✓ (SNPedia-backed, often critiqued for false positives) | ✗ | ✗ | ✓ (LLM explain, deterministic-first framing, research-only disclaimer) |
| Free-text gene/variant search | ✓ | ✓ | ✓ | ✗ (P2 gap) |
| Export (CSV/PDF) | ✓ (HTML report) | ✓ | ✓ | ✗ (P2 gap) |
| Multiple VCF comparison | ✗ | ✓ (VCFshiny) | ✓ | △ (backend supports per-upload; UI inconsistent) |
| Safety framing | Disclaimer present but report style is clinical-looking | Research-oriented, academic | Research tool, academic | ✓ (hard research-only framing; symbolic map; local LLM only) |
| Clinical claims / pathogenicity adjudication | Implicit via SNPedia scoring (known critique) | ✗ | ✗ | ✗ (deliberate anti-feature) |

**Differentiation posture for HelixArchive:**
1. **Stricter safety framing than Promethease** — avoid the "looks clinical, isn't" trap Promethease is critiqued for.
2. **Simpler than IGV** — no full genome browser; symbolic map only; intended for a hobbyist, not a bioinformatician.
3. **More integrated than VCFshiny / SCI-VCF** — single command to launch; dashboard unifies ingest + query + viz + LLM explanation; no R/python environment setup.
4. **Only tool in the category doing LLM-based per-variant explanation against a local model** — the concrete competitive moat, but only safe because it's layered atop a deterministic truth layer.

---

## Sources

- [Genown scope doc `genown_initial_scope.md`](<repo>/genown_initial_scope.md) — authoritative product scope.
- [PROJECT.md](<repo>/.planning/PROJECT.md) — validated / active / out-of-scope requirements.
- [codebase/ARCHITECTURE.md](<repo>/.planning/codebase/ARCHITECTURE.md) — as-built feature map.
- [codebase/CONCERNS.md](<repo>/.planning/codebase/CONCERNS.md) — High/Medium/Low catalog driving P1 list.
- [SCI-VCF: cross-platform GUI for VCF summarization/comparison (NAR Genomics, 2024)](https://academic.oup.com/nargab/article/6/3/lqae083/7709543) — category comparator for hobbyist-facing VCF tools.
- [VCFshiny: R/Shiny variant analysis (Bioinformatics Advances, 2023)](https://academic.oup.com/bioinformaticsadvances/article/3/1/vbad107/7252269) — category comparator.
- [BrowseVCF: web-based variant prioritization (Briefings in Bioinformatics)](https://academic.oup.com/bib/article/18/5/774/2562769) — filter/prioritize UX expectations.
- [Variant Graph Craft (BMC Bioinformatics, 2024)](https://link.springer.com/article/10.1186/s12859-024-05875-7) — local-only variant tool precedent.
- [IGV VCF support (Broad Institute docs)](https://software.broadinstitute.org/software/igv/VCF) — sort/filter/group conventions.
- [Promethease on SNPedia](https://www.snpedia.com/index.php/Promethease) — interpretation workflow conventions hobbyists import expectations from.
- [Third-party interpretation of raw genetic data: ethical exploration (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC5643961/) — reinforces safety-UX anti-feature list.

---
*Feature research for: local-first VCF research dashboard (HelixArchive / Genown)*
*Researched: 2026-04-23*
