---
name: patent-validate
description: |
  Validate and audit battery patent data quality. Cross-reference chemistry classifications
  against CPC examiner ground truth, detect errors in AI-generated analysis, check data
  completeness, and build gold-standard validation sets for autoresearch loops.

  Use this skill whenever the user questions data quality, asks "is this classification
  correct?", wants to audit the patent dataset, check for errors or inconsistencies,
  validate AI-generated results, or build ground truth for testing. Also trigger when the
  user mentions data quality, classification accuracy, precision/recall of labels,
  completeness scores, duplicate detection, or asks "how reliable is our data?",
  "are the chemistry labels right?", or "build me a gold set for validation".
  This is essential before trusting any analysis built on the patent data.

allowed-tools:
  - Bash(python3 *)
  - Read
  - Write
  - Edit
  - Glob
  - Grep
---

# Patent Validate — Data Quality Auditing & Ground Truth Checking

Validate AI-generated patent classifications and analysis against authoritative sources.

## Prerequisites

- Python 3.9+ with pandas, numpy
- Patent data at `patent_data/enrichment/enriched_all_patents.csv`

## Quick Start

```bash
# Full quality audit
python3 skills/patent-validate/scripts/validate_patents.py

# Validate chemistry classifications against CPC ground truth
python3 skills/patent-validate/scripts/validate_patents.py --check-classifications

# Audit data completeness
python3 skills/patent-validate/scripts/validate_patents.py --check-completeness

# Build gold standard validation set
python3 skills/patent-validate/scripts/validate_patents.py --build-gold-set --n 100

# Cross-reference consistency checks
python3 skills/patent-validate/scripts/validate_patents.py --cross-reference

# Generate quality report
python3 skills/patent-validate/scripts/validate_patents.py --report
```

## Validation Checks

### 1. Classification Accuracy
- Compare regex-classified patents against CPC examiner classifications
- Measure agreement rate between classification methods
- Flag patents where classification methods disagree
- Compute per-chemistry precision and recall

### 2. Data Completeness
- Score each patent's field completeness
- Identify systematic gaps (e.g., all patents from source X missing field Y)
- Flag patents below quality threshold

### 3. Temporal Consistency
- Check for anachronistic dates (filing before priority, grant before filing)
- Detect suspicious patterns (bulk filings on same date)
- Validate year distributions match expected patent office patterns

### 4. Cross-Reference Integrity
- Verify patent numbers match expected formats per jurisdiction
- Check for duplicate patent numbers with conflicting data
- Validate CPC codes exist in the CPC taxonomy

### 5. Gold Standard Set
- Randomly samples N patents stratified by chemistry
- Provides CPC-verified ground truth for each
- Used as the fixed evaluation set for autoresearch loops

## Output

- `patent_data/quality_reports/validation_report.json` — Machine-readable results
- `patent_data/quality_reports/validation_summary.md` — Human-readable report
- `patent_data/quality_reports/gold_set.json` — Gold standard validation set
