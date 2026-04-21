# Patent Trend Analysis — S-Curve Results

Generated: 2026-04-20 16:09

## Technology Lifecycle Stages

| Chemistry | Stage | % of K | Best Model | R² | K (est.) | Inflection Year |
|-----------|-------|--------|------------|-----|----------|-----------------|
| nickel-mh | maturity | 89% | bass | 0.995 | 611 | — |
| metal-air | maturity | 78% | logistic | 0.993 | 1123 | 2019 |
| flow-battery | maturity | 76% | logistic | 0.998 | 4820 | 2019 |
| battery-system | maturity | 72% | logistic | 0.995 | 37774 | 2018 |
| lithium-sulfur | maturity | 70% | logistic | 0.998 | 5140 | 2019 |
| fuel-cell | maturity | 65% | gompertz | 0.999 | 60614 | — |
| sodium-ion | maturity | 64% | logistic | 0.969 | 791 | 2018 |
| li-polymer | maturity | 58% | bass | 0.999 | 3045 | — |
| primary-cell | maturity | 57% | bass | 0.993 | 4374 | — |
| li-ion | growth | 29% | logistic | 0.999 | 137590 | 2031 |
| lithium-air | growth | 27% | logistic | 0.989 | 6066 | 2037 |
| nickel-zinc | growth | 20% | logistic | 0.990 | 150 | 2036 |
| supercapacitor | growth | 20% | logistic | 0.997 | 39200 | 2031 |
| lead-acid | growth | 20% | logistic | 0.988 | 5265 | 2042 |
| solid-state | growth | 20% | logistic | 0.992 | 10495 | 2035 |
| thermal | growth | 20% | logistic | 0.917 | 4780 | 2031 |
| nickel-cadmium | growth | 20% | logistic | 0.977 | 1870 | 2036 |

## Patent → Market Correlation

| Market Metric | Best Lag (years) | Correlation |
|---------------|------------------|-------------|
| Global Ev Sales Millions | 10 | 0.945 |
| Ev Sales Share Pct | 7 | 0.984 |
| Ev Stock Millions | 6 | 0.996 |
| Battery Pack Price Usd Kwh | 1 | 0.921 |
| Global Ev Battery Demand Gwh | 6 | 0.979 |
| Battery Market Revenue Billion Usd | 10 | 0.980 |

## Interpretation

- **Emergence** (0–10% of K): Early-stage technology, few patents, high uncertainty
- **Growth** (10–50% of K): Technology validated, R&D accelerating, many new entrants
- **Maturity** (50–90% of K): Incremental improvement, market consolidation
- **Saturation** (>90% of K): Technology commoditized or being displaced

The **patent→market lag** indicates how many years after a patent filing surge
the market responds. Use this to calibrate forecasting models.
