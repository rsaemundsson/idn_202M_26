# Battery Technology — Data Collection

**Course:** IDN202M Technological Innovation, University of Iceland
**Branch:** `battery-data-collection`

This branch is the shared workspace for collecting and organizing data on battery technology innovation. Two other workspaces cover the project's remaining tracks:

| Branch | Focus |
|--------|-------|
| `battery-data-collection` | **Data collection** — patents, datasets, figures |
| *(TBD)* | Theoretical approach |
| *(TBD)* | Analysis of research papers |

## What's here

```
patent_data/
├── raw/              # Raw patent JSON files (13 patents, US/CN/EP/WO)
├── structured/       # Cleaned & structured versions
├── consolidated/     # Aggregated CSV, JSON, and summary stats
├── quality_reports/  # Data quality checks
├── uspto_raw/        # USPTO PPUBS TSV exports (gitignored)
└── scrape_progress.json

reference_system/
├── battery_technology.md        # Main reference text
├── battery_research_notes.md    # Research notes
├── battery_technology_plan.md   # Implementation plan
├── figures/                     # Generated charts (S-curves, cost, patents)
├── innovation_vs_invention.md   # Course topic reference
└── technological_change.md      # Course topic reference
```

## How to contribute

1. Clone and switch to this branch:
   ```bash
   git clone https://github.com/rsaemundsson/idn_202M_26.git
   cd idn_202M_26
   git checkout battery-data-collection
   ```

2. Add new data files to the appropriate directory under `patent_data/` or `reference_system/`.

3. Commit and push:
   ```bash
   git add <your-files>
   git commit -m "Add <description of data>"
   git push
   ```

## Ingesting USPTO patent data

If you have a TSV export from [USPTO PPUBS](https://ppubs.uspto.gov/pubwebapp/static/pages/landing.html):

1. Place the `.tsv` file in `patent_data/uspto_raw/` (this directory is gitignored).
2. Preview the column mapping:
   ```bash
   python3 scripts/parse_uspto_tsv.py patent_data/uspto_raw/battery_patents.tsv --dry-run
   ```
3. Run the full import:
   ```bash
   python3 scripts/parse_uspto_tsv.py patent_data/uspto_raw/battery_patents.tsv \
     --output-dir patent_data
   ```

The script writes per-patent JSON files to `patent_data/structured/`, updates the consolidated outputs in `patent_data/consolidated/`, and skips any patents that already exist.

## Data sources

- **Patents:** Google Patents, Espacenet, USPTO PPUBS (solid-state battery, Li-ion innovation)
- **Performance data:** Battery energy density (Wh/kg) across generations
- **Cost data:** Battery pack $/kWh trends (BloombergNEF, IEA)
- **Adoption data:** EV sales, grid storage deployment figures
