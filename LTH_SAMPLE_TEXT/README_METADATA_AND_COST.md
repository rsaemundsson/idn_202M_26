# Thesis Metadata + Codex Token Cost Logging

## 1) Metadata extraction (JSON per thesis)

Run:

```bash
python3 scripts/extract_thesis_metadata.py ThesisJosefinBerner.txt --output-dir metadata_output
```

For many files:

```bash
python3 scripts/extract_thesis_metadata.py *.txt --output-dir metadata_output
```

Use AI API for core fields (`title`, `author`, `year`, `supervisor`, `abstract`):

```bash
OPENAI_API_KEY=... \
python3 scripts/extract_thesis_metadata.py *.txt \
  --output-dir metadata_output \
  --use-ai \
  --ai-model gpt-5-nano \
  --ai-max-input-chars 9000
```

Token minimization is built in:
- script sends only compact front matter + abstract window + supervisor lines
- `--ai-max-input-chars` hard-limits prompt size per file
- default model is `gpt-5-nano` for low cost

Output example:
- `metadata_output/ThesisJosefinBerner.metadata.json`

Each field includes:
- `value`
- `confidence` (0-1)
- `evidence` (matched line/snippet)

When `--use-ai` is enabled, output also includes `metadata.ai_extraction` with model and token usage.

## 2) Token/cost logging for Codex + API logs

Run:

```bash
python3 scripts/log_token_cost.py --out-dir usage_logs
```

This parses Codex session JSONL logs from:
- `~/.codex/sessions`

Outputs:
- `usage_logs/per_turn_usage.csv`
- `usage_logs/per_session_usage.csv`
- `usage_logs/per_month_usage.csv`

Optional API log ingest (JSONL with `model` + optional `usage`):

```bash
python3 scripts/log_token_cost.py \
  --api-jsonl path/to/api_runs.jsonl \
  --out-dir usage_logs
```

## Pricing notes

- Costs are computed from a local pricing table in `scripts/log_token_cost.py`.
- Update `DEFAULT_PRICING` to your billed rates.
- If usage is missing in API logs, script falls back to token estimation and marks `source=estimated`.
