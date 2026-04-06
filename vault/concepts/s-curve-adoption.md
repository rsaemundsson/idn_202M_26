---
type: concept
framework: s-curve
tags:
  - concept
  - theory/s-curve
  - MOC
status: seed
---

# S-Curve Adoption

> **Seed article.** Awaiting raw material from Group 3 (theory). Update with citations once `raw/theory/` is populated.

## Framework

Technological adoption typically follows an S-shaped curve: a slow emergence phase, an inflection where filings/sales accelerate, a steep growth phase, and a maturity plateau as the technology approaches its carrying capacity *K*. Foster's classic formulation (Foster, 1986, *Innovation: The Attacker's Advantage*) treats *K* as the physical or economic ceiling of the current technological paradigm; once you approach it, the marginal return on R&D collapses and a successor technology becomes attractive.

## How we operationalize it

We fit logistic and Gompertz curves to the **annual filing counts per chemistry** in our patent corpus. The fit yields:
- **Lifecycle stage** (emergence / growth / maturity / decline) based on % of estimated *K*
- **Estimated K** — the asymptotic patent volume the chemistry seems to be heading toward
- **R²** of the fit, as a confidence proxy

Chart: ![[assets/charts/scurve_fits.png]]
Detailed model output: `patent_data/trends/scurve_results.json`

## Current findings (from our data)

| Chemistry | Stage | % of K | Source |
|-----------|-------|--------|--------|
| solid-state | maturity | 57% | [[solid-state]] |
| li-ion | growth | — | [[li-ion]] |
| sodium-ion | growth (49%) but **filings down 61%** | — | [[discoveries/043-sodium-ion-S-curve-says-growth-(49%-of-K)-but-filings-down]] |
| lead-acid | growth (25%) but **filings down 79%** | — | [[discoveries/040-lead-acid-S-curve-says-growth-(25%-of-K)-but-filings-down--]] |
| lithium-air | growth (42%) but **filings down 80%** | — | [[discoveries/041-lithium-air-S-curve-says-growth-(42%-of-K)-but-filings-down]] |
| thermal | growth (18%) but **filings down 76%** | — | [[discoveries/044-thermal-S-curve-says-growth-(18%-of-K)-but-filings--76]] |

(See the full set in [[Dashboard]] under "S-curve conflicts".)

## The interesting tension

Five of our chemistries show the S-curve model claiming "growth" while the recent two-year filing count is **down sharply**. This is a textbook surprise: the model says one thing, the trend line says another. Three possible interpretations, in order of how interesting they are:

1. **Premature plateau / dead branch.** The chemistry was never going to reach the *K* the logistic fit projected. It's stalling well below capacity, likely because a competing chemistry (li-ion, solid-state) is absorbing R&D attention. This is exactly Foster's "discontinuity" moment.
2. **Data lag.** Recent patents take time to publish; the trailing edge of any patent dataset under-counts the most recent two years. This is the boring but real explanation. The Lens.org backfill in progress (Tier 1) should partly resolve it for the chemistries with long publication lags.
3. **Reporting bias in our subset.** Our 108K dataset is ~10% of the full Lens universe ([[notes/observations]]). The decline could be a sampling artifact specific to chemistries that PatentsView's bulk export under-represents.

The Tier 1 expansion will help us distinguish (2) and (3) from (1). The theory group's reading on "discontinuity" timing (Foster, Christensen, Adner) will help us interpret (1).

## Open questions

- For the chemistries with the conflict, does adding the missing ~90% of patents shift them out of "growth" or only soften the decline?
- Is the *K* we're estimating sensitive to the truncation? Logistic fits notoriously over-extrapolate when fit on incomplete time series.
- Does any chemistry in our data show a *clean* full S-curve (emergence → growth → maturity → next-tech displacement)? Lead-acid is the most obvious candidate historically but our data only goes back to ~2000.
- How do we reconcile patent S-curves with **deployment** S-curves (capacity installed, units shipped)? Patents lead deployment by years; the gap is a measurable thing.

## Connections

- Bridges to: [[dominant-design]] (S-curves and dominant-design emergence are correlated but not identical)
- Bridges to: [[wrights-law]] (Wright's Law operates *during* the growth phase; both frameworks describe the same period from different angles)
- Theory readings needed: Foster (1986), Christensen (1997, *The Innovator's Dilemma*), Adner (2002, "When are technologies disruptive?")

## Sources from raw/

_None yet — Group 3 to populate `raw/theory/` with foundational readings._
