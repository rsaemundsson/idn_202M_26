#!/usr/bin/env python3
"""
Obsidian vault generator for patent surprise data.

Reads the surprise log from detect_surprises.py and the enriched patent
dataset, then generates an Obsidian-compatible vault with:
  - Discovery notes (one per surprise finding)
  - Patent notes (only for patents referenced by discoveries)
  - Chemistry index notes (one per technology area)
  - A dashboard MOC (Map of Content) as the vault entry point

All notes use YAML frontmatter and [[wikilinks]] for Obsidian graph view.
"""

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SURPRISES_JSON = os.path.join(REPO, "patent_data", "surprises.json")
ENRICHED_CSV = os.path.join(REPO, "patent_data", "enrichment", "enriched_all_patents.csv")
SCURVE_JSON = os.path.join(REPO, "patent_data", "trends", "scurve_results.json")
SUMMARY_JSON = os.path.join(REPO, "patent_data", "consolidated", "summary_stats.json")
VAULT_DIR = os.path.join(REPO, "vault")


def sanitize_filename(name):
    """Make a string safe for use as a filename."""
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = re.sub(r'\s+', '-', name.strip())
    return name[:100]


def load_patents_by_number(csv_path, needed_numbers):
    """Load only the patents we need (referenced by surprises)."""
    patents = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["patent_number"] in needed_numbers:
                for field in ("forward_citations_count", "backward_citations_count", "claims_count"):
                    try:
                        row[field] = int(row[field]) if row[field] else 0
                    except ValueError:
                        row[field] = 0
                try:
                    row["completeness_score"] = float(row["completeness_score"]) if row["completeness_score"] else 0.0
                except ValueError:
                    row["completeness_score"] = 0.0
                patents[row["patent_number"]] = row
    return patents


def write_note(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


# ---------------------------------------------------------------------------
# Note generators
# ---------------------------------------------------------------------------

def generate_discovery_note(surprise, index):
    """Generate an Obsidian note for a single surprise finding."""
    s = surprise
    stype = s["type"]
    slug = sanitize_filename(s["summary"][:60])
    filename = f"{index:03d}-{slug}.md"

    # Build tags
    tags = [f"surprise/{stype}", f"severity/{s['severity']}"]
    if s.get("chemistry"):
        tags.append(f"chemistry/{s['chemistry']}")

    # Build links
    links = []
    if s.get("chemistry"):
        links.append(f"[[{s['chemistry']}]]")
    if s.get("patent_number"):
        links.append(f"[[{s['patent_number']}]]")
    if s.get("assignee"):
        links.append(f"[[{sanitize_filename(s['assignee'])}]]")
    if s.get("assignees"):
        for a in s["assignees"].split("; ")[:3]:
            a = a.strip()
            if a:
                links.append(f"[[{sanitize_filename(a)}]]")

    frontmatter = {
        "type": stype,
        "severity": s["severity"],
        "chemistry": s.get("chemistry", ""),
        "date": datetime.now().strftime("%Y-%m-%d"),
        "tags": tags,
    }

    # Type-specific details
    details = ""
    if stype == "filing_spike":
        details = f"""## Filing Rate Anomaly

| Metric | Value |
|--------|-------|
| Chemistry | {s['chemistry']} |
| Year | {s['year']} |
| Direction | **{s['direction']}** |
| Previous year filings | {s['filings_previous']} |
| Current year filings | {s['filings_current']} |
| Change | {s['change_pct']:+.1f}% |
| Z-score | {s['z_score']} |

**Why this matters:** A z-score of {s['z_score']} means this change is {abs(s['z_score']):.1f} standard deviations from the norm for {s['chemistry']}. This could indicate a technology breakthrough, policy change, or market shift."""

    elif stype == "assignee_anomaly":
        details = f"""## Unexpected Technology Diversification

| Metric | Value |
|--------|-------|
| Company | {s['assignee']} |
| Unexpected chemistry | {s['chemistry']} |
| Patents in this area | {s['patent_count']} |
| Portfolio share | {s['portfolio_share_pct']}% |
| Primary focus | {s['primary_chemistry']} |
| Total portfolio | {s['total_patents']} patents |

**Why this matters:** {s['assignee']} primarily works in {s['primary_chemistry']} but has {s['patent_count']} patents in {s['chemistry']}. This could signal strategic diversification or an emerging cross-technology play."""

    elif stype == "citation_outlier":
        details = f"""## Highly Cited Patent

| Metric | Value |
|--------|-------|
| Patent | [[{s['patent_number']}]] |
| Title | {s['title']} |
| Forward citations | **{s['forward_citations']}** |
| Chemistry average | {s['chemistry_mean']} |
| Z-score | {s['z_score']} |
| Filing year | {s.get('filing_year', 'unknown')} |

**Why this matters:** This patent has {s['forward_citations']} forward citations vs. a chemistry average of {s['chemistry_mean']:.0f}. Highly cited patents often represent foundational innovations."""

    elif stype == "scurve_conflict":
        details = f"""## S-Curve vs. Reality Mismatch

| Metric | Value |
|--------|-------|
| Chemistry | {s['chemistry']} |
| S-curve stage | **{s['scurve_stage']}** ({s['pct_of_k']}% of carrying capacity) |
| Filings 2019–2021 | {s['prior_filings_2019_2021']} |
| Filings 2022–2024 | {s['recent_filings_2022_2024']} |
| Momentum | {s['momentum_pct']:+.1f}% |

**Why this matters:** The S-curve model predicts {s['chemistry']} is in {s['scurve_stage']}, but filing momentum tells a different story. Either the model is wrong or something fundamental changed."""

    elif stype == "classification_gap":
        details = f"""## Unclassified High-Impact Patent

| Metric | Value |
|--------|-------|
| Patent | [[{s['patent_number']}]] |
| Title | {s['title']} |
| Forward citations | {s['forward_citations']} |
| Filing year | {s.get('filing_year', 'unknown')} |
| CPC codes | `{s.get('cpc_codes', '')[:100]}` |

**Why this matters:** This patent has {s['forward_citations']} citations but is classified as "other". It likely belongs to a real chemistry category and may be skewing analysis."""

    elif stype == "concentration":
        top3_lines = "\n".join(
            f"| {a['name'][:50]} | {a['count']} | {a['share_pct']}% |"
            for a in s.get("top3_assignees", [])
        )
        details = f"""## Market Concentration

| Metric | Value |
|--------|-------|
| Chemistry | {s['chemistry']} |
| Herfindahl Index | **{s['hhi']}** |
| Top 3 share | {s['top3_share_pct']}% |
| Total patents | {s['total_patents']} |

### Top Assignees

| Company | Patents | Share |
|---------|---------|-------|
{top3_lines}

**Why this matters:** An HHI above 0.25 indicates high concentration. {"This market is highly concentrated — a few players dominate." if s['hhi'] > 0.25 else "Moderate concentration — worth watching."}"""

    content = f"""---
{_yaml_dump(frontmatter)}---

# {s['summary']}

{details}

## Links

{chr(10).join('- ' + l for l in links)}

## Notes

_Add your observations below this line._

"""
    return filename, content


def _yaml_dump(d, indent=0):
    """Simple YAML serializer for frontmatter."""
    lines = []
    prefix = "  " * indent
    for k, v in d.items():
        if isinstance(v, list):
            lines.append(f"{prefix}{k}:")
            for item in v:
                lines.append(f"{prefix}  - {item}")
        elif isinstance(v, dict):
            lines.append(f"{prefix}{k}:")
            lines.append(_yaml_dump(v, indent + 1))
        else:
            lines.append(f"{prefix}{k}: {v}")
    return "\n".join(lines) + "\n"


def generate_patent_note(patent):
    """Generate an Obsidian note for a single patent."""
    p = patent
    tags = [f"chemistry/{p['chemistry']}", "patent"]
    if p.get("legal_status"):
        tags.append(f"status/{sanitize_filename(p['legal_status']).lower()}")

    assignees = [a.strip() for a in p.get("assignees", "").split("; ") if a.strip()]
    inventors = [i.strip() for i in p.get("inventors", "").split("; ") if i.strip()]

    frontmatter = {
        "type": "patent",
        "patent_number": p["patent_number"],
        "chemistry": p["chemistry"],
        "filing_date": p.get("filing_date", ""),
        "forward_citations": p["forward_citations_count"],
        "completeness": p["completeness_score"],
        "tags": tags,
    }

    links = [f"[[{p['chemistry']}]]"]
    for a in assignees[:5]:
        links.append(f"[[{sanitize_filename(a)}]]")

    content = f"""---
{_yaml_dump(frontmatter)}---

# {p['patent_number']}: {p.get('title', 'Untitled')[:100]}

## Metadata

| Field | Value |
|-------|-------|
| Chemistry | [[{p['chemistry']}]] |
| Filing date | {p.get('filing_date', '')} |
| Grant date | {p.get('grant_date', '')} |
| Legal status | {p.get('legal_status', '')} |
| Forward citations | {p['forward_citations_count']} |
| Backward citations | {p['backward_citations_count']} |
| Claims | {p['claims_count']} |
| Assignees | {', '.join(assignees[:5])} |
| Inventors | {', '.join(inventors[:5])} |

## Abstract

{p.get('abstract', '_No abstract available._')[:500]}

## CPC Classifications

`{p.get('cpc_classifications', '')[:200]}`

## Links

{chr(10).join('- ' + l for l in links)}

## Notes

_Add your observations below this line._

"""
    return content


def generate_chemistry_note(chemistry, summary_stats, scurve_data, surprise_counts):
    """Generate an index note for a chemistry category."""
    stats = summary_stats or {}
    count = stats.get("by_chemistry", stats.get("by_chemistry", {})).get(chemistry, 0)

    scurve_info = ""
    if scurve_data and chemistry in scurve_data.get("chemistries", {}):
        chem_data = scurve_data["chemistries"][chemistry]
        best = chem_data.get("best_model", {})
        lifecycle_ratio = chem_data.get("lifecycle_ratio", 0)
        pct_k = lifecycle_ratio * 100 if lifecycle_ratio else 0
        scurve_info = f"""## S-Curve Analysis

| Metric | Value |
|--------|-------|
| Lifecycle stage | **{chem_data.get('lifecycle_stage', 'unknown')}** |
| % of carrying capacity | {pct_k:.1f}% |
| Best model | {best.get('model', 'unknown')} |
| R² | {best.get('r_squared', 0):.4f} |
| Estimated K | {best.get('params_named', {}).get('K', 'N/A')} |
"""

    surprises_by_type = surprise_counts.get(chemistry, {})
    surprise_lines = "\n".join(
        f"| {t} | {c} |" for t, c in sorted(surprises_by_type.items())
    ) if surprises_by_type else "| _none_ | 0 |"

    content = f"""---
type: chemistry
chemistry: {chemistry}
total_patents: {count}
tags:
  - chemistry/{chemistry}
  - index
---

# {chemistry.replace('-', ' ').title()}

## Overview

| Metric | Value |
|--------|-------|
| Total patents | {count} |

{scurve_info}

## Surprises Found

| Type | Count |
|------|-------|
{surprise_lines}

## Related Discoveries

_Discovery notes linking to this chemistry will appear in the graph view._

## Notes

_Add your observations below this line._

"""
    return content


def generate_dashboard(surprises_data, summary_stats):
    """Generate the main vault entry point (MOC)."""
    s = surprises_data
    by_type = s.get("by_type", {})
    by_severity = s.get("by_severity", {})

    type_lines = "\n".join(f"| {t} | {c} |" for t, c in sorted(by_type.items()))
    severity_lines = "\n".join(f"| {t} | {c} |" for t, c in sorted(by_severity.items()))

    # Top surprises by severity
    high_surprises = [x for x in s.get("surprises", []) if x["severity"] == "high"]

    high_list = "\n".join(
        f"- [[discoveries/{i:03d}-{sanitize_filename(x['summary'][:60])}|{x['summary'][:80]}]]"
        for i, x in enumerate(s.get("surprises", []), 1)
        if x["severity"] == "high"
    )[:3000]

    # Chemistry links
    chemistries = set()
    for x in s.get("surprises", []):
        if x.get("chemistry"):
            chemistries.add(x["chemistry"])

    chem_links = "\n".join(f"- [[{c}]]" for c in sorted(chemistries))

    content = f"""---
type: dashboard
date: {datetime.now().strftime('%Y-%m-%d')}
tags:
  - MOC
  - dashboard
---

# Patent Analysis Dashboard

> Auto-generated by the surprise detection pipeline.
> Last run: {s.get('analysis_date', 'unknown')}

## Summary

| Metric | Value |
|--------|-------|
| Patents analyzed | {s.get('total_patents_analyzed', 0):,} |
| Total surprises | {s.get('total_surprises', 0)} |

### By Type

| Type | Count |
|------|-------|
{type_lines}

### By Severity

| Severity | Count |
|----------|-------|
{severity_lines}

## High-Priority Findings

{high_list if high_list else "_No high-severity surprises found._"}

## Chemistries with Surprises

{chem_links}

## How to Use This Vault

1. **Graph view** — Open Obsidian's graph view to see connections between discoveries, patents, and chemistries
2. **Discoveries** — Browse `discoveries/` for agent-flagged anomalies
3. **Your notes** — Add observations in `notes/`. Link to discoveries with `[[wikilinks]]`
4. **Tags** — Filter by `#surprise/filing_spike`, `#severity/high`, `#chemistry/solid-state`, etc.

## Notes

_Add your high-level observations here._

"""
    return content


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Generate Obsidian vault from surprise data")
    parser.add_argument("--surprises", default=SURPRISES_JSON, help="Path to surprises.json")
    parser.add_argument("--enriched-csv", default=ENRICHED_CSV, help="Path to enriched CSV")
    parser.add_argument("--scurve-json", default=SCURVE_JSON, help="Path to S-curve results")
    parser.add_argument("--summary-json", default=SUMMARY_JSON, help="Path to summary stats")
    parser.add_argument("--vault-dir", default=VAULT_DIR, help="Output vault directory")
    args = parser.parse_args()

    # Load surprises
    print(f"Loading surprises from {args.surprises}...")
    with open(args.surprises) as f:
        surprises_data = json.load(f)
    surprises = surprises_data.get("surprises", [])
    print(f"  {len(surprises)} surprises loaded")

    # Collect patent numbers referenced by surprises
    needed_patents = set()
    for s in surprises:
        if s.get("patent_number"):
            needed_patents.add(s["patent_number"])
    print(f"  {len(needed_patents)} patents referenced")

    # Load referenced patents
    patents_by_num = {}
    if needed_patents:
        print(f"Loading referenced patents from {args.enriched_csv}...")
        patents_by_num = load_patents_by_number(args.enriched_csv, needed_patents)
        print(f"  {len(patents_by_num)} patents loaded")

    # Load S-curve data
    scurve_data = None
    if os.path.exists(args.scurve_json):
        with open(args.scurve_json) as f:
            scurve_data = json.load(f)

    # Load summary stats
    summary_stats = None
    if os.path.exists(args.summary_json):
        with open(args.summary_json) as f:
            summary_stats = json.load(f)

    # Create vault directories
    for subdir in ("discoveries", "patents", "chemistries", "notes"):
        os.makedirs(os.path.join(args.vault_dir, subdir), exist_ok=True)

    # Generate discovery notes
    print("\nGenerating discovery notes...")
    surprise_chem_counts = defaultdict(Counter)
    for i, s in enumerate(surprises, 1):
        filename, content = generate_discovery_note(s, i)
        write_note(os.path.join(args.vault_dir, "discoveries", filename), content)
        if s.get("chemistry"):
            surprise_chem_counts[s["chemistry"]][s["type"]] += 1
    print(f"  Generated {len(surprises)} discovery notes")

    # Generate patent notes
    print("Generating patent notes...")
    for pnum, patent in patents_by_num.items():
        content = generate_patent_note(patent)
        write_note(os.path.join(args.vault_dir, "patents", f"{sanitize_filename(pnum)}.md"), content)
    print(f"  Generated {len(patents_by_num)} patent notes")

    # Generate chemistry index notes
    print("Generating chemistry index notes...")
    chemistries = set()
    for s in surprises:
        if s.get("chemistry"):
            chemistries.add(s["chemistry"])
    for chem in chemistries:
        content = generate_chemistry_note(chem, summary_stats, scurve_data, surprise_chem_counts)
        write_note(os.path.join(args.vault_dir, "chemistries", f"{chem}.md"), content)
    print(f"  Generated {len(chemistries)} chemistry notes")

    # Generate dashboard
    print("Generating dashboard...")
    dashboard = generate_dashboard(surprises_data, summary_stats)
    write_note(os.path.join(args.vault_dir, "Dashboard.md"), dashboard)

    # Create a starter note in notes/
    starter = """---
type: personal
date: """ + datetime.now().strftime('%Y-%m-%d') + """
tags:
  - notes
---

# My Observations

Use this space for your own observations and connections.

Link to discoveries with [[wikilinks]], e.g.:
- [[Dashboard]] — Main entry point
- [[solid-state]] — Chemistry index

## Open Questions

-

## Connections I See

-

"""
    starter_path = os.path.join(args.vault_dir, "notes", "observations.md")
    if not os.path.exists(starter_path):
        write_note(starter_path, starter)

    # Summary
    total_notes = len(surprises) + len(patents_by_num) + len(chemistries) + 2
    print(f"\n{'='*50}")
    print(f"Vault generated at: {args.vault_dir}")
    print(f"Total notes: {total_notes}")
    print(f"  Discoveries: {len(surprises)}")
    print(f"  Patents: {len(patents_by_num)}")
    print(f"  Chemistries: {len(chemistries)}")
    print(f"  Dashboard: 1")
    print(f"  Starter note: 1")
    print(f"\nOpen in Obsidian: File → Open Vault → {args.vault_dir}")


if __name__ == "__main__":
    main()
