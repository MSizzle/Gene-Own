# STACK

Last updated: 2026-04-23

Project: **HelixArchive** — a local-first VCF (Variant Call Format) research dashboard. Single-process FastAPI app that serves a built React frontend and processes VCF files deterministically before optionally passing structured snippets to a local Ollama model for explanation.

---

## Languages & Runtimes

| Layer | Language | Version | Source of truth |
| --- | --- | --- | --- |
| Backend | Python | 3.10+ (installed venv: 3.14.3) | `genown_initial_scope.md`, `.venv/bin/python --version` |
| Frontend | TypeScript | 5.3.3 | `app/web/package.json` |
| Frontend target | ES2020 / ESNext modules | — | `app/web/tsconfig.json` |
| DB engine | DuckDB (embedded) | >=0.10.0 | `requirements.txt` |
| AI runtime | Ollama (external, localhost) | any (default model `llama3`) | `app/core/config.py`, `app/core/ai.py` |

TypeScript strict mode is on (`"strict": true` in `app/web/tsconfig.json:11`). JSX mode: `react-jsx`.

---

## Backend Dependencies (`requirements.txt`)

Verbatim contents:

```
duckdb>=0.10.0
fastapi>=0.110.0
httpx>=0.27.0
litellm>=1.35.0
python-multipart>=0.0.9
uvicorn[standard]>=0.27.0
```

| Package | Role | Where it's used |
| --- | --- | --- |
| `fastapi` | HTTP framework, routing, dependency injection | `main.py`, `app/api/routes.py` |
| `uvicorn[standard]` | ASGI server (binds to `127.0.0.1:3003`) | `main.py:51` |
| `duckdb` | Embedded analytical DB for variants & uploads | `app/core/database.py` |
| `httpx` | Probe Ollama `GET /api/tags` for status | `app/core/ai.py:74-82` |
| `litellm` | Provider-agnostic wrapper to call Ollama chat API | `app/core/ai.py:29-49` (imported lazily inside `explain_variant`) |
| `python-multipart` | Required by FastAPI to accept `multipart/form-data` file uploads | `app/api/routes.py:29-49` (`UploadFile`) |

**Notable absences**: there is no ORM, no migrations tool, no test runner, no linter/formatter, no logging library. Schema is created with `CREATE TABLE IF NOT EXISTS` at startup (`app/core/database.py:25-69`). `pysam` / `vcfpy` mentioned in the initial scope are **not** installed — the project instead uses a hand-rolled VCF line parser in `app/core/vcf_parser.py`.

---

## Frontend Dependencies (`app/web/package.json`)

### Runtime

| Package | Role | Used at |
| --- | --- | --- |
| `react` ^18.2.0 | UI framework | `app/web/src/main.tsx:1` |
| `react-dom` ^18.2.0 | DOM renderer, `createRoot` | `app/web/src/main.tsx:2`, `:371` |
| `vite` ^5.0.12 | Dev server + build tool | `app/web/vite.config.ts` |
| `@vitejs/plugin-react` ^4.2.1 | React Fast Refresh + JSX | `app/web/vite.config.ts:1,5` |
| `lucide-react` ^0.468.0 | Icon set (`Dna`, `Activity`, `Database`, `Sparkles`, `AlertTriangle`, `FileUp`, `RefreshCw`) | `app/web/src/main.tsx:3` |
| `class-variance-authority` ^0.7.0 | Installed but not imported anywhere in src | (unused as of this map) |
| `clsx` ^2.1.0 | Class-name merging | `app/web/src/lib/utils.ts:1` |
| `tailwind-merge` ^2.2.0 | Deduplicate Tailwind classes | `app/web/src/lib/utils.ts:2` |
| `tailwindcss-animate` ^1.0.7 | Tailwind plugin | `app/web/tailwind.config.ts:26` |

### Dev

| Package | Role |
| --- | --- |
| `typescript` ^5.3.3 | Type-checking before Vite build |
| `@types/react`, `@types/react-dom` | React type declarations |
| `tailwindcss` ^3.4.1, `postcss`, `autoprefixer` | Tailwind pipeline |

Build command chain: `tsc && vite build` (`app/web/package.json:7`). Dev server binds to `127.0.0.1:5173` and proxies `/api` to the FastAPI process at `127.0.0.1:3003` (`app/web/vite.config.ts:6-10`).

---

## Application Configuration

Centralised in `app/core/config.py`:

```python
APP_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = APP_ROOT / "app" / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "helixarchive.duckdb"
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = os.getenv("HELIXARCHIVE_OLLAMA_MODEL", "llama3")
RESEARCH_DISCLAIMER = "For Research and Educational Use Only. Not for Clinical or Diagnostic Use."
```

### Environment variables

| Name | Default | Purpose |
| --- | --- | --- |
| `HELIXARCHIVE_OLLAMA_MODEL` | `llama3` | Overrides the preferred Ollama model used in `explain_variant`. |

No `.env` file and no `dotenv` loader are present — env vars are read directly via `os.getenv` at import time.

### Fixed network endpoints

- API server: `http://127.0.0.1:3003` (`main.py:51`)
- Vite dev server: `http://127.0.0.1:5173` (`app/web/vite.config.ts:7`, also CORS-allowlisted in `main.py:32-37`)
- Ollama: `http://localhost:11434` (`app/core/config.py:10`)

---

## Build & Run

From `README.md` and confirmed in source:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cd app/web && npm install && npm run build && cd ../..
.venv/bin/python main.py   # serves API + built React at :3003
```

`main.py:41-42` mounts `app/web/dist` at `/` as `StaticFiles(html=True)` only if the directory exists, so the backend will start even without a built frontend (API-only mode).

### Persistent artifacts (gitignored via `.gitignore`)

- `.venv/`
- `app/data/*.duckdb` and `*.duckdb.wal`
- `app/data/uploads/*`
- `app/web/node_modules/`, `app/web/dist/`

A populated `helixarchive.duckdb` (~2.3 MB) is present under `app/data/` — evidence the app has been run locally against sample input.

---

## Tooling Gaps (informational)

Nothing configured for: linting (`ruff`, `black`, `eslint`), formatting (`prettier`), testing (`pytest`, `vitest`, `playwright`), type-checking in CI (`mypy`, `tsc --noEmit` only runs during build), logging framework, or observability. These are absent by design for a local-only researcher tool, but anyone extending the app should plan for them.
