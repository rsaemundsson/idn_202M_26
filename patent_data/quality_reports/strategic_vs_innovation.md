# Strategic vs Innovation: battery-system vs chemistry-specific patents

_Generated: 2026-04-07 23:52_

## Question

After reclassifying ~28K previously-uncategorized patents into a new `battery-system` bucket (BMS, thermal management, packaging, interconnections), are these patents more **strategic** (incumbent fence-building) or more **innovative** (substantive technical advances)?

## Method

Forward citations — the canonical innovation signal — are populated for only 11/148K rows in the current dataset, so they cannot drive the comparison. Instead, this analysis uses **structural proxies** available in ≥34% of records:

| Signal | Strategic = | Innovation = |
|---|---|---|
| Top-10 assignee share | high | low |
| Herfindahl index (assignee concentration) | high | low |
| Newcomer share (% from outside top 100 assignees) | low | high |
| Median family size (jurisdictional breadth) | large | small |
| Median claims count (claim breadth) | high | low |
| % filings post-2020 (recency surge) | high | low |

## Results

| Metric | battery-system | chemistry-specific | Reading |
|---|---:|---:|---|
| n | 28,373 | 109,876 | |
| Unique assignees | 3,913 | 13,919 | |
| **Top-10 assignee share** | **29.3%** | **15.7%** | (more strategic) |
| **Herfindahl** | **0.0136** | **0.0038** | (more strategic) |
| **Newcomer share (outside top-100)** | **41.1%** | **62.3%** | (more strategic) |
| Median family size | None | 6 | |
| Mean family size | None | 7.09 | |
| Median claims count | 14 | 13.0 | (more strategic) |
| Mean claims count | 14.36 | 14.73 | |
| Median backward citations | None | 5 | |
| Median filing year | 2015 | 2017.0 | |
| **% filed post-2020** | **21.0%** | **38.5%** | (less strategic) |

## Top-10 assignees, battery-system bucket

| # | Assignee | Patents | Share |
|---|---|---:|---:|
| 1 | SAMSUNG ELECTRONICS | 2,212 | 7.8% |
| 2 | LG CHEM | 1,157 | 4.1% |
| 3 | LG ENERGY SOLUTION | 955 | 3.4% |
| 4 | TOYOTA JIDOSHA KABUSHIKI KAISHA | 902 | 3.2% |
| 5 | FORD GLOBAL TECHNOLOGIES, LLC | 647 | 2.3% |
| 6 | ROBERT BOSCH | 596 | 2.1% |
| 7 | SANYO ELECTRIC | 493 | 1.7% |
| 8 | CONTEMPORARY AMPEREX TECHNOLOGY, LIMITED | 480 | 1.7% |
| 9 | GM GLOBAL TECHNOLOGY OPERATIONS LLC | 448 | 1.6% |
| 10 | HONDA MOTOR | 438 | 1.5% |

## Top-10 assignees, chemistry-specific bucket

| # | Assignee | Patents | Share |
|---|---|---:|---:|
| 1 | TOYOTA JIDOSHA KABUSHIKI KAISHA | 2,888 | 2.7% |
| 2 | LG ENERGY SOLUTION | 2,806 | 2.6% |
| 3 | SAMSUNG ELECTRONICS | 2,534 | 2.3% |
| 4 | HONDA MOTOR | 1,570 | 1.5% |
| 5 | LG CHEM | 1,517 | 1.4% |
| 6 | SAMSUNG SDI CO | 1,484 | 1.4% |
| 7 | GM GLOBAL TECHNOLOGY OPERATIONS LLC | 1,286 | 1.2% |
| 8 | NISSAN MOTOR | 1,186 | 1.1% |
| 9 | SUMITOMO ELECTRIC INDUSTRIES | 899 | 0.8% |
| 10 | PANASONIC INTELLECTUAL PROPERTY MANAGEMENT | 847 | 0.8% |

## Reading

Across **5 usable proxies** (family_size and backward_citations are 0% populated for battery-system and were excluded), battery-system patents score **4/5** as strategic relative to chemistry-specific patents. On the available evidence, the battery-system bucket leans **strategic**.

### Headline finding: timing

Battery-system patenting peaked **earlier** than chemistry-specific. Filing-year IQR is **2009–2019** for battery-system vs **2010–2022** for chemistry-specific. Median filing year: **2015** vs **2017.0**. Only **21.0%** of battery-system filings are post-2020 vs **38.5%** for chemistry-specific.

This is the opposite of what a naive 'pack-integration boom' hypothesis would predict, but it lines up with **Utterback–Abernathy**: process and integration patenting peaks AFTER a dominant cell design crystallizes (NMC/NCA, ~2015), then incumbents move on. The data suggests battery-system innovation may already be in its mature phase, while the action has shifted back upstream to chemistry (solid-state, sodium-ion).

### Concentration

Top-10 assignees control **29%** of battery-system patents vs only **16%** of chemistry-specific. Herfindahl is **3.6× higher**. Newcomer share (outside top-100) is **41%** vs **62%**. Battery-system is dominated by the same incumbents who run cell production (Samsung, LG Chem/Energy Solution, Toyota, CATL) plus a tier of automakers (Ford, GM, Honda) and Tier-1 suppliers (Bosch). This is consistent with strategic fence-building around proven cell chemistries, not exploration.

## Caveats

- **Forward citations are missing** (0% coverage), so the strongest innovation signal isn't usable. A renewed Lens token would let us test whether battery-system patents are actually cited less per filing.
- **Family size and backward citations are 0% populated for the battery-system bucket** because those rows came from the PatentsView USPTO TSV bulk source, which doesn't carry international family or citation data. These two proxies were excluded from the verdict score.
- **Assignee normalization is light** (suffix stripping). Subsidiaries (e.g. LG Chem vs LG Energy Solution) are treated as distinct, which may understate true concentration at the corporate-group level.
- The chemistry-specific bucket mixes 17 chemistries with very different maturity levels (li-ion vs nickel-zinc). Per-chemistry comparisons would be sharper.
