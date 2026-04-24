# Role: Senior Bio-Informatics & Full-Stack Engineer
# Task: Build "HelixArchive" - A Local-First Genome Research Dashboard

## 1. Project Vision
Build a privacy-first, local-only web application for genomic VCF (Variant Call Format) visualization. 
- Target Audience: Hobbyists and self-researchers.
- Core Value: Deterministic data parsing first, LLM-based explanation second.
- Safety: Research/Education only. Explicit disclaimers required in UI and AI prompts.

## 2. The Tech Stack (Mandatory)
- Backend: FastAPI (Python 3.10+)
- Database: DuckDB (For high-speed genomic data processing)
- AI Layer: LiteLLM (connecting to a local Ollama instance)
- Frontend: React (Vite), Tailwind CSS, shadcn/ui
- Delivery: Single-Process. FastAPI must serve the built React frontend as static files. The entire app should start with one command: `python main.py`.

## 3. Architecture Requirements

### A. The "Truth Layer" (Deterministic Pipeline)
1. Ingestion: Use `pysam` or `vcfpy` to parse uploaded VCF files. 
2. Storage: Stream VCF records into a DuckDB table. Do not load the whole file into memory.
3. Logic: Identify "High Impact" variants based on VCF header flags (e.g., QUAL scores, filter status, or pre-existing INFO tags).
4. Extensibility: Create a `BaseAnnotator` class. Implement a `DefaultAnnotator` that simply extracts VCF INFO fields. (Future-proof for ClinVar/SNPedia).

### B. The "Explanation Layer" (Local AI)
1. Tool: Use LiteLLM to call Ollama (default model: `llama3`).
2. Protocol: Send only structured JSON snippets (Gene, Position, Reference, Alteration) to the LLM. 
3. Prompting: The system prompt must forbid medical diagnosis and require evidence-based summaries for research purposes.

### C. The Dashboard (UI/UX)
1. Visual DNA Map: A symbolic, non-literal chromosome map using SVG or Canvas. Highlight regions with the highest density of variants.
2. Finding Cards: Clean, "scientific-modern" cards showing specific variants.
3. Diagnostics Tab: A dedicated screen showing:
   - Ollama Connection Status
   - VCF Processing Progress (Progress bar for the worker)
   - DuckDB storage stats
   - Error logs with "What went wrong" and "Next steps" human-readable copy.

## 4. Specific File Structure
/app
  /api (FastAPI routes)
  /core (VCF Parser, DuckDB logic, AI Orchestrator)
  /web (React/Vite source)
  /data (Local storage for DuckDB and uploads)
main.py (The single entry point)

## 5. Implementation Steps
1. Create the DuckDB schema for Variants and Metadata.
2. Build the VCF Upload/Parsing worker (background task).
3. Set up the LiteLLM wrapper for Ollama.
4. Build the React dashboard with a "Symbolic DNA" centerpiece.
5. Implement the Diagnostics screen to surface pipeline errors.

## 6. Safety Constraints
- Include a persistent footer: "For Research and Educational Use Only. Not for Clinical or Diagnostic Use."
- Ensure all data stays on localhost. No external API calls allowed except to the local Ollama port.