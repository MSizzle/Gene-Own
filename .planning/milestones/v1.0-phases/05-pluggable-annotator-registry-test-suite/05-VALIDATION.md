---
phase: 5
slug: pluggable-annotator-registry-test-suite
status: complete
nyquist_compliant: true
wave_0_complete: true
created: 2026-04-24
updated: 2026-05-05
note: "Frontmatter flipped during /gsd-audit-milestone v1.0 close. Wave 0 fully landed: registry tests + parser edge cases + DAL + routes + vitest UI suites — 95+13 tests green."
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Scaffolded from template; populated by gsd-planner based on Validation Architecture section in 05-RESEARCH.md.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x (backend) + vitest 1.3.x (frontend) |
| **Config file** | none for pytest (defaults); `app/web/vitest.config.ts` for vitest |
| **Quick run command** | `.venv/bin/python -m pytest tests/ -v` + `cd app/web && npm run test` |
| **Full suite command** | `make test` (repo-root Makefile, runs both) |
| **Estimated runtime** | ~2–5 seconds (offline; no Ollama, no network) |

---

## Sampling Rate

- **After every task commit:** Run quick-run command for the modified subject (pytest file or vitest file).
- **After every plan wave:** Run `make test` full suite.
- **Before `/gsd-verify-work`:** `make test` must exit 0.
- **Max feedback latency:** < 5 seconds.

---

## Per-Task Verification Map

*Populated by gsd-planner after PLAN.md creation. Each task must have an automated verify command unless Wave 0 dependency or Manual-Only below.*

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| TBD | TBD | TBD | TEST-01..06, DELV-03 | TBD | TBD | unit/integration | TBD | ⬜ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Wave 0 installs infrastructure before tests can run:

- [ ] `requirements-dev.txt` — pytest>=8,<9, pytest-anyio, ruff>=0.5
- [ ] `.venv/bin/pip install -r requirements-dev.txt` succeeds
- [ ] `app/web/package.json` devDeps — vitest, @testing-library/react, @testing-library/user-event, @testing-library/jest-dom, jsdom
- [ ] `cd app/web && npm install` succeeds
- [ ] `app/web/vitest.config.ts` — jsdom environment + setup file for jest-dom matchers
- [ ] `app/web/src/test-setup.ts` — imports `@testing-library/jest-dom`
- [ ] Repo-root `Makefile` — `test` target chains pytest + vitest with non-zero propagation

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Clean-checkout install-to-run verification | DELV-01 (Phase 6, not 5) | Requires fresh machine; not Phase 5 scope | Defer to Phase 6 |

*Phase 5 behaviors should all have automated verification — if Manual-Only grows, planner has a gap to close.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter (after plans pass checker)

**Approval:** pending
