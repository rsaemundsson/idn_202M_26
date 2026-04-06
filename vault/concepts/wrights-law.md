---
type: concept
framework: wrights-law
tags:
  - concept
  - theory/wrights-law
  - theory/learning-curve
  - MOC
status: seed
---

# Wright's Law (Experience Curve)

> **Seed article.** Awaiting raw material from Group 3 (theory). Update with citations once `raw/theory/` is populated.

## Framework

Wright (1936, "Factors affecting the cost of airplanes") observed that the cost of producing a unit falls by a constant percentage every time cumulative production doubles. Formally:

$$C(x) = C_1 \cdot x^{-b}$$

where *C(x)* is the unit cost at cumulative production *x*, and *b* is the **learning exponent**. The "learning rate" reported in the literature is `1 - 2^(-b)` — the fractional cost drop per doubling. For lithium-ion batteries, the literature consensus is roughly **18–28% per doubling** (Ziegler & Trancik 2021 found ~24%; Schmidt et al. 2017 reported ~16% for Li-ion packs).

Wright's Law is *not* the same as Moore's Law (which is calendar-time-based) — it's *experience-based*. Cost falls when you make more, not when years pass. This distinction matters because it predicts that **policy decisions that accelerate deployment also accelerate cost reduction**.

## How we operationalize it

We use Wright's Law as a *cross-check* on the patent corpus:
- If patenting activity and deployment are both growing, Wright's Law predicts a specific cost trajectory.
- If observed costs deviate, that tells us either (a) the learning rate is shifting, or (b) deployment is over- or under-reported, or (c) there's a discontinuity (dominant design transition, new chemistry).

Chart: ![[assets/charts/cost_learning_curve.png]]
Patent vs market correlation chart: ![[assets/charts/patent_vs_market.png]]

## Current findings (from our data)

- **Patent filings vs cumulative deployment correlation:** see `patent_data/trends/model_output.json` and the patent_vs_market chart. Our innovation_model.py achieves MAPE 10.55% on battery market forecasts — the patent corpus is a meaningful leading indicator of deployment.
- **Cost learning curve fit:** see `cost_learning_curve.png`. The fit uses BloombergNEF / IEA cost data on the y-axis and cumulative GWh deployed on the x-axis.
- **Chemistry-level differences:** Wright's learning rate likely differs by chemistry (solid-state vs li-ion vs sodium-ion). We have not yet split the cost curve by chemistry — open work.

## The interesting tension

Two things complicate the naive Wright's Law story for batteries:

1. **Raw material price shocks.** Lithium carbonate prices spiked 10× in 2021–2022, then crashed. Cathode-material costs are a meaningful fraction of pack cost. Wright's Law assumes a smooth cost curve; raw material volatility breaks that. The 2022 price spike is visible in BNEF data and disrupts the fit.
2. **Multiple co-existing chemistries.** Wright's Law was formulated for a *single* product. The battery market is shifting between LFP, NMC, NCA, and (eventually) solid-state. Each has its own learning curve, but they share an overall market. Aggregating gives a misleading single curve.

The theory group should check whether modern formulations (e.g. Lafond et al. 2018, "How well do experience curves predict technological progress?") address the multi-chemistry case.

## Open questions

- **What is the chemistry-specific learning rate** for li-ion vs LFP vs NMC vs solid-state? Splitting our existing fit by chemistry is a 1-day task.
- **Does the patent rate predict the learning rate?** Wright's Law assumes "experience" but doesn't specify what generates it. R&D effort (proxied by patents) and manufacturing experience (proxied by deployment) are both candidates. We have both signals — we can test which is the better predictor.
- **When the dominant design ([[dominant-design]]) shifts**, what happens to the learning curve? Theory predicts a break.
- **The 2025+ trailing edge.** Our trailing-edge patents are under-counted (see [[s-curve-adoption]]). After Tier 1 backfill, does the cost-vs-cumulative-patents fit improve?

## Connections

- Bridges to: [[s-curve-adoption]] (Wright's Law operates *during* the growth phase of the S-curve)
- Bridges to: [[dominant-design]] (cost reductions accelerate after dominant-design lock-in)
- Theory readings needed: Wright (1936), Argote & Epple (1990), Lafond et al. (2018), Ziegler & Trancik (2021), Nagy et al. (2013, "Statistical basis for predicting technological progress")

## Sources from raw/

_None yet — Group 3 to populate `raw/theory/`. The Lafond paper is the highest-priority modern reference._
