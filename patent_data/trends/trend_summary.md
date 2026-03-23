# Patent Trend Analysis — S-Curve Results

Generated: 2026-03-23 15:54

## Technology Lifecycle Stages

| Chemistry | Stage | % of K | Best Model | R² | K (est.) | Inflection Year |
|-----------|-------|--------|------------|-----|----------|-----------------|
| supercapacitor | maturity | 89% | logistic | 0.998 | 1471 | 2014 |
| metal-air | maturity | 84% | logistic | 0.982 | 646 | 2015 |
| fuel-cell | maturity | 83% | gompertz | 0.999 | 26171 | — |
| nickel-mh | maturity | 83% | bass | 0.996 | 532 | — |
| flow-battery | maturity | 80% | logistic | 0.995 | 1684 | 2017 |
| lithium-sulfur | maturity | 79% | logistic | 0.996 | 3536 | 2015 |
| li-polymer | maturity | 78% | logistic | 0.996 | 1614 | 2018 |
| li-ion | maturity | 77% | logistic | 0.993 | 27120 | 2018 |
| primary-cell | maturity | 63% | bass | 0.997 | 3314 | — |
| solid-state | maturity | 57% | logistic | 0.993 | 1764 | 2021 |
| sodium-ion | growth | 49% | logistic | 0.964 | 805 | 2022 |
| lithium-air | growth | 42% | bass | 0.993 | 1834 | — |
| lead-acid | growth | 25% | gompertz | 0.987 | 2449 | — |
| thermal | growth | 18% | logistic | 0.977 | 1149 | 2041 |
| nickel-cadmium | emergence | 5% | bass | 0.997 | 3180 | — |

## Patent → Market Correlation

| Market Metric | Best Lag (years) | Correlation |
|---------------|------------------|-------------|
| Global Ev Battery Demand Gwh | 9 | 0.978 |
| Global Ev Sales Millions | 9 | 0.974 |
| Battery Market Revenue Billion Usd | 9 | 0.971 |

## Interpretation

- **Emergence** (0–10% of K): Early-stage technology, few patents, high uncertainty
- **Growth** (10–50% of K): Technology validated, R&D accelerating, many new entrants
- **Maturity** (50–90% of K): Incremental improvement, market consolidation
- **Saturation** (>90% of K): Technology commoditized or being displaced

The **patent→market lag** indicates how many years after a patent filing surge
the market responds. Use this to calibrate forecasting models.
