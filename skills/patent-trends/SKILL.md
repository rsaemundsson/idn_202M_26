---
name: patent-trends
description: |
  Analyze battery patent filing trends using S-curve models (logistic, Gompertz, Bass diffusion).
  Fits technology lifecycle curves, detects innovation stages (emergence/growth/maturity/saturation),
  and correlates patent activity with EV battery market data for forecasting.

  Use this skill whenever the user asks about technology trends, innovation lifecycles, S-curves,
  patent growth patterns, which battery chemistry is growing fastest, technology maturity,
  market timing, or anything involving patent filing rates over time. Also trigger when the user
  mentions inflection points, carrying capacity, technology adoption curves, Bass diffusion,
  or wants to compare patent activity to market data (EV sales, battery demand, revenue).
  Even if the user just asks "how is solid-state doing?" or "is sodium-ion taking off?" —
  this skill has the answer via S-curve analysis of 97k patents.

allowed-tools:
  - Bash(python3 *)
  - Bash(pip install *)
  - Read
  - Write
  - Edit
  - Glob
  - Grep
---

# Patent Trends — S-Curve Analysis & Technology Lifecycle Detection

Fit S-curve models to battery patent filing data, detect innovation lifecycle stages,
and correlate with market data for technology forecasting.

## Prerequisites

- Python 3.9+ with scipy, pandas, numpy, matplotlib
- Patent data at `patent_data/enrichment/enriched_all_patents.csv`
- Market data at `patent_data/market_data.json`

Install dependencies if needed:
```bash
pip install scipy pandas numpy matplotlib lmfit
```

## Quick Start

Run the full analysis:
```bash
python3 skills/patent-trends/scripts/fit_scurves.py
```

Analyze a specific chemistry:
```bash
python3 skills/patent-trends/scripts/fit_scurves.py --chemistry solid-state
```

Compare all chemistries:
```bash
python3 skills/patent-trends/scripts/fit_scurves.py --compare-all
```

Correlate with market data:
```bash
python3 skills/patent-trends/scripts/fit_scurves.py --market-correlation
```

## Workflow

### 1. Data Preparation

The script reads the enriched patent CSV and:
- Groups patents by chemistry and filing year
- Computes annual counts and cumulative totals
- Filters to chemistries with sufficient data (>= 20 patents, >= 5 years of filings)

### 2. S-Curve Fitting

Three models are fitted to each chemistry's cumulative patent count:

| Model | Formula | Best for |
|-------|---------|----------|
| **Logistic** | K / (1 + exp(-b(t - t_m))) | Symmetric growth/saturation |
| **Gompertz** | K × exp(-a × exp(-b × t)) | Fast early growth, slow saturation |
| **Bass** | m × F(t) with innovation (p) + imitation (q) | Technology diffusion dynamics |

The best model is selected by AIC (Akaike Information Criterion).

### 3. Lifecycle Stage Detection

Based on cumulative patents relative to estimated carrying capacity K:

| Stage | % of K | Interpretation |
|-------|--------|----------------|
| **Emergence** | 0–10% | Foundational patents, few players, high uncertainty |
| **Growth** | 10–50% | Technology proven, increasing R&D, many entrants |
| **Maturity** | 50–90% | Incremental improvements, consolidation |
| **Saturation** | >90% | Commoditized or being displaced |

### 4. Market Correlation

Computes cross-correlation between patent filing rates and market metrics
(EV demand GWh, sales, revenue) at different lag values (0–10 years)
to estimate the patent-to-market delay.

### 5. Output

Results are saved to `patent_data/trends/`:
- `scurve_results.json` — Model parameters, lifecycle stages, forecasts per chemistry
- `scurve_fits.png` — Fitted curves with data points and stage annotations
- `lifecycle_comparison.png` — All chemistries compared on lifecycle stage
- `market_correlation.png` — Patent-market lag analysis
- `trend_summary.md` — Human-readable summary report

## Interpreting Results

- **Inflection point (t_m)**: Year of maximum filing rate. If in the future → technology still accelerating.
- **Carrying capacity (K)**: Estimated total patents at saturation. Compare to current cumulative for runway.
- **Best lag**: Optimal delay (years) between patent surge and market response. Typically 3–7 years for batteries.
- **Growth rate (b)**: Higher = steeper S-curve = faster technology adoption.

## Integration with Innovation Model

The S-curve parameters from this skill feed into `/innovation-model` for market forecasting.
The autoresearch validation loop in that skill iteratively improves the patent→market mapping
using these fitted parameters as inputs.
