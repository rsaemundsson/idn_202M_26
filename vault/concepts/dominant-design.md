---
type: concept
framework: utterback-abernathy
tags:
  - concept
  - theory/dominant-design
  - MOC
status: seed
---

# Dominant Design (Utterback-Abernathy)

> **Seed article.** Awaiting raw material from Group 3 (theory). Update with citations once `raw/theory/` is populated.

## Framework

Utterback & Abernathy (1975, "A dynamic model of process and product innovation") proposed that early in a technology's life there's a **fluid phase** of high product variation — many competing designs, many entrants, rapid change. Eventually a **dominant design** emerges: a configuration that the industry converges on. After convergence, innovation shifts from product to process (cost reduction, manufacturing scale-up) and the entrant rate collapses. Anderson & Tushman (1990) generalized this into the technology cycle model.

The dominant design is *not* always the technically best option; it's the configuration that wins the standardization war (often through network effects, supply chain lock-in, or regulatory blessing).

## How we operationalize it

We measure **design convergence** in our patent corpus by tracking the diversity of CPC sub-classifications used within each chemistry-year cell. Falling diversity = convergence onto a dominant design. Chart: see `patent_data/trends/design_convergence.json` and the family-level S-curve counts in `patent_data/trends/family_scurve_counts.json`.

We also have an **assignee anomaly** discovery type: when a major incumbent (Toyota, Hyundai, GM, Samsung, LG, Panasonic, Honda, Sony) holds an unusually large share in a chemistry that isn't its core strength. These anomalies are evidence about *who is exploring outside the dominant design* — interesting because Utterback-Abernathy predicts that diversification narrows as the dominant design solidifies.

## Current findings (from our data)

- **30 assignee anomalies** flagged across chemistries — see [[Dashboard]] for the full list. The pattern: Japanese and Korean OEMs (Toyota, Hyundai, Samsung, LG, Panasonic) maintain small portfolios in non-core chemistries (sodium-ion, lithium-air, metal-air, primary cells). This is *option-keeping* behavior — exactly what Tushman would expect from incumbents hedging against the next discontinuity.
- **li-polymer concentration:** HHI=0.038, top 3 own 28% — see [[discoveries/045-li-polymer-HHI=0.038,-top-3-own-28%-(SAMSUNG-ELECTRONICS-CO]]. This is *low* concentration, indicating li-polymer is *not* yet through the dominant-design transition.
- **High-citation foundational patents** in li-ion ([[discoveries/032-US9362552B2-106-fwd-citations-in-li-ion]]) suggest specific configurations that may have anchored the current li-ion dominant design. The 106-citation patent is held by GM Global Technology Operations + UC San Diego — worth tracing the citation forward graph once Tier 2 forward-citations enrichment completes.

## The interesting tension

The Utterback-Abernathy model predicts that **after** dominant design emergence, the rate of *new entrants* falls sharply. We currently can't measure entrant rate directly because our data is missing forward citations and full assignee normalization. Once Tier 1 (Lens backfill) and Tier 2 (forward citations) finish, we should be able to compute year-by-year:
- New assignees per year per chemistry (proxy for entrant rate)
- Top-N concentration (HHI) per year per chemistry
- And test whether the dominant-design transition is observable in the patent record

If li-ion has *already* passed the transition, its HHI should be high and new-entrant rate falling. If it hasn't, the chemistry is still in the fluid phase and the "winner" is undecided.

## Open questions

- **Has li-ion's dominant design emerged yet?** The naive answer is "yes — NMC/LFP cathode + graphite anode + liquid electrolyte" — but the patent record may show otherwise. The question is *when* the transition happened, and whether the patent metrics caught it.
- **Is solid-state still in the fluid phase?** Our S-curve says solid-state is at 57% of K (maturity), but Utterback-Abernathy would predict that maturity correlates with low product variation. Are we seeing convergence in solid-state CPC sub-codes?
- **What's the dominant design for sodium-ion?** This is a young chemistry with fewer patents. The fluid-phase prediction is high variation among players. Our data should let us check.

## Connections

- Bridges to: [[s-curve-adoption]] (S-curve maturity and dominant-design emergence often coincide but aren't the same thing)
- Bridges to: [[wrights-law]] (cost reductions accelerate *after* the dominant design emerges, not before)
- Theory readings needed: Utterback & Abernathy (1975), Anderson & Tushman (1990, "Technological discontinuities"), Suarez & Utterback (1995, "Dominance by design")

## Sources from raw/

_None yet — Group 3 to populate `raw/theory/` with the Utterback-Abernathy and Anderson-Tushman canonical papers._
