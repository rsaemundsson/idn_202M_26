# Patent Data Validation Report

Generated: 2026-03-23 14:48

## Classification Accuracy

- Patents checked against CPC ground truth: **27,594**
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

- Mean completeness: **40.0%**
- Below 50% complete: **97,506** patents
- Above 80% complete: **13** patents

| Field | Coverage |
|-------|----------|
| patent_number | 100.0% |
| title | 100.0% |
| assignees | 100.0% |
| filing_date | 100.0% |
| grant_date | 100.0% |
| cpc_classifications | 100.0% |
| claims_count | 100.0% |
| abstract | 0.0% |
| inventors | 0.0% |
| forward_citations_count | 0.0% |

## Temporal Consistency

- Total date issues: **20**
  - very old patent: 20

## Cross-Reference Integrity

- Duplicate patent numbers: **0**
- Invalid patent number format: **0**
- 'Other' patents with battery CPC codes (reclassification opportunity): **25,946**

## Gold Standard Set

- Size: **96** patents
- Chemistries: {'li-polymer': 6, 'li-ion': 6, 'fuel-cell': 6, 'supercapacitor': 6, 'solid-state': 6, 'lead-acid': 6, 'lithium-sulfur': 6, 'primary-cell': 6, 'flow-battery': 6, 'thermal': 6, 'lithium-air': 6, 'metal-air': 6, 'nickel-cadmium': 6, 'sodium-ion': 6, 'nickel-mh': 6, 'nickel-zinc': 6}

## Recommendations

- **Reclassify**: 25,946 'other' patents have battery CPC codes and could be reclassified.
- **Enrich data**: Mean completeness below 50%. Consider additional data sources.
