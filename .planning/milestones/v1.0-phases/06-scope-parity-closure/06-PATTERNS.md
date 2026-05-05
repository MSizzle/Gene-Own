# Phase 6: Scope-Parity Closure — Pattern Map

**Mapped:** 2026-04-25
**Files analyzed:** 23 (7 new, 16 modified)
**Analogs found:** 23 / 23

> Phase 6 is finishing-touch closure across 20 REQs. CONTEXT.md `<code_context>` already enumerated touch points with `file:line` references; this file extracts the concrete code excerpts the planner pastes into `<read_first>` and `<acceptance_criteria>` blocks. Every analog cited below is verified-current against the as-built code.

---

## File Classification

### NEW files (need analogs)

| New file | Role | Data Flow | Closest Analog | Match Quality |
|----------|------|-----------|----------------|---------------|
| `app/core/paths.py` | utility module | transform | `app/core/build_info.py` | exact (single-purpose helper module) |
| `app/web/src/components/ui/Toast.tsx` | component (UI primitive) | event-driven | `app/web/src/components/ui/button.tsx` + `app/web/src/components/FindingCards.tsx` | exact (ui/ primitive shape) + role-match (consumer pattern) |
| `app/web/src/components/ui/Toast.test.tsx` | frontend test | request-response | `app/web/src/components/FindingCards.test.tsx` | exact |
| `app/web/src/hooks/useSampleNameMasking.ts` | hook | event-driven (sessionStorage) | `app/web/src/hooks/useUploadProgress.ts` | role-match (hook shape, different storage substrate) |
| `app/web/src/hooks/useSampleNameMasking.test.ts` | frontend test | request-response | `FindingCards.test.tsx` (vitest+RTL convention) | role-match |
| `tests/test_egress_invariants.py` | source-grep test | transform | `tests/test_architectural_invariants.py` | exact (pathlib + substring/regex) |
| `tests/test_main_startup.py` | unit test (mocked uvicorn) | request-response | `tests/test_routes_api.py` (TestClient + `unittest.mock.patch`) | role-match (mocking convention only; no TestClient) |
| `tests/test_path_invariants.py` | source-grep test | transform | `tests/test_architectural_invariants.py` | exact |
| `scripts/verify-clean-install.sh` | shell script | batch | (no codebase analog — see Makefile target convention) | none — use Makefile `install` + `test` shape as conceptual cue |

### MODIFIED files (extending existing patterns)

| Modified file | Role | Data Flow | Pattern to preserve |
|---------------|------|-----------|---------------------|
| `app/core/vcf_parser.py` | service | streaming | logger pattern, VCFParseError raises, `_safe_relative` import (was local def) |
| `app/core/database.py` | DAL | CRUD | DDL idempotency (`CREATE … IF NOT EXISTS`), parameterized SQL, schema_meta seed |
| `app/core/jobs.py` | service | event-driven | logger + `_safe_relative` (now imported from `paths.py`), TaskGroup invariant |
| `app/api/routes.py` | controller | request-response | `dict[str, Any]` returns, no Pydantic, additive response shape |
| `main.py` | bootstrap | request-response | lifespan + `print(..., file=sys.stderr)` documented exception |
| `app/web/src/main.tsx` | component (root) | request-response | monolithic `App()` per CONVENTIONS.md, `DISCLAIMER` constant |
| `app/web/src/types/api.ts` | types | transform | hand-maintained TS, additive fields |
| `app/web/package.json` | config | n/a | dependencies block ordering |
| `requirements.txt` | config | n/a | one-line-per-pin |
| `tests/test_architectural_invariants.py` | source-grep test | transform | pathlib + substring; `_REPO_ROOT` resolution |
| `tests/test_parser_edge_cases.py` | unit test | streaming | inline VCF fixture, `parse_vcf_line` direct invocation |
| `tests/test_dal.py` | integration test | CRUD | `_REPO_ROOT` source-inspection + live `get_variant` calls |
| `README.md` | docs | n/a | (preserve project-name heading; replace run-book section) |

---

## Pattern Assignments

### `app/core/paths.py` (new — utility module, transform)

**Analog:** `app/core/build_info.py` (Phase 5.1 single-purpose helper module — same shape, stdlib-only, exports a small surface).

**Imports + module-doc convention** (build_info.py:1-6):
```python
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)
```

> CONVENTIONS.md: no decorative module docstring; one-line module purpose only if non-obvious.

**Source to lift verbatim** — current duplicated definitions to delete-and-relocate:

`app/core/jobs.py:20-24`:
```python
def _safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name
```

`app/core/vcf_parser.py:57-61` — identical body. Both import `DATA_DIR` from `app.core.config`.

**Recommended `paths.py` shape:**
```python
import logging
from pathlib import Path

from app.core.config import DATA_DIR

logger = logging.getLogger(__name__)


def safe_relative(p: Path) -> str:
    try:
        return str(p.relative_to(DATA_DIR))
    except ValueError:
        return p.name
```

> Rename `_safe_relative` → `safe_relative` (drop the leading underscore — it's now a public-ish helper across modules). If planner prefers minimum-churn, keep `_safe_relative` and import as `from app.core.paths import _safe_relative`. Either works.

---

### `app/web/src/components/ui/Toast.tsx` (new — component, event-driven)

**Analog:** `app/web/src/components/ui/button.tsx` for the `ui/` primitive shape; `app/web/src/components/FindingCards.tsx` for the consuming-component pattern.

**Imports + functional component shape** (button.tsx:1-30):
```tsx
import * as React from "react";
import { cn } from "../../lib/utils";

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost";
  size?: "sm" | "md" | "icon";
};

export function Button({
  className,
  variant = "primary",
  size = "md",
  ...props
}: ButtonProps) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-md font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:pointer-events-none disabled:opacity-50",
        // ... variant + size class branches ...
        className
      )}
      {...props}
    />
  );
}
```

**Lucide icon import + usage pattern** (FindingCards.tsx:2 + 41):
```tsx
import { Sparkles } from "lucide-react";
// …
<Sparkles className="h-4 w-4" aria-hidden />
```

> Toast dismiss button: use `import { X } from "lucide-react"` (already a project dep — line 17 of package.json `"lucide-react": "^0.468.0"`).

**Tailwind class taxonomy** — these utility classes are confirmed-available in the project:
- `tailwindcss-animate ^1.0.7` (package.json:18) → `animate-in`, `fade-in`, `slide-in-from-top-2`, `duration-200`.
- Color palette per `app/web/src/styles.css` → `bg-amber-50 text-amber-900` (warning), `bg-red-100 text-red-800` (error), `bg-emerald-50 text-emerald-900` (success). FindingCards.tsx:31-34 demonstrates the class taxonomy in use.

**Recommended Toast shape (per RESEARCH.md §6 + CONTEXT D-09):**
```tsx
import * as React from "react";
import { X } from "lucide-react";
import { cn } from "../../lib/utils";

type ToastProps = {
  what_went_wrong: string;
  next_steps: string;
  onDismiss: () => void;
};

export function Toast({ what_went_wrong, next_steps, onDismiss }: ToastProps) {
  React.useEffect(() => {
    const timer = window.setTimeout(onDismiss, 8000);
    return () => window.clearTimeout(timer);
  }, [onDismiss]);

  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "animate-in fade-in slide-in-from-top-2 duration-200",
        "fixed top-4 right-4 z-[1100] max-w-sm rounded-md border border-amber-200 bg-amber-50 p-4 shadow-md"
      )}
    >
      <p className="text-sm font-medium text-amber-900">{what_went_wrong}</p>
      <p className="mt-1 text-xs text-amber-800">{next_steps}</p>
      <button onClick={onDismiss} aria-label="Dismiss" className="absolute right-2 top-2 opacity-60 hover:opacity-100">
        <X className="h-4 w-4" aria-hidden />
      </button>
    </div>
  );
}
```

> z-index: `z-[1100]` — must be ABOVE the disclaimer (`z-1000` per CONTEXT D-07) per RESEARCH §6. CONVENTIONS.md says no decorative docstrings — skip the `/** */` block.

---

### `app/web/src/components/ui/Toast.test.tsx` (new — vitest + @testing-library/react)

**Analog:** `app/web/src/components/FindingCards.test.tsx` (lines 1-21).

**Imports + describe/it shape** (FindingCards.test.tsx:1-6):
```tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FindingCards } from "./FindingCards";
import type { Variant, ExplainResponse } from "../types/api";
```

**Render + assertion pattern** (FindingCards.test.tsx:23-34):
```tsx
describe("FindingCards", () => {
  it("renders variant gene name and position", () => {
    const mockOnExplain = vi.fn();
    render(
      <FindingCards
        variants={mockVariants}
        explanations={{}}
        onExplain={mockOnExplain}
      />
    );
    expect(screen.getByText("BRCA1")).toBeTruthy();
  });
```

**Click-handler test** (FindingCards.test.tsx:51-65):
```tsx
it("explain button is present and clickable", async () => {
  const mockOnExplain = vi.fn();
  const user = userEvent.setup();
  render(<FindingCards variants={mockVariants} explanations={{}} onExplain={mockOnExplain} />);
  const btn = screen.getByRole("button", { name: /explain locally/i });
  expect(btn).toBeTruthy();
  await user.click(btn);
  expect(mockOnExplain).toHaveBeenCalledWith("var-test-001");
});
```

> For Toast auto-dismiss test: use `vi.useFakeTimers()` + `vi.advanceTimersByTime(8000)` (vitest convention; not exercised in repo yet but standard pattern). Assert `role="status"` via `screen.getByRole("status")`. Assert no stack-trace string by passing `next_steps="Lost connection — retrying."` and asserting NO `Error:` substring in DOM.

---

### `app/web/src/hooks/useSampleNameMasking.ts` (new — hook, event-driven)

**Analog:** `app/web/src/hooks/useUploadProgress.ts` (only existing hook; same `React.useState` + `React.useCallback` + `React.useEffect` shape).

**React import + state convention** (useUploadProgress.ts:1-2 + 20-22):
```ts
import React from "react";
import type { UploadEvent, UploadProgress } from "../types/api";

// …

export function useUploadProgress(uploadId?: string): UploadProgress | null {
  const [state, setState] = React.useState<UploadProgress | null>(null);
```

> Note: project convention is `React.useState` (qualified), not destructured `import { useState }`. Confirmed by CONVENTIONS.md §TS/React.

**Cleanup-on-unmount pattern** (useUploadProgress.ts:55-58):
```ts
return () => {
  es.close();
};
```

**Recommended hook shape (per RESEARCH.md §7 + CONTEXT D-08):**
```ts
import React from "react";

const KEY = "helixarchive.sample-names-revealed";

export function useSampleNameMasking() {
  const [revealed, setRevealed] = React.useState<boolean>(() => {
    try { return sessionStorage.getItem(KEY) === "1"; } catch { return false; }
  });

  const toggle = React.useCallback(() => {
    setRevealed((prev) => {
      const next = !prev;
      try { sessionStorage.setItem(KEY, next ? "1" : "0"); } catch { /* private mode */ }
      return next;
    });
  }, []);

  const displayName = React.useCallback(
    (real: string, idx: number) => (revealed ? real : `Sample ${idx + 1}`),
    [revealed]
  );

  return { isMasked: !revealed, toggle, displayName };
}
```

> The `try/catch` around sessionStorage is REQUIRED — Safari private mode throws on `setItem` (RESEARCH §7, WebKit Bug 157010). Hook must degrade silently to in-memory-only.

---

### `tests/test_egress_invariants.py` (new — source-grep + telemetry banlist)

**Analog:** `tests/test_architectural_invariants.py` (verbatim shape — pathlib + substring; same `_REPO_ROOT` resolution).

**Module convention + repo-root resolution** (test_architectural_invariants.py:1-10):
```python
"""Architectural invariant tests — enforce Truth-Explanation layer boundary (REQ AI-08, Phase 3).

Phase 5 (TEST-04) wires this into the test suite; Phase 3 ships it so the invariant is locked.
"""
from pathlib import Path


# Resolve repo root regardless of test-runner invocation CWD (matches app/core/config.py:5 pattern).
_REPO_ROOT = Path(__file__).resolve().parents[1]
_AI_MODULE = _REPO_ROOT / "app" / "core" / "ai.py"
```

**Substring-grep assertion shape** (test_architectural_invariants.py:13-25):
```python
def test_ai_does_not_import_database():
    """REQ AI-08: app/core/ai.py MUST NOT import the database module."""
    source = _AI_MODULE.read_text(encoding="utf-8")
    assert "from app.core.database" not in source, (
        "REQ AI-08 violation: app/core/ai.py imports the database module. "
        "Truth Layer (database.py) and Explanation Layer (ai.py) must stay separate."
    )
```

**Anchored-regex pattern (per RESEARCH.md §3 — for D-15 egress lint):**
```python
import re

# Catches: `import httpx`, `from httpx import …`, `import httpx as hx`
# Lazy-import-inside-function form: leading [ \t]* permits indented imports.
PATTERN = re.compile(r"^[ \t]*(?:import\s+httpx|from\s+httpx)\b", re.MULTILINE)
```

**Verified surface (RESEARCH §3):** the only legitimate match is `app/core/ai.py:204` (lazy `import httpx` inside `ollama_status`). `app/core/ai.py:204-206`:
```python
def ollama_status() -> dict[str, Any]:
    try:
        import httpx

        response = httpx.get(f"{DEFAULT_OLLAMA_BASE_URL}/api/tags", timeout=2.5)
```

**Banlist substring scan (D-16) — recommended shape:**
```python
_BANNED_TELEMETRY = (
    "sentry-sdk", "opentelemetry", "posthog", "mixpanel", "analytics-python",
    "segment-analytics", "amplitude", "google-analytics", "gtag",
    "@sentry/", "@datadog/", "@vercel/analytics",
)

def test_no_telemetry_packages():
    requirements = (_REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")
    package_json = (_REPO_ROOT / "app" / "web" / "package.json").read_text(encoding="utf-8")
    found = [pkg for pkg in _BANNED_TELEMETRY if pkg in requirements or pkg in package_json]
    assert not found, f"Banned telemetry packages present: {found!r}"
```

> Pattern reuse: `_REPO_ROOT = Path(__file__).resolve().parents[1]` is the canonical resolution — copied verbatim from test_architectural_invariants.py:9 and test_dal.py:19.

---

### `tests/test_main_startup.py` (new — PLAT-07 EADDRINUSE catch)

**Analog:** `tests/test_routes_api.py` (mocking convention only — TestClient is NOT used because we're testing `uvicorn.run`, not request-handling).

**`unittest.mock.patch` convention** (test_routes_api.py:21):
```python
from unittest.mock import MagicMock, patch
```

**Mock-where-it-is-used rule** (test_routes_api.py:14-18):
```python
# Mock namespace note: routes.py uses 'from app.core.upload import copy_with_size_cap'
# and 'from app.core.database import get_variant' — so mocks must target
# 'app.api.routes.copy_with_size_cap' and 'app.api.routes.get_variant', NOT the
# source-module paths (standard Python mock "patch where it is used" rule).
```

> CRITICAL for D-13 test: `main.py:5` does `import uvicorn`, then `main.py:116` calls `uvicorn.run(...)`. Mock target is `main.uvicorn.run`, NOT `uvicorn.run` directly.

**Recommended test shape (per RESEARCH §5 + CONTEXT D-13):**
```python
"""Tests for main.py startup behavior — PLAT-07 port-collision catch."""
import errno
from unittest.mock import patch

import pytest


def test_port_collision_message(capsys):
    """OSError(errno=EADDRINUSE) from uvicorn.run must produce stderr message + exit 1."""
    fake_oserror = OSError(errno.EADDRINUSE, "Address already in use")
    with patch("main.uvicorn.run", side_effect=fake_oserror):
        with pytest.raises(SystemExit) as exc_info:
            import main as main_module  # noqa: PLC0415
            # Trigger the __main__ guard manually (the import-time guard is `if __name__ == "__main__"`)
            main_module._serve()  # see implementation pattern below
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "Port" in captured.err and "already in use" in captured.err
```

> The current `main.py:115-116` runs uvicorn at module-import time only when `__name__ == "__main__"`. To make D-13 testable, planner extracts the body into a `_serve()` function, leaving the `__main__` guard as a one-line `_serve()` call. This is the standard refactor pattern for testable startup paths.

**Recommended main.py refactor (per CONTEXT D-13 + RESEARCH §5):**
```python
def _serve() -> None:
    import errno
    port = int(os.environ.get("PORT", "3003"))
    try:
        uvicorn.run("main:app", host="127.0.0.1", port=port, reload=False)
    except OSError as exc:
        if exc.errno in (errno.EADDRINUSE, 48, 98):
            print(
                f"Port {port} already in use — set PORT=… or stop the other process.",
                file=sys.stderr,
            )
            sys.exit(1)
        raise


if __name__ == "__main__":
    _serve()
```

> The `print(..., file=sys.stderr)` is the SECOND documented exception to the no-print rule (CONTEXT D-13 + CLAUDE.md §Conventions). Update the existing exception list comment in `main.py:75-77` to cite both.

---

### `tests/test_path_invariants.py` (new — PLAT-10 path-rewrite audit)

**Analog:** `tests/test_architectural_invariants.py` (same pathlib + substring shape).

> Per RESEARCH.md §Test Strategy + CONTEXT D-14: PLAT-10 unification is "manual review during plan-check; no automated test (over-engineering)". File enumeration would be brittle. **Planner may skip this file entirely** — the unification audit is a doc-and-grep task, not a runtime invariant. If planner DOES create it, mirror `test_architectural_invariants.py` exactly with one new assertion: `_safe_relative` (or `safe_relative`) is defined exactly once across the repo.

**Recommended shape (if created):**
```python
"""Path-rewrite invariant tests — REQ PLAT-10."""
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]


def test_safe_relative_defined_only_in_paths_module():
    """PLAT-10: only app/core/paths.py defines `_safe_relative` / `safe_relative`."""
    found = []
    for py in (_REPO_ROOT / "app").rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        if "def _safe_relative" in text or "def safe_relative" in text:
            found.append(py.relative_to(_REPO_ROOT))
    assert len(found) == 1 and found[0] == Path("app/core/paths.py"), (
        f"Expected exactly one definition in app/core/paths.py, found: {found!r}"
    )
```

---

### `scripts/verify-clean-install.sh` (new — DELV-01)

**Analog:** No codebase analog. The closest convention is the `Makefile` `install` + `test` targets:

```makefile
install:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt
	.venv/bin/pip install -r requirements-dev.txt
	cd app/web && npm install

build:
	cd app/web && npm run build

test:
	.venv/bin/python -m pytest tests/ -v
	cd app/web && npm run test
```

> The Makefile uses `.venv/` (not `.venv-verify/`); verify-clean-install.sh MUST use a temp venv per RESEARCH §Threat Model ("Script must `python3 -m venv .venv-verify` to a temp dir, not reuse `.venv`").

**Recommended script shape (per CONTEXT D-19):**
```bash
#!/usr/bin/env bash
set -euo pipefail

# Use a dedicated venv to avoid polluting the developer's existing .venv.
VERIFY_VENV=".venv-verify"
trap "rm -rf $VERIFY_VENV" EXIT

python3 -m venv "$VERIFY_VENV"
"$VERIFY_VENV/bin/pip" install -r requirements.txt

cd app/web
npm install
npm run build
cd ../..

# Background the server, curl health, kill.
"$VERIFY_VENV/bin/python" main.py &
SERVER_PID=$!
trap "kill $SERVER_PID 2>/dev/null; rm -rf $VERIFY_VENV" EXIT

# Wait for bind (the ONLY allowed sleep — server startup is async).
sleep 2

curl -fsS http://127.0.0.1:3003/api/health | python3 -c "
import json, sys
body = json.load(sys.stdin)
required = {'ok', 'disclaimer', 'version', 'git_sha', 'started_at', 'build_id'}
missing = required - body.keys()
if missing:
    print(f'Missing health fields: {missing}', file=sys.stderr)
    sys.exit(1)
print('OK: 6-field health shape verified')
"
```

> Skip the `grep -i compil` step per RESEARCH §9 — cp314 wheels are confirmed for every D-17 pin. The absence of failing wheel installs is the proof.

---

## MODIFIED Files — Surrounding Patterns to Preserve

### `app/core/vcf_parser.py`

**Logger pattern** (vcf_parser.py:1-15):
```python
import gzip
import json
import logging
import math
import uuid
from pathlib import Path
from typing import Any, Iterator

import duckdb

from app.core.annotators import BaseAnnotator, DefaultAnnotator
from app.core.config import DATA_DIR, DB_PATH
from app.core.database import update_upload_status

logger = logging.getLogger(__name__)
```

**`_row_to_params` info_json fold pattern** (vcf_parser.py:31-54) — D-01/D-02 extends with `_alt_class` / `_alt_span`:
```python
def _row_to_params(row: dict) -> list:
    info_dict = dict(row.get("info", {}))  # shallow copy — do not mutate caller's dict

    # D-01: Inject FORMAT + samples into info_json under reserved keys
    if "format" in row:
        info_dict["_format"] = row["format"]
    if "samples" in row:
        info_dict["_samples"] = row["samples"]

    return [
        row["variant_id"],
        # …
        json.dumps(info_dict, sort_keys=True),
    ]
```

> Phase 6 D-01 extends this fold by adding two more reserved-underscore keys before the `return`:
> ```python
> if "_alt_class" in row:
>     info_dict["_alt_class"] = row["_alt_class"]
> if "_alt_span" in row:
>     info_dict["_alt_span"] = row["_alt_span"]
> ```

**Header-line capture pattern in `iter_vcf_records`** (vcf_parser.py:188-208) — D-03 extends to also capture `##INFO=` lines:
```python
def iter_vcf_records(file_path: Path) -> Iterator[dict[str, Any]]:
    opener = gzip.open if file_path.suffix == ".gz" else open
    saw_header = False
    sample_names: list[str] = []
    with opener(file_path, "rt", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            if line.startswith("##"):
                continue              # ← D-03: branch here on `line.startswith("##INFO=")` to populate info_types
            if line.startswith("#CHROM"):
                # D-03: Capture sample names from header for parse_vcf_line
                sample_names = line.split("\t")[9:]
                saw_header = True
                continue
            if line.startswith("#"):
                continue
            if not saw_header:
                raise VCFParseError("VCF header row '#CHROM' was not found before records.")
            yield parse_vcf_line(line, sample_names=sample_names or None)
```

**parse_qual + math.isfinite pattern** (vcf_parser.py:250-259) — D-03 typed-INFO Float coercion REUSES this filter:
```python
def parse_qual(value: str) -> float | None:
    if value in {"", "."}:
        return None
    try:
        result = float(value)
        # D-04: Coerce non-finite floats (nan, +inf, -inf) to None.
        # Non-finite values break JSON serialization and DuckDB DOUBLE semantics.
        return result if math.isfinite(result) else None
    except ValueError:
        return None
```

**Transactional ingest pattern** (vcf_parser.py:84-185) — D-06 counter-persistence rides INSIDE the same transaction (atomic with variant insert / rollback). Key surfaces to preserve:
- Line 87: `con.execute("BEGIN TRANSACTION")`
- Line 90: `con.execute("DELETE FROM variants WHERE upload_id = ?", [upload_id])` — idempotent re-ingest
- Line 143: `con.execute("COMMIT")` — D-06 inserts `con.execute("UPDATE uploads SET diagnostics_json = ?::JSON WHERE upload_id = ?", [json.dumps(counters), upload_id])` BEFORE this line
- Line 158-167: ROLLBACK on exception with `_safe_relative(file_path)` in log message
- Line 175-179: `next_steps=` parameter sets the user-facing copy. D-05 truncated-gzip path uses `next_steps="File appears truncated. Re-download and retry."`

**Delete the local `_safe_relative`** (vcf_parser.py:57-61) — replace with `from app.core.paths import safe_relative` import at top.

---

### `app/core/database.py`

**DDL idempotency pattern** (database.py:38-92) — D-06 ALTER TABLE follows this shape:
```python
def initialize_database() -> None:
    ensure_local_storage()
    with get_connection() as con:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS uploads (
                upload_id VARCHAR PRIMARY KEY,
                filename VARCHAR NOT NULL,
                status VARCHAR NOT NULL,
                # …
                next_steps VARCHAR,
                created_at TIMESTAMP DEFAULT now(),
                completed_at TIMESTAMP
            )
            """
        )
```

**ALTER TABLE shape (per RESEARCH §4 + CONTEXT D-06):**
```python
# After existing CREATE TABLE blocks, before schema_meta seed (database.py:110):
con.execute("ALTER TABLE uploads ADD COLUMN IF NOT EXISTS diagnostics_json TEXT DEFAULT '{}'")
# Bump schema_version idempotently
con.execute("UPDATE schema_meta SET schema_version = 2 WHERE schema_version = 1")
```

> RESEARCH §4 + Assumption A4: do NOT gate the ALTER on `schema_version = 1` — `IF NOT EXISTS` is idempotent across all three startup states (fresh / v1 / v2). DuckDB ≥ 0.9 supports this clause.

**Existing schema_meta refuse-to-start pattern** (database.py:110-135) — D-06 does NOT trigger this path; PLAT-01 is for DuckDB **library** version mismatches only. Preserve verbatim:
```python
        # PLAT-01 + D-03: read schema_meta, seed if absent (brownfield), refuse on mismatch.
        rows = con.execute("SELECT schema_version, duckdb_version_at_create FROM schema_meta LIMIT 1").fetchall()

        if not rows:
            con.execute("INSERT INTO schema_meta (schema_version, duckdb_version_at_create) VALUES (?, ?)", [1, duckdb.__version__])
            logger.warning("Seeded schema_meta for pre-versioning database. Future mismatches will refuse to start per PLAT-01.")
        else:
            stored_version = rows[0][1]
            if _major_minor(stored_version) != _major_minor(duckdb.__version__):
                raise DatabaseVersionError(...)
```

**`update_upload_status` extension pattern** (database.py:149-184) — D-06 may add a `diagnostics_json` kwarg following the same `if X is not None: assignments.append(...)` shape:
```python
def update_upload_status(
    upload_id: str,
    status: str,
    *,
    processed_variants: int | None = None,
    high_impact_variants: int | None = None,
    total_variants: int | None = None,
    error_message: str | None = None,
    next_steps: str | None = None,
) -> None:
    assignments = ["status = ?"]
    params: list[Any] = [status]
    if processed_variants is not None:
        assignments.append("processed_variants = ?")
        params.append(processed_variants)
    # … repeat for each new kwarg …
```

> D-06 alternative: write `diagnostics_json` from inside `process_vcf_file` directly via the long-lived `con` (atomic with variant insert), NOT through `update_upload_status` (which uses a separate short-lived connection per `get_connection()`). The transactional path is correct.

---

### `app/api/routes.py`

**Plain dict[str, Any] return pattern** (routes.py:31-40 — D-10 surfacing source):
```python
@router.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "disclaimer": RESEARCH_DISCLAIMER,
        "version": VERSION,
        "git_sha": GIT_SHA,
        "started_at": STARTED_AT,
        "build_id": BUILD_ID,
    }
```

**`/api/diagnostics` extension pattern** (routes.py:128-146 — D-06 extends additively):
```python
@router.get("/diagnostics")
def diagnostics() -> dict[str, Any]:
    uploads = list_uploads()
    return {
        "ollama": ollama_status(),
        "storage": storage_stats(),
        "uploads": uploads,
        "errors": [
            {
                "upload_id": row["upload_id"],
                "filename": row["filename"],
                "what_went_wrong": row.get("error_message"),
                "next_steps": row.get("next_steps") or "No action needed. The latest processing state is informational.",
            }
            for row in uploads
            if row.get("status") == "failed"
        ],
    }
```

> D-06 extension: add `recent_uploads` field (or fold into existing `uploads` list with per-row `diagnostics` key). Per CONTEXT specifics §`/api/diagnostics` backward compat: additive only; existing TS consumers parse cleanly.

---

### `main.py`

**Lifespan + deliberate-print exception** (main.py:70-79):
```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        initialize_database()
    except DatabaseVersionError as exc:
        # Deliberate print to stderr: the refuse-to-start message must land ABOVE
        # uvicorn's auto-logged traceback. logger.critical() lands BELOW it.
        # This is the single documented exception to the no-print rule (CLAUDE.md §Conventions).
        print(str(exc), file=sys.stderr)
        raise
```

> D-13 adds the SECOND documented exception (port-collision catch). Update this comment block to cite both:
> ```python
>         # ... single documented exception to the no-print rule (CLAUDE.md §Conventions).
>         # See also _serve() below for the second documented exception (PLAT-07 EADDRINUSE catch).
> ```

**Existing uvicorn.run** (main.py:115-116) — D-13 wraps in try/except `OSError` with errno match:
```python
if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=3003, reload=False)
```

> See `tests/test_main_startup.py` recommended-shape section above for the full refactor pattern.

---

### `app/web/src/main.tsx`

**DISCLAIMER constant** (main.tsx:11):
```tsx
const DISCLAIMER = "For Research and Educational Use Only. Not for Clinical or Diagnostic Use.";
```

**Current footer rendering** (main.tsx:178-180) — D-07 RELOCATES this from `<footer>` to a `position: fixed` overlay (keep the constant):
```tsx
      <footer className="sticky bottom-0 border-t border-border bg-white/95 px-4 py-3 text-center text-xs font-medium text-amber-800 backdrop-blur">
        {DISCLAIMER}
      </footer>
```

> D-07 replacement: render disclaimer + watermark as siblings of `<main>`, both with `position: fixed`, `pointer-events: none`, and the CSS spec from CONTEXT D-07. Keep constant; relocate render.

**DiagnosticsView extension target** (main.tsx:296-352) — D-10 adds three blocks before the existing `<section>` for Ollama:
- Block 1: build metadata strip from `/api/health` (`version`, `git_sha`, `started_at`, `build_id`)
- Block 2: per-upload parser counters from `recent_uploads[].diagnostics`
- Block 3: existing Ollama section stays untouched

**Section rendering shape to copy** (main.tsx:303-309):
```tsx
<section className="rounded-lg border border-border bg-white p-5">
  <h2 className="text-lg font-semibold">Ollama Connection</h2>
  <p className="mt-2 text-sm text-muted-foreground">{diagnostics.ollama.base_url}</p>
  <div className={`mt-4 rounded-md p-4 text-sm ${diagnostics.ollama.ok ? "bg-emerald-50 text-emerald-900" : "bg-amber-50 text-amber-900"}`}>
    {diagnostics.ollama.ok ? `Connected. Models: ${diagnostics.ollama.models?.join(", ") || "none listed"}` : diagnostics.ollama.error}
  </div>
</section>
```

**Refresh fetch pattern** (main.tsx:24-60) — D-10 may add `fetch("/api/health", opts)` to the Promise.allSettled list. Preserve `AbortController` and the "fulfilled-only update" guard:
```tsx
const results = await Promise.allSettled([
  fetch("/api/uploads", opts).then((r) => { /* … */ }),
  fetch(`/api/variants${uploadParams}…`, opts).then((r) => { /* … */ }),
  // … add: fetch("/api/health", opts).then(...)
]);

// Per D-15: only update state if the fetch succeeded.
if (results[0].status === "fulfilled") setUploads(results[0].value.uploads ?? []);
```

---

### `app/web/src/types/api.ts`

**Hand-maintained type extension pattern** (api.ts:1-44) — D-11 adds new fields:
```typescript
export type UploadStatus = {
  upload_id: string;
  filename: string;
  status: "queued" | "processing" | "completed" | "failed" | "corrupted";
  total_variants: number;
  processed_variants: number;
  high_impact_variants: number;
  error_message?: string | null;
  next_steps?: string | null;          // ← already present (Plan 02-02 added it)
  created_at: string;
  completed_at?: string | null;
};

export type Variant = {
  variant_id: string;
  upload_id: string;
  chrom: string;
  pos: number;
  // …
  is_high_impact: boolean;
  info_json?: unknown;                 // ← D-11 typing of nested keys: `info_json?: { _alt_class?: string; _alt_span?: number; _samples?: …; } | unknown;`
};
```

**Diagnostics type extension target** (api.ts:52-74) — D-11 adds `recent_uploads[].diagnostics: Record<string, number>`:
```typescript
export type Diagnostics = {
  ollama: { /* … */ };
  storage: { /* … */ };
  uploads: UploadStatus[];             // ← D-11 may augment uploads[i] with `diagnostics?: Record<string, number>`
  errors: { /* … */ }[];
};
```

> Per RESEARCH §Open Question 3: DuckDB column default is `'{}'`, so the field is never `null` in practice. Recommend simplifying to non-nullable `Record<string, number>` rather than `Record<string, number> | null`.

---

### `requirements.txt`

**Current state** (full file, 7 lines):
```
duckdb>=0.10.0
fastapi>=0.110.0
httpx>=0.27.0
litellm>=1.35.0
python-multipart>=0.0.9
sse-starlette>=2,<4
uvicorn[standard]>=0.27.0
```

**D-17 target rewrite (verbatim from CONTEXT.md):**
```
fastapi>=0.115,<1.0
uvicorn[standard]>=0.30,<1.0
duckdb>=1.4,<2
litellm>=1.80,<2
httpx>=0.27,<1.0
python-multipart>=0.0.9
sse-starlette>=2,<4
```

> RESEARCH §9 confirms cp314 wheels exist for all 7 pins.

---

### `app/web/package.json`

**Current dependencies block** (package.json:12-22):
```json
"dependencies": {
  "@vitejs/plugin-react": "^4.2.1",
  "class-variance-authority": "^0.7.0",       ← DELETE this line (D-18)
  "clsx": "^2.1.0",
  "lucide-react": "^0.468.0",
  "tailwind-merge": "^2.2.0",
  "tailwindcss-animate": "^1.0.7",
  "vite": "^5.0.12",
  "react": "^18.2.0",
  "react-dom": "^18.2.0"
},
```

> D-18: delete one line; run `npm install` to regenerate `package-lock.json` (RESEARCH §8). No source impact — verified via grep that nothing imports CVA.

---

### `tests/test_architectural_invariants.py` — extend with D-12 zero-print

**Existing module-level constants** (test_architectural_invariants.py:5-10):
```python
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_AI_MODULE = _REPO_ROOT / "app" / "core" / "ai.py"
```

**D-12 extension shape:**
```python
_BACKEND_SOURCES = [
    p for p in (_REPO_ROOT / "app").rglob("*.py")
    if "__pycache__" not in p.parts and p.name != "__init__.py"
]


def test_no_print_in_backend_sources():
    """REQ PLAT-06: no print() calls in app/core or app/api source.

    main.py is the documented exception (refuse-to-start stderr-print +
    PLAT-07 EADDRINUSE stderr-print). It is not under app/, so the walk excludes it.
    """
    import re
    pattern = re.compile(r"^\s*print\(", re.MULTILINE)
    offenders = []
    for path in _BACKEND_SOURCES:
        text = path.read_text(encoding="utf-8")
        matches = pattern.findall(text)
        if matches:
            offenders.append((path.relative_to(_REPO_ROOT), len(matches)))
    assert not offenders, (
        f"PLAT-06 violation: print() calls found in backend sources: {offenders!r}. "
        f"Use logger.* instead. Documented exception is main.py (not in walk)."
    )
```

---

### `tests/test_parser_edge_cases.py` — extend with new tests

**Inline VCF fixture pattern** (test_parser_edge_cases.py:18-24):
```python
def _make_vcf_line(alt: str, qual: str = "60", info: str = ".") -> str:
    return f"chr1\t1000\t.\tA\t{alt}\t{qual}\tPASS\t{info}"


def _parse_line(line: str) -> dict:
    from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
    return parse_vcf_line(line)
```

**Lazy-import-in-test convention** (test_parser_edge_cases.py:23-24, 56, 83):
```python
from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
```

> The `# noqa: PLC0415` (lazy-import-in-function) comment is a project-standard convention. Phase 6 new tests should follow this pattern when importing from `app.core.vcf_parser`.

**Truncated-gzip fixture (existing — test_parser_edge_cases.py:122-150) — extend per D-05:**
```python
def test_truncated_gzip_raises_or_marks_failed(tmp_path: Path):
    """A truncated gzip file must raise (EOFError / zlib.error), not silently succeed."""
    from app.core.vcf_parser import iter_vcf_records  # noqa: PLC0415

    vcf_content = (
        b"##fileformat=VCFv4.2\n"
        b"#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        b"chr1\t1000\t.\tA\tT\t60\tPASS\t.\n"
    )
    gz_path = tmp_path / "truncated.vcf.gz"
    with gzip.open(str(gz_path), "wb") as fh:
        fh.write(vcf_content)

    # Remove last 4 bytes to corrupt the gzip end-of-stream marker.
    with open(gz_path, "r+b") as fh:
        fh.seek(-4, 2)
        fh.truncate()

    import zlib  # noqa: PLC0415
    with pytest.raises((EOFError, zlib.error, Exception)) as exc_info:
        list(iter_vcf_records(gz_path))
```

> Phase 6 D-05 STRENGTHENS this — instead of `pytest.raises`, the new contract is "marks upload `failed` with `next_steps='File appears truncated. Re-download and retry.'`". The test moves from `iter_vcf_records` raise-check to a `process_vcf_file` integration test in `test_dal.py`.

---

### `tests/test_dal.py` — extend with `diagnostics_json` test

**Source-inspection convention** (test_dal.py:19-21):
```python
_REPO_ROOT = Path(__file__).resolve().parents[1]
_DATABASE_MODULE = _REPO_ROOT / "app" / "core" / "database.py"
_VCF_PARSER_MODULE = _REPO_ROOT / "app" / "core" / "vcf_parser.py"
```

**Source-grep assertion pattern** (test_dal.py:51-62):
```python
def test_idempotent_ingest_delete_where_upload_id():
    source = _VCF_PARSER_MODULE.read_text(encoding="utf-8")
    assert "DELETE FROM variants WHERE upload_id = ?" in source, (
        "REQ TEST-02 violation: …"
    )
```

**`_row_to_params` integration test pattern** (test_dal.py:108-124):
```python
def test_info_json_roundtrip_format_samples():
    """_row_to_params must inject _format/_samples into info_json (D-01 invariant)."""
    import json as _json  # noqa: PLC0415
    from app.core.vcf_parser import _row_to_params  # noqa: PLC0415
    row = {
        "variant_id": "test-v1",
        # …
        "qual": 60.0,
```

> Phase 6 D-06 adds a parallel test for `diagnostics_json` persistence — same `_REPO_ROOT.read_text` source-grep + an integration-style ingest-and-readback assertion.

---

## Shared Patterns

### Logger convention
**Source:** every module under `app/core/` and `app/api/` (verified 7/9; the rest fall under D-12 enforcement)
**Apply to:** all new Python modules (`paths.py`, new tests)
```python
import logging

logger = logging.getLogger(__name__)
```

### `_REPO_ROOT` resolution
**Source:** `tests/test_architectural_invariants.py:9`, `tests/test_dal.py:19`, `app/core/config.py:5`
**Apply to:** every new source-grep test (`test_egress_invariants.py`, `test_path_invariants.py`)
```python
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
```

### Lazy-import in tests + `# noqa: PLC0415`
**Source:** `tests/test_parser_edge_cases.py:23, 56, 83, 124`
**Apply to:** all new backend tests importing `app.core.*` modules
```python
from app.core.vcf_parser import parse_vcf_line  # noqa: PLC0415
```

### `dict[str, Any]` API responses (no Pydantic)
**Source:** `app/api/routes.py:31, 43, 77, 82, 90, 109, 114, 128`
**Apply to:** any modified route handler
```python
@router.get("/path")
def handler() -> dict[str, Any]:
    return {"key": value}
```

### Hand-maintained TS types — additive extension only
**Source:** `app/web/src/types/api.ts` (whole file)
**Apply to:** all D-11 type changes
- New fields are added with `?: T | null` for optional/nullable.
- No Pydantic / OpenAPI codegen (CLAUDE.md hard rule).

### React hook convention
**Source:** `app/web/src/hooks/useUploadProgress.ts`
**Apply to:** `useSampleNameMasking.ts`
- `import React from "react"` (default import, qualified usage as `React.useState`).
- `React.useState` / `React.useCallback` / `React.useEffect` (NOT destructured).
- Cleanup return from `useEffect`.

### Vitest + RTL test convention
**Source:** `app/web/src/components/FindingCards.test.tsx`
**Apply to:** `Toast.test.tsx`, `useSampleNameMasking.test.ts`, `DiagnosticsView.test.tsx`
```tsx
import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
```

### Error toast `next_steps` contract
**Source:** `app/api/routes.py:128-146` (`/api/diagnostics` errors[].next_steps), `app/core/vcf_parser.py:175-179` (`update_upload_status(..., next_steps=...)`)
**Apply to:** Toast.tsx — render only `what_went_wrong` + `next_steps`, never `error.stack` or `error.message` (CONTEXT D-09, RESEARCH §Threat Model).

### Idempotent DDL
**Source:** `app/core/database.py:38-93` (every `CREATE … IF NOT EXISTS`)
**Apply to:** D-06 ALTER TABLE — use `ADD COLUMN IF NOT EXISTS` (RESEARCH §4)
```python
con.execute("ALTER TABLE uploads ADD COLUMN IF NOT EXISTS diagnostics_json TEXT DEFAULT '{}'")
```

### Documented `print()` exception
**Source:** `main.py:75-79` (refuse-to-start path)
**Apply to:** any new `print(..., file=sys.stderr)` call (PLAT-07 EADDRINUSE catch is the SECOND such exception per D-13)
```python
# Deliberate print to stderr: the refuse-to-start message must land ABOVE
# uvicorn's auto-logged traceback. logger.critical() lands BELOW it.
# This is the [Nth] documented exception to the no-print rule (CLAUDE.md §Conventions).
print(str(exc), file=sys.stderr)
```

### `_safe_relative` import (post-D-14 unification)
**Source (current duplicates):** `app/core/jobs.py:20-24`, `app/core/vcf_parser.py:57-61`
**Apply to (post-D-14):** every callsite that currently has the local def — delete local def, replace with:
```python
from app.core.paths import safe_relative  # or _safe_relative if minimum-churn
```

---

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `scripts/verify-clean-install.sh` | shell script | batch | No bash scripts exist in repo. Use Makefile `install` + `test` targets as conceptual cue (see above). |

---

## Metadata

**Analog search scope:** `app/`, `tests/`, `app/web/src/`, root files (`main.py`, `requirements.txt`, `package.json`, `Makefile`).
**Files scanned:** 23 production sources + 5 existing tests + 4 frontend files = 32 total.
**Pattern extraction date:** 2026-04-25
**Confidence:** HIGH — all analog excerpts are verbatim from the as-built code, line numbers verified.

**Cross-validation against CONTEXT.md `<code_context>` `## Established Patterns`:**
- Phase 5.1 reserved-key fold-into-info_json — verified `_row_to_params` (vcf_parser.py:31-54) folds `_format` / `_samples`. D-01/D-02 extends.
- Phase 5.1 build_info module — verified single-file shape (build_info.py 35 lines total). D-14 `paths.py` mirrors.
- Phase 1 transactional ingest — verified `BEGIN` (line 87) / `COMMIT` (line 143) / `ROLLBACK` (line 160) bracket the variant insert + density populate.
- Phase 4 SSE error-frame contract — `useUploadProgress` hook (lines 29-49) is the SSE consumer surface; D-09 toast hooks into the same `error` event.
- No-pydantic — verified zero `from pydantic` imports in `app/api/routes.py`.
- No-print-except-documented — verified `main.py:78` is the only `print()` in the backend; PLAT-06 lint will catch any regression.
- Toast.tsx component shape — verified `app/web/src/components/ui/` contains only `button.tsx` (one analog); `FindingCards.tsx` is the closest consumer pattern.
- `tailwindcss-animate ^1.0.7` available — verified package.json:18.
- `class-variance-authority` import-zero — verified via grep (CONTEXT D-18).
