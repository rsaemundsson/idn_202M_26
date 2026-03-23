---
name: patent-data
description: |
  Query, filter, and explore the 97k battery patent dataset. Search by chemistry,
  assignee, date range, CPC code, or keyword. Generate summary statistics and exports.

  Use this skill whenever the user asks ANY question about the patent data — how many
  patents exist for a chemistry, who the top assignees are, what patents were filed in a
  date range, keyword searches in patent titles/abstracts, or exporting subsets for analysis.
  Trigger on questions like "how many solid-state patents are there?", "show me CATL's patents",
  "what patents mention cathode material?", "export lithium-sulfur data", or even just
  "look up patents for Samsung". This is the go-to skill for any patent data question
  that doesn't require trend analysis or validation — just facts from the dataset.

allowed-tools:
  - Bash(python3 *)
  - Read
  - Glob
  - Grep
---

# Patent Data — Query & Filter Battery Patents

Search, filter, and summarize the 97,519 battery patent dataset.

## Prerequisites

- Python 3.9+ with pandas
- Patent data at `patent_data/enrichment/enriched_all_patents.csv`

## Quick Start

```bash
# Summary of entire dataset
python3 skills/patent-data/scripts/query_patents.py --summary

# Filter by chemistry
python3 skills/patent-data/scripts/query_patents.py --chemistry solid-state

# Filter by assignee
python3 skills/patent-data/scripts/query_patents.py --assignee "TOYOTA"

# Filter by date range
python3 skills/patent-data/scripts/query_patents.py --from-year 2020 --to-year 2024

# Combine filters
python3 skills/patent-data/scripts/query_patents.py --chemistry li-ion --assignee "SAMSUNG" --from-year 2018

# Export filtered results
python3 skills/patent-data/scripts/query_patents.py --chemistry sodium-ion --export sodium_ion_patents.csv

# Top assignees for a chemistry
python3 skills/patent-data/scripts/query_patents.py --chemistry solid-state --top-assignees 20

# Keyword search in titles/abstracts
python3 skills/patent-data/scripts/query_patents.py --keyword "cathode material"
```

## Output

- Terminal: summary table with counts, date ranges, top assignees
- `--export <file>`: filtered CSV for downstream analysis
- `--json`: output as JSON instead of table

## Data Fields Available

| Field | Description |
|-------|-------------|
| chemistry | Battery chemistry type (li-ion, solid-state, sodium-ion, etc.) |
| patent_number | Unique patent identifier |
| title | Patent title |
| abstract | Patent abstract |
| inventors | Inventor names (semicolon-separated) |
| assignees | Assignee organizations |
| filing_date | Date of patent filing |
| publication_date | Publication date |
| grant_date | Date patent was granted |
| cpc_classifications | CPC classification codes |
| forward_citations_count | Number of forward citations |
| claims_count | Number of claims |
| chemistry_confidence | Confidence of chemistry classification (0-1) |
| chemistry_source | How chemistry was classified (cpc, regex, original) |
| completeness_score | Data completeness (0-1) |
