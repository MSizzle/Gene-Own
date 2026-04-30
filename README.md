# HelixArchive

Local-first VCF research dashboard for deterministic genome variant parsing and local-only AI summaries.

For Research and Educational Use Only. Not for Clinical or Diagnostic Use.

## Run

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cd app/web && npm install && npm run build && cd ../..
.venv/bin/python main.py
```

After activating the virtual environment, the final command is:

```bash
python main.py
```

The app listens on `http://127.0.0.1:3003`.

## Local AI

HelixArchive only calls Ollama on `http://localhost:11434` through LiteLLM. The default model is `llama3`.

## Run-book — End-to-end UAT

Verify a clean install end-to-end against a running Ollama server (DELV-05):

1. `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
2. `cd app/web && npm install && npm run build && cd ../..`
3. `.venv/bin/python main.py`
4. Open http://127.0.0.1:3003
5. Click **Upload** → select `examples/sample.vcf` → wait for `completed`
6. Click any Finding Card → click **Explain** → wait for the local-LLM summary
7. Click the **Diagnostics** tab → confirm parser counters and build metadata render

For an automated subset of the install + build + start verification (no browser, no Ollama), run:

```bash
bash scripts/verify-clean-install.sh
```

This script uses a temporary `.venv-verify/` (does not touch your existing `.venv`) and asserts that `/api/health` returns the 6-field JSON shape. It exits non-zero on any failure.
