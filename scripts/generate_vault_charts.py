#!/usr/bin/env python3
"""
Generate per-chemistry mini charts for the Obsidian vault.

Produces for each chemistry with surprises:
  1. Filing trend line chart (yearly filings with trend)
  2. Top assignees horizontal bar chart
  3. S-curve overlay (if data available)

Also updates existing vault notes to embed the images.
"""

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENRICHED_CSV = os.path.join(REPO, "patent_data", "enrichment", "enriched_all_patents.csv")
SCURVE_JSON = os.path.join(REPO, "patent_data", "trends", "scurve_results.json")
SURPRISES_JSON = os.path.join(REPO, "patent_data", "surprises.json")
VAULT_DIR = os.path.join(REPO, "vault")
CHARTS_DIR = os.path.join(VAULT_DIR, "assets", "per-chemistry")

# Colors
ACCENT = "#10099F"
ACCENT_LIGHT = "#6B66CC"
HIGHLIGHT = "#E63946"
BG = "#FAFAFA"

plt.rcParams.update({
    "figure.facecolor": BG,
    "axes.facecolor": "white",
    "axes.edgecolor": "#CCCCCC",
    "axes.grid": True,
    "grid.alpha": 0.3,
    "font.size": 10,
    "figure.dpi": 150,
})


def load_patents(path):
    patents = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("filing_date") and len(row["filing_date"]) >= 4:
                try:
                    row["filing_year"] = int(row["filing_date"][:4])
                except ValueError:
                    row["filing_year"] = None
            else:
                row["filing_year"] = None
            patents.append(row)
    return patents


def chart_filing_trend(chem, year_counts, scurve_data, out_path):
    """Line chart of yearly filings with optional S-curve overlay."""
    years = sorted(y for y in year_counts if 1990 <= y <= 2025)
    if len(years) < 3:
        return False
    counts = [year_counts[y] for y in years]

    fig, ax = plt.subplots(figsize=(6, 3))
    ax.bar(years, counts, color=ACCENT, alpha=0.7, width=0.8, label="Filings")

    # 3-year rolling average
    if len(counts) >= 3:
        rolling = []
        for i in range(len(counts)):
            start = max(0, i - 1)
            end = min(len(counts), i + 2)
            rolling.append(sum(counts[start:end]) / (end - start))
        ax.plot(years, rolling, color=HIGHLIGHT, linewidth=2, label="3yr avg")

    # S-curve overlay if available
    if scurve_data and chem in scurve_data.get("chemistries", {}):
        chem_info = scurve_data["chemistries"][chem]
        best = chem_info.get("best_model", {})
        y_pred = best.get("y_pred", [])
        year_range = chem_info.get("year_range", [1990, 2024])
        if y_pred and year_range:
            pred_years = list(range(year_range[0], year_range[0] + len(y_pred)))
            # Convert cumulative S-curve to yearly (difference)
            yearly_pred = [y_pred[0]]
            for i in range(1, len(y_pred)):
                yearly_pred.append(max(0, y_pred[i] - y_pred[i - 1]))
            ax.plot(pred_years, yearly_pred, color="#2ECC71", linewidth=1.5,
                    linestyle="--", alpha=0.7, label=f"S-curve ({best.get('model', '')})")

    ax.set_title(f"{chem.replace('-', ' ').title()} — Filing Trend", fontsize=12, fontweight="bold")
    ax.set_xlabel("Year")
    ax.set_ylabel("Patents Filed")
    ax.legend(fontsize=8, loc="upper left")
    ax.set_xlim(1990, 2026)
    ax.xaxis.set_major_locator(mticker.MultipleLocator(5))
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return True


def chart_top_assignees(chem, assignee_counts, out_path, top_n=10):
    """Horizontal bar chart of top assignees."""
    top = assignee_counts.most_common(top_n)
    if len(top) < 2:
        return False

    names = [t[0][:35] for t in reversed(top)]
    values = [t[1] for t in reversed(top)]

    fig, ax = plt.subplots(figsize=(6, max(2.5, len(top) * 0.35)))
    bars = ax.barh(names, values, color=ACCENT, alpha=0.8)

    # Highlight the top one
    if bars:
        bars[-1].set_color(HIGHLIGHT)

    ax.set_title(f"{chem.replace('-', ' ').title()} — Top Assignees", fontsize=12, fontweight="bold")
    ax.set_xlabel("Patents")

    for bar, val in zip(bars, values):
        ax.text(bar.get_width() + max(values) * 0.02, bar.get_y() + bar.get_height() / 2,
                str(val), va="center", fontsize=8)

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return True


def chart_chemistry_comparison(chem_totals, out_path):
    """Overview bar chart of all chemistries (for dashboard)."""
    # Sort by count, exclude 'other'
    items = sorted(
        [(c, n) for c, n in chem_totals.items() if c != "other"],
        key=lambda x: x[1], reverse=True
    )
    if not items:
        return False

    names = [c.replace("-", " ").title() for c, _ in items]
    values = [n for _, n in items]

    fig, ax = plt.subplots(figsize=(8, max(3, len(items) * 0.35)))
    colors = [HIGHLIGHT if c in ("li-ion", "solid-state", "sodium-ion") else ACCENT
              for c, _ in items]
    bars = ax.barh(list(reversed(names)), list(reversed(values)),
                   color=list(reversed(colors)), alpha=0.8)
    ax.set_title("Patent Count by Chemistry", fontsize=14, fontweight="bold")
    ax.set_xlabel("Total Patents")

    for bar, val in zip(bars, reversed(values)):
        ax.text(bar.get_width() + max(values) * 0.01, bar.get_y() + bar.get_height() / 2,
                f"{val:,}", va="center", fontsize=8)

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    return True


def update_chemistry_notes(vault_dir, generated_charts):
    """Add image embeds to existing chemistry notes."""
    chem_dir = os.path.join(vault_dir, "chemistries")
    for chem, charts in generated_charts.items():
        note_path = os.path.join(chem_dir, f"{chem}.md")
        if not os.path.exists(note_path):
            continue
        with open(note_path, "r") as f:
            content = f.read()

        # Don't add images twice
        if "assets/per-chemistry" in content:
            continue

        # Build image section
        img_section = "\n## Charts\n\n"
        if "trend" in charts:
            img_section += f"### Filing Trend\n![[assets/per-chemistry/{chem}-trend.png]]\n\n"
        if "assignees" in charts:
            img_section += f"### Top Assignees\n![[assets/per-chemistry/{chem}-assignees.png]]\n\n"

        # Insert before "## Related Discoveries" or "## Notes"
        for marker in ("## Related Discoveries", "## Surprises Found", "## Notes"):
            if marker in content:
                content = content.replace(marker, img_section + marker)
                break
        else:
            content += img_section

        with open(note_path, "w") as f:
            f.write(content)


def update_dashboard(vault_dir):
    """Add overview charts to dashboard."""
    dash_path = os.path.join(vault_dir, "Dashboard.md")
    if not os.path.exists(dash_path):
        return
    with open(dash_path, "r") as f:
        content = f.read()

    if "assets/" in content:
        return  # Already has images

    img_section = """## Overview Charts

### Chemistry Distribution
![[assets/per-chemistry/overview-chemistries.png]]

### Existing Analysis

| Chart | Description |
|-------|-------------|
| ![[assets/charts/temporal_trends.png\\|400]] | Filing trends over time |
| ![[assets/charts/scurve_fits.png\\|400]] | S-curve model fits |
| ![[assets/charts/chemistry_overview.png\\|400]] | Chemistry breakdown |
| ![[assets/charts/patent_vs_market.png\\|400]] | Patent vs market correlation |
| ![[assets/charts/market_correlation.png\\|400]] | Market correlation analysis |

"""
    # Insert before "## How to Use"
    if "## How to Use" in content:
        content = content.replace("## How to Use", img_section + "## How to Use")
    else:
        content += img_section

    with open(dash_path, "w") as f:
        f.write(content)


def update_discovery_notes(vault_dir, surprises):
    """Add chemistry chart embeds to relevant discovery notes."""
    disc_dir = os.path.join(vault_dir, "discoveries")
    if not os.path.exists(disc_dir):
        return

    for fname in os.listdir(disc_dir):
        if not fname.endswith(".md"):
            continue
        fpath = os.path.join(disc_dir, fname)
        with open(fpath, "r") as f:
            content = f.read()

        if "assets/per-chemistry" in content:
            continue

        # Extract chemistry from frontmatter
        chem_match = re.search(r"^chemistry:\s*(.+)$", content, re.MULTILINE)
        if not chem_match:
            continue
        chem = chem_match.group(1).strip()
        if not chem:
            continue

        trend_path = os.path.join(CHARTS_DIR, f"{chem}-trend.png")
        if not os.path.exists(trend_path):
            continue

        # Add chart reference before "## Notes"
        chart_ref = f"\n## Chemistry Trend\n![[assets/per-chemistry/{chem}-trend.png]]\n\n"
        if "## Notes" in content:
            content = content.replace("## Notes", chart_ref + "## Notes")

        with open(fpath, "w") as f:
            f.write(content)


def main():
    print("Loading patent data...")
    patents = load_patents(ENRICHED_CSV)
    print(f"  {len(patents)} patents loaded")

    # Load S-curve data
    scurve_data = None
    if os.path.exists(SCURVE_JSON):
        with open(SCURVE_JSON) as f:
            scurve_data = json.load(f)

    # Load surprises to know which chemistries to chart
    with open(SURPRISES_JSON) as f:
        surprises = json.load(f)

    # Get chemistries that have surprises
    target_chems = set()
    for s in surprises.get("surprises", []):
        if s.get("chemistry"):
            target_chems.add(s["chemistry"])
    print(f"  Charting {len(target_chems)} chemistries with surprises")

    # Build per-chemistry data
    chem_year = defaultdict(Counter)
    chem_assignees = defaultdict(Counter)
    chem_totals = Counter()
    for p in patents:
        if p["chemistry"] == "other":
            continue
        chem_totals[p["chemistry"]] += 1
        if p["filing_year"]:
            chem_year[p["chemistry"]][p["filing_year"]] += 1
        if p.get("assignees"):
            for a in p["assignees"].split("; "):
                a = a.strip()
                if a:
                    chem_assignees[p["chemistry"]][a] += 1

    os.makedirs(CHARTS_DIR, exist_ok=True)
    generated = {}  # chem -> set of chart types

    # Per-chemistry charts
    for chem in target_chems:
        generated[chem] = set()

        trend_path = os.path.join(CHARTS_DIR, f"{chem}-trend.png")
        if chart_filing_trend(chem, chem_year.get(chem, {}), scurve_data, trend_path):
            generated[chem].add("trend")
            print(f"  ✓ {chem} filing trend")

        assignee_path = os.path.join(CHARTS_DIR, f"{chem}-assignees.png")
        if chart_top_assignees(chem, chem_assignees.get(chem, Counter()), assignee_path):
            generated[chem].add("assignees")
            print(f"  ✓ {chem} top assignees")

    # Overview chart
    overview_path = os.path.join(CHARTS_DIR, "overview-chemistries.png")
    if chart_chemistry_comparison(chem_totals, overview_path):
        print(f"  ✓ Overview chemistry comparison")

    # Update vault notes with image embeds
    print("\nUpdating vault notes with chart embeds...")
    update_chemistry_notes(VAULT_DIR, generated)
    update_dashboard(VAULT_DIR)
    update_discovery_notes(VAULT_DIR, surprises)

    total_charts = sum(len(v) for v in generated.values()) + 1  # +1 for overview
    print(f"\n{'='*50}")
    print(f"Generated {total_charts} charts in {CHARTS_DIR}")
    print(f"Updated chemistry notes, dashboard, and discovery notes with embeds")


if __name__ == "__main__":
    main()
