# STRUCTURE

Last updated: 2026-04-23

Repository is flat and small — one FastAPI module, one React SPA in `app/web`, one example VCF. This document maps every meaningful file to its role.

---

## Top-level Layout

```
Genown/
├── .gitignore              # ignores .venv, __pycache__, *.pyc, DuckDB files, uploads, node_modules, web/dist
├── .venv/                  # Python 3.14.3 virtual environment (local only, gitignored)
├── README.md               # build/run quickstart, Ollama note, disclaimer
├── genown_initial_scope.md # original product brief: "HelixArchive" local-first VCF dashboard
├── requirements.txt        # 6 backend deps (duckdb, fastapi, httpx, litellm, python-multipart, uvicorn)
├── main.py                 # FastAPI app factory + uvicorn entry point
├── __pycache__/            # bytecode cache (gitignored via *.pyc / __pycache__)
├── app/                    # application package (backend + frontend live here)
│   ├── __init__.py         # docstring-only
│   ├── api/                # HTTP routes (FastAPI)
│   ├── core/               # domain: parsing, storage, annotation, AI
│   ├── data/               # runtime artifacts — DuckDB file and uploaded VCFs (gitignored)
│   └── web/                # React + Vite + Tailwind SPA
└── examples/
    └── sample.vcf          # 3-variant test fixture (BRCA1, GENOWN_TEST, CFTR)
```

---

## `app/api/` — FastAPI routes

```
app/api/
├── __init__.py       # "API route package."
├── __pycache__/
└── routes.py         # 117 lines — all HTTP handlers
```

`routes.py` exports one symbol, `router: APIRouter`, imported by `main.py:9`. Handlers map directly to the endpoint table in INTEGRATIONS.md.

---

## `app/core/` — domain logic

```
app/core/
├── __init__.py       # one-line docstring: "Core services for VCF parsing, storage, annotation, and local AI."
├── __pycache__/
├── ai.py             # 106 lines — Ollama/LiteLLM wrapper, model selection, status probe
├── annotators.py     # 59 lines  — BaseAnnotator ABC + DefaultAnnotator (INFO-field extraction + high-impact heuristic)
├── config.py         # 20 lines  — paths, Ollama defaults, RESEARCH_DISCLAIMER, ensure_local_storage()
├── database.py       # 254 lines — DuckDB connection manager + schema + DAL for uploads/variants/density/stats
└── vcf_parser.py     # 149 lines — streaming VCF parser + process_vcf_file orchestrator + VCFParseError
```

**Module responsibilities are clean and non-overlapping.** Everything a new phase typically needs to extend (new endpoint, new annotator, schema change, new Ollama call) maps cleanly to exactly one of these five files.

### Key symbols — where to look first

| Symbol | File | Why you'd touch it |
| --- | --- | --- |
| `APP_ROOT`, `DB_PATH`, `UPLOAD_DIR`, `DEFAULT_OLLAMA_*`, `RESEARCH_DISCLAIMER` | `app/core/config.py` | Change storage paths, Ollama endpoint, or disclaimer wording. |
| `initialize_database()` | `app/core/database.py:25-69` | Add/alter tables. Currently runs on app startup via `lifespan`. |
| `insert_variants(rows)` | `app/core/database.py:121-154` | Extend what gets persisted per variant row. |
| `query_variants(...)` | `app/core/database.py:185-213` | Add query filters or ordering. |
| `variant_density(...)` | `app/core/database.py:216-235` | Change aggregation window for the symbolic DNA map. |
| `storage_stats()` | `app/core/database.py:238-253` | Expose new fields to the Diagnostics panel. |
| `BaseAnnotator`, `DefaultAnnotator` | `app/core/annotators.py` | Plug in richer annotators (ClinVar/SNPedia). |
| `process_vcf_file`, `iter_vcf_records`, `parse_vcf_line` | `app/core/vcf_parser.py` | Change ingest semantics, batch size, or parsing. |
| `explain_variant`, `ollama_status`, `select_ollama_model` | `app/core/ai.py` | Change prompting, model selection, or LLM provider. |
| `router` (FastAPI `APIRouter`) | `app/api/routes.py` | Add/remove API endpoints. |

---

## `app/data/` — runtime state (gitignored)

```
app/data/
├── helixarchive.duckdb   # ~2.3 MB after running sample.vcf
└── uploads/              # raw .vcf/.vcf.gz files keyed by <upload_id>_<filename>
```

All files here are derived from user input. Deleting the DuckDB file is a full reset; `initialize_database()` will recreate the schema on next startup.

---

## `app/web/` — React frontend

```
app/web/
├── index.html                 # Vite root HTML, loads /src/main.tsx
├── package.json               # scripts: dev / build / preview; deps listed in STACK.md
├── package-lock.json
├── postcss.config.js          # PostCSS with tailwindcss + autoprefixer
├── tailwind.config.ts         # HSL CSS vars for theme, tailwindcss-animate plugin
├── tsconfig.json              # strict: true, jsx: react-jsx, ES2020 target
├── tsconfig.node.json         # Node-side config for vite.config.ts
├── vite.config.ts             # Vite + @vitejs/plugin-react, proxies /api → 3003
├── dist/                      # build output — mounted by FastAPI (gitignored)
├── node_modules/              # gitignored
└── src/
    ├── main.tsx               # 375 lines — App, Overview, StatsStrip, Metric, SymbolicDnaMap, FindingCards, DiagnosticsView
    ├── styles.css             # ~55 lines — Tailwind directives + CSS vars + `.tab-button`/`.metric` custom classes
    ├── components/
    │   └── ui/
    │       └── button.tsx     # shadcn-style Button with primary/secondary/ghost variants
    ├── lib/
    │   └── utils.ts           # cn(...) helper combining clsx + tailwind-merge
    └── types/
        └── api.ts             # hand-written TS types mirroring FastAPI responses
```

### Frontend symbol map (all in `app/web/src/main.tsx`)

| Symbol | Lines | Role |
| --- | --- | --- |
| `DISCLAIMER` | 8 | Mirror of backend `RESEARCH_DISCLAIMER` — update together. |
| `App` | 10-148 | Root component. Owns all state. Polls every 3s. |
| `Overview` | 150-176 | Main dashboard layout for the Overview tab. |
| `StatsStrip` | 178-206 | 4-metric card strip with the worker progress bar. |
| `Metric` | 208-219 | Single metric card. |
| `SymbolicDnaMap` | 221-262 | Hand-rolled SVG chromosome density visualization. |
| `FindingCards` | 264-311 | List of variant cards; hosts the "Explain Locally" button. |
| `DiagnosticsView` | 313-369 | Diagnostics tab: Ollama, DuckDB, per-upload progress, error cards. |

Only one reusable UI primitive lives outside `main.tsx` (`Button`). Everything else is inline — deliberately lightweight for a single-page dashboard.

---

## Naming Conventions

| Concept | Convention | Example |
| --- | --- | --- |
| Python modules | snake_case | `vcf_parser.py`, `database.py` |
| Python functions | snake_case | `process_vcf_file`, `update_upload_status` |
| Python classes | PascalCase | `BaseAnnotator`, `DefaultAnnotator`, `VCFParseError` |
| Python constants | UPPER_SNAKE | `DEFAULT_OLLAMA_MODEL`, `RESEARCH_DISCLAIMER` |
| TS files | kebab not required; match React convention | `main.tsx`, `button.tsx`, `utils.ts` |
| TS types | PascalCase | `UploadStatus`, `Variant`, `DensityBin`, `Diagnostics` |
| TS React components | PascalCase | `App`, `SymbolicDnaMap`, `FindingCards` |
| DB identifiers | snake_case | `upload_id`, `is_high_impact`, `variants_upload_idx` |
| IDs in API | snake_case JSON keys | `upload_id`, `high_impact_variants`, `megabase_bin` |
| Upload file on disk | `<uuid>_<original_filename>` | `app/api/routes.py:42` |

Dates/times: DuckDB `TIMESTAMP DEFAULT now()` on insert; no explicit timezone — values are interpreted as DB-local.

---

## Where to add things

| I want to… | Touch these files |
| --- | --- |
| Add an endpoint | `app/api/routes.py` (+ helper in `app/core/*`), update `app/web/src/types/api.ts`, add fetch in `app/web/src/main.tsx`. |
| Add a persisted field | `app/core/database.py` (`initialize_database`, insert/query helpers) + migration plan, update `app/web/src/types/api.ts`. |
| Add a new annotator | New class subclassing `BaseAnnotator` in `app/core/annotators.py`; wire via parameter to `process_vcf_file(upload_id, path, annotator=...)`. |
| Change the symbolic DNA chart | `app/web/src/main.tsx:221-262` (`SymbolicDnaMap`) and, if aggregation changes, `app/core/database.py:216-235` (`variant_density`). |
| Swap the LLM provider | `app/core/ai.py` (model string + `api_base`); LiteLLM already abstracts providers. |
| Change disclaimer wording | `app/core/config.py:13-15` **and** `app/web/src/main.tsx:8` (mirrored constant). |
| Add a CI script | Nothing exists yet — would live at repo root (e.g. `scripts/`, `.github/workflows/`). |

---

## Expected vs actual (scope gap)

The initial scope asked for `pysam`/`vcfpy` for VCF parsing; the actual implementation is a hand-rolled parser in `app/core/vcf_parser.py`. This keeps dependencies slim (no C-extensions) but the parser only covers standard 8-column VCF with tab separators — BCF and compressed headers beyond `.vcf.gz` are not supported.

The "shadcn/ui" hint in the scope is represented by a single handwritten `Button` and CVA-style structure, but `class-variance-authority` itself is installed-but-unused. This is noted in CONCERNS.md.
