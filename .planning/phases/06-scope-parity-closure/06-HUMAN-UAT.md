---
status: partial
phase: 06-scope-parity-closure
source: ["06-VERIFICATION.md"]
started: "2026-04-29T22:35:00Z"
updated: "2026-04-30T00:00:00Z"
---

## Current Test

number: 2
name: DELV-05 end-to-end run-book walk-through
expected: |
  Open http://127.0.0.1:3003 → Upload examples/sample.vcf → wait for completed → click any Finding Card → click Explain → wait for the local-LLM summary → click Diagnostics tab → confirm parser counters and build metadata render. All 7 steps succeed without intervention.
awaiting: user response

## Tests

### 1. DELV-01 clean-checkout install on a real clean machine
expected: python3 -m venv .venv → .venv/bin/pip install -r requirements.txt → cd app/web && npm install && npm run build → .venv/bin/python main.py succeeds without compiler toolchain; /api/health returns 200 with 6 fields. Verifies both the dep pins (DELV-02) and the absence of pysam/vcfpy compile path. Fast path: run scripts/verify-clean-install.sh on a clean OS image.
result: issue
reported: "Ran scripts/verify-clean-install.sh on the dev machine (fast path). Steps 1-4 succeeded — .venv-verify/ created, pip install completed without compiler invocation (only harmless pip cache-deserialize warnings), npm install + npm run build clean (1587 modules → 187 KB JS / 59 KB gzipped). Step 5 failed: curl to http://127.0.0.1:3003/api/health returned 'Couldn't connect to server' — main.py background process had not yet bound port 3003 when the 2-second sleep elapsed. Cold-start lifespan runs initialize_database + reconcile + verify + sweep before uvicorn.run, exceeding 2s on a fresh venv (cold imports). Script exits 1."
severity: major
fast_path_status: partial — install + build verified; bind-and-health step requires a longer wait or poll-loop
clean_machine_status: not yet tested

### 2. DELV-05 end-to-end run-book walk-through
expected: Open http://127.0.0.1:3003 → Upload examples/sample.vcf → wait for completed → click any Finding Card → click Explain → wait for the local-LLM summary → click Diagnostics tab → confirm parser counters and build metadata render. All 7 steps succeed without intervention.
result: [pending]

### 3. UI-09 sample-name masking live integration
expected: On a real multi-sample VCF, the sample-keyed values displayed in the Variant detail panel default to 'Sample 1', 'Sample 2', … and a 'Reveal sample names' link toggles them to the real names; close+reopen the tab and they default-mask again. Note: the hook exists with passing unit tests but is NOT yet consumed by any rendering component — accepting this UAT confirms the v1 deferral; rejecting opens a follow-on phase to wire `useSampleNameMasking().displayName` into FindingCards.
result: [pending]

### 4. UI-10 error toast live integration on a real polling failure
expected: Force a server-side failure (e.g. stop the server mid-upload) and confirm the SPA renders the in-house Toast in top-right with the server's `next_steps` field as the body — no Error: prefix, no stack frames, dismissible via X button, auto-dismisses after 8s. Note: Toast component exists with passing unit tests but is NOT yet imported by any consumer — accepting confirms the v1 deferral; rejecting opens a follow-on phase to wire Toast into useUploadProgress's error path.
result: [pending]

### 5. UI-07 disclaimer + UI-08 watermark visual UAT in light + dark Tailwind themes
expected: Disclaimer text legible at the bottom-center; Prometheus watermark subtle in bottom-right at 30% opacity; both overlays do not intercept clicks on real screens (verify by clicking through underlying SPA buttons that sit below the overlay's bounding box).
result: [pending]

## Summary

total: 5
passed: 0
issues: 1
pending: 4
skipped: 0
blocked: 0

## Gaps

- truth: "scripts/verify-clean-install.sh exits 0 in a clean environment after asserting /api/health returns the 6-field JSON shape (DELV-01)."
  status: failed
  reason: "User reported: ran the script on dev machine. Steps 1-4 (venv create, pip install, npm install + build) all PASS. Step 5 fails: 2-second sleep is insufficient for cold-start uvicorn bind on a fresh .venv-verify (lifespan does initialize_database + reconcile + verify + sweep before uvicorn.run). curl returns 'Couldn't connect to server'; script exits 1."
  severity: major
  test: 1
  artifacts:
    - path: "scripts/verify-clean-install.sh:35"
      issue: "sleep 2 too short for cold-start lifespan + uvicorn bind"
  missing:
    - "Replace `sleep 2` with a poll-loop that retries curl /api/health every 1s for up to 15s, falling through on first 200 OR exiting 1 with timeout message."
    - "Optional: add a banner echo when the server becomes ready (e.g. 'Server bound after Ns')."
