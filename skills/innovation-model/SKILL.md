---
name: innovation-model
description: |
  Autoresearch-style innovation forecasting. Iteratively improves patent→market prediction
  models using an autonomous experiment loop inspired by karpathy/autoresearch.
  The agent modifies the forecasting model, backtests against real EV battery market data,
  evaluates improvement via MAPE, and keeps or discards changes autonomously.

  Use this skill whenever the user wants to predict market outcomes from patent data,
  run the autoresearch loop, improve forecasting accuracy, backtest innovation models,
  or validate whether patent trends actually predict market movements. Also trigger when
  the user mentions autoresearch, autonomous experimentation, model optimization,
  MAPE improvement, patent-to-market lag, or asks questions like "can patents predict
  EV sales?", "how accurate is our forecast?", "run the model overnight", or "improve
  the prediction". This is the core skill for turning patent intelligence into actionable
  financial and market forecasts.

allowed-tools:
  - Bash(python3 *)
  - Bash(pip install *)
  - Bash(git *)
  - Read
  - Write
  - Edit
  - Glob
  - Grep
---

# Innovation Model — Autoresearch-Style Validation & Improvement

An autonomous experimentation framework that iteratively improves patent→market
forecasting models, inspired by [karpathy/autoresearch](https://github.com/karpathy/autoresearch).

## How It Works

The autoresearch pattern adapted for innovation forecasting:

```
┌─────────────────────────────────────────────────┐
│  1. Establish baseline (run model, record MAPE)  │
│  2. Modify model.py (parameters, features, lag)  │
│  3. Git commit the change                        │
│  4. Run backtest against market_data.json         │
│  5. Extract MAPE score                           │
│  6. If improved → keep. If worse → git reset     │
│  7. Log to results.tsv                           │
│  8. Repeat N times                               │
└─────────────────────────────────────────────────┘
```

### Key Differences from ML autoresearch:
- **No GPU needed** — runs on any machine (M2 Mac, laptop, CI)
- **Evaluation metric**: MAPE (Mean Absolute Percentage Error) of market predictions, not val_bpb
- **Editable file**: `scripts/innovation_model.py` — the forecasting model
- **Fixed evaluation**: Backtest against `patent_data/market_data.json` (real market data 2015–2024)

## Quick Start

### Run the model once (establish baseline):
```bash
python3 skills/innovation-model/scripts/innovation_model.py
```

### Run N autoresearch iterations:
```bash
python3 skills/innovation-model/scripts/innovation_model.py --autoresearch --iterations 20
```

### Run with specific focus area:
```bash
python3 skills/innovation-model/scripts/innovation_model.py --autoresearch --focus lag-optimization
python3 skills/innovation-model/scripts/innovation_model.py --autoresearch --focus chemistry-weights
python3 skills/innovation-model/scripts/innovation_model.py --autoresearch --focus feature-engineering
```

### View experiment history:
```bash
python3 skills/innovation-model/scripts/innovation_model.py --show-results
```

## The Model

The innovation model maps patent signals to market predictions:

**Inputs (from patent data):**
- Annual patent filing counts by chemistry
- S-curve lifecycle stage (from `/patent-trends`)
- Filing acceleration/deceleration
- Assignee concentration (Herfindahl index)
- Citation velocity (forward citations per patent per year)
- CPC diversity (technology breadth)

**Outputs (predictions):**
- EV battery demand (GWh)
- Battery market revenue (billion USD)
- EV sales (millions)

**Evaluation:**
- Walk-forward backtest: train on 2015–Y, predict Y+1, for Y = 2015..2023
- Score: MAPE across all predicted years and metrics
- Lower MAPE = better model

## Architecture

```
skills/innovation-model/
├── SKILL.md              # This file
├── program.md            # Agent instructions for autonomous experimentation
├── scripts/
│   └── innovation_model.py  # THE EDITABLE FILE — the forecasting model
└── results.tsv           # Experiment log (auto-generated)
```

The separation is intentional (following autoresearch design):
- `innovation_model.py` is the ONLY file the agent modifies
- The evaluation logic (backtest against market data) is inside the same file but in a clearly marked FIXED section
- `program.md` tells the agent the rules of the game

## program.md — Agent Instructions

The `program.md` file (in this directory) contains instructions for an AI agent
to run the autoresearch loop autonomously. Key rules:

1. Only modify the `# === EDITABLE SECTION ===` of `innovation_model.py`
2. Never modify the evaluation function or market data loading
3. Every change must be git-committed before testing
4. Improvements are kept, regressions are reverted
5. Log every experiment to `results.tsv`
6. Prefer simpler models when MAPE is equal

## For Team Members

This skill is designed for the IDN202M project team:

- **Run the baseline** to see current model accuracy
- **Review results.tsv** to see what's been tried
- **Propose changes** by modifying the editable section and running a backtest
- **Use --autoresearch** to let the agent iterate overnight
- The model improves over time as more experiments accumulate

## Integration

- Consumes S-curve parameters from `/patent-trends` (scurve_results.json)
- Reads patent data from `patent_data/enrichment/enriched_all_patents.csv`
- Validates against `patent_data/market_data.json`
- Results feed into slide generation and course presentation
