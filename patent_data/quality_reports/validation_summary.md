# Patent Data Validation Report

Generated: 2026-04-07 23:49

## Classification Accuracy

- Patents checked against CPC ground truth: **51,662**
- Agreement rate: **100.0%**
- Disagreements: **0**

| Chemistry | Precision | Recall | F1 |
|-----------|-----------|--------|----|
| flow-battery | 1.000 | 1.000 | 1.000 |
| lead-acid | 1.000 | 1.000 | 1.000 |
| li-ion | 1.000 | 1.000 | 1.000 |
| lithium-air | 1.000 | 1.000 | 1.000 |
| lithium-sulfur | 1.000 | 1.000 | 1.000 |
| sodium-ion | 1.000 | 1.000 | 1.000 |
| solid-state | 1.000 | 1.000 | 1.000 |

## Data Completeness

- Mean completeness: **49.3%**
- Below 50% complete: **98,155** patents
- Above 80% complete: **13** patents

| Field | Coverage |
|-------|----------|
| patent_number | 100.0% |
| filing_date | 100.0% |
| grant_date | 100.0% |
| cpc_classifications | 100.0% |
| title | 99.2% |
| assignees | 99.0% |
| claims_count | 65.8% |
| inventors | 32.9% |
| abstract | 26.9% |
| forward_citations_count | 0.0% |

## Temporal Consistency

- Total date issues: **25**
  - filing before priority: 5
  - very old patent: 20

## Cross-Reference Integrity

- Duplicate patent numbers: **0**
- Invalid patent number format: **1,341**
- 'Other' patents with battery CPC codes (reclassification opportunity): **7,420**

## Gold Standard Set

- Size: **96** patents
- Chemistries: {'lithium-sulfur': 6, 'fuel-cell': 6, 'flow-battery': 6, 'li-ion': 6, 'solid-state': 6, 'nickel-mh': 6, 'lithium-air': 6, 'supercapacitor': 6, 'metal-air': 6, 'sodium-ion': 6, 'lead-acid': 6, 'thermal': 6, 'primary-cell': 6, 'nickel-cadmium': 6, 'li-polymer': 6, 'nickel-zinc': 6}

## Recommendations

- **Reclassify**: 7,420 'other' patents have battery CPC codes and could be reclassified.
- **Enrich data**: Mean completeness below 50%. Consider additional data sources.
