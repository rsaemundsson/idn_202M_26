# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

University of Iceland course project (IDN202M — Technological Innovation) by Friðrik Jónsson. The repository contains two main pipelines and supporting course materials:

1. **Thesis metadata extraction** — Python scripts that parse OCR'd thesis `.txt` files into structured JSON (value + confidence + evidence per field).
2. **PowerPoint slide generation** — Node.js script using `pptxgenjs` that reads metadata outputs and builds a themed `.pptx` presentation.

## Common Commands

### Build slides (Node.js)
```bash
npm run build:slides          # runs: node scripts/build-slides.js
```
Outputs `Technological_Innovation_Slides.pptx` at the repo root. Reads data from `LTH_SAMPLE_TEXT/metadata_output/`.

### Extract thesis metadata (Python)
```bash
cd LTH_SAMPLE_TEXT
python3 scripts/extract_thesis_metadata.py *.txt --output-dir metadata_output
```
Single file: `python3 scripts/extract_thesis_metadata.py ThesisJosefinBerner.txt --output-dir metadata_output`

Optional AI-assisted extraction (requires `OPENAI_API_KEY`):
```bash
OPENAI_API_KEY=... python3 scripts/extract_thesis_metadata.py *.txt \
  --output-dir metadata_output --use-ai --ai-model gpt-5-nano --ai-max-input-chars 9000
```

### Log token costs
```bash
cd LTH_SAMPLE_TEXT
python3 scripts/log_token_cost.py --out-dir usage_logs
```

### Python environment
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt   # if a requirements file exists
```
The venv lives at `.venv/` (Python 3.9).

## Architecture

```
├── LTH_SAMPLE_TEXT/
│   ├── *.txt                    # OCR'd thesis text (input)
│   ├── scripts/
│   │   ├── extract_thesis_metadata.py   # regex + heuristic extraction → JSON
│   │   └── log_token_cost.py            # Codex/API token cost logger → CSV
│   └── metadata_output/         # per-thesis .metadata.json + aggregated files
├── scripts/
│   └── build-slides.js          # pptxgenjs slide builder (reads metadata_output/)
├── assets/fonts/                # Jost font files (.ttf) for slide theming
├── citation_project/            # Academic citation drafts and evidence tables
├── reference_system/            # Course reference notes (innovation, battery tech, etc.)
├── Matskvarði_Hugleiðinga/      # Rubric and grading materials (Icelandic)
└── agent.md                     # Agent guide for slide generation task
```

**Data flow:** thesis `.txt` → `extract_thesis_metadata.py` → `metadata_output/*.json` → `build-slides.js` → `.pptx`

## Key Rules

- **No external APIs** unless explicitly requested. The metadata extractor works locally by default; AI mode is opt-in via `--use-ai`.
- Keep outputs in their respective output directories (`metadata_output/`, `usage_logs/`).
- Preserve existing files unless asked to remove them.
- Prefer editing existing files over creating new ones.

## Slide Generation Details

- Uses `pptxgenjs` (v4) via CommonJS (`"type": "commonjs"` in package.json).
- Theme: University of Iceland. Primary accent color `#10099F`. Font: **Jost** (falls back to Aptos if font files are missing).
- Font files go in `assets/fonts/` (Jost-Regular.ttf, Jost-Bold.ttf, Jost-Italic.ttf, Jost-BoldItalic.ttf) or `Jost 2/` (.otf variants).
- The slide script (`scripts/build-slides.js`) reads `all_theses.metadata.json` and `offline_prompt_strategy_comparison.json` from `LTH_SAMPLE_TEXT/metadata_output/` to populate stats, charts, and match-rate data.

## Metadata JSON Format

Each `.metadata.json` field follows:
```json
{
  "field_name": {
    "value": "extracted value",
    "confidence": 0.95,
    "evidence": ["matched line from source text"]
  }
}
```
Core fields: title, author, year, university, department, abstract, supervisors.

## Agent Team Coordination

When working as part of an agent team:
- **Claim tasks before starting** — check the shared task list and claim work to avoid conflicts.
- **Avoid file conflicts** — each teammate should own a distinct set of files.
- **Communicate findings** — share results and blockers through the messaging system.
- **Mark tasks complete** — update task status promptly so dependent tasks can unblock.
