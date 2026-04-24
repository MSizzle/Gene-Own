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
