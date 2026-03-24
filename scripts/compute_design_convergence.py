#!/usr/bin/env python3
"""Compute design convergence index per chemistry using CPC subclass diversity.

Implements the Utterback-Abernathy dominant design framework:
  - Fluid phase (HHI < 0.15): many competing designs, high product innovation
  - Transitional phase (0.15-0.40): convergence underway, dominant design emerging
  - Specific phase (> 0.40): dominant design emerged, process innovation dominates

Output:
  patent_data/trends/design_convergence.json

Usage:
    python3 scripts/compute_design_convergence.py
    python3 scripts/compute_design_convergence.py --dry-run
"""

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENRICHED_CSV = PROJECT_ROOT / "patent_data" / "enrichment" / "enriched_all_patents.csv"
SCURVE_JSON = PROJECT_ROOT / "patent_data" / "trends" / "scurve_results.json"
OUTPUT_JSON = PROJECT_ROOT / "patent_data" / "trends" / "design_convergence.json"

csv.field_size_limit(sys.maxsize)

# Utterback-Abernathy phase thresholds
UA_FLUID_MAX = 0.15
UA_TRANSITIONAL_MAX = 0.40


def parse_cpc_groups(cpc_str):
    """Extract CPC main groups (e.g., 'H01M10' from 'H01M10/052') from semicolon-delimited string."""
    groups = set()
    if not cpc_str or not isinstance(cpc_str, str):
        return groups
    for code in cpc_str.split(";"):
        code = code.strip()
        if not code:
            continue
        # CPC format: section(1) + class(2) + subclass(1) + group(1-3) / subgroup
        # e.g., H01M10/052 -> main group = H01M10
        slash_idx = code.find("/")
        if slash_idx > 0:
            groups.add(code[:slash_idx])
        elif len(code) >= 4:
            groups.add(code)
    return groups


def compute_hhi(counts):
    """Compute Herfindahl-Hirschman Index from a Counter."""
    total = sum(counts.values())
    if total == 0:
        return 0.0
    return sum((count / total) ** 2 for count in counts.values())


def classify_ua_phase(hhi):
    """Map HHI to Utterback-Abernathy phase."""
    if hhi < UA_FLUID_MAX:
        return "fluid"
    elif hhi <= UA_TRANSITIONAL_MAX:
        return "transitional"
    else:
        return "specific"


def compute_convergence(csv_path, scurve_path=None):
    """Compute CPC group diversity and HHI per chemistry per year.

    Returns:
        convergence: {chemistry: {year: {hhi, distinct_groups, total, top_groups, ua_phase}}}
        transitions: [{chemistry, year, from_phase, to_phase}]
    """
    # Collect CPC group counts per chemistry per year
    chem_year_groups = defaultdict(lambda: defaultdict(Counter))

    print("  Reading patents and extracting CPC groups...")
    with open(csv_path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            chem = row.get("chemistry", "other")
            if chem == "other":
                continue
            filing_date = row.get("filing_date", "")
            if not filing_date or len(filing_date) < 4:
                continue
            try:
                year = int(filing_date[:4])
            except ValueError:
                continue

            cpc_groups = parse_cpc_groups(row.get("cpc_classifications", ""))
            for group in cpc_groups:
                chem_year_groups[chem][year][group] += 1

    # Load S-curve data for cross-referencing
    scurve_stages = {}
    if scurve_path and Path(scurve_path).exists():
        with open(scurve_path) as f:
            scurve = json.load(f)
        for chem, data in scurve.get("chemistries", {}).items():
            scurve_stages[chem] = data.get("lifecycle_stage", "unknown")

    # Compute HHI per chemistry per year
    convergence = {}
    for chem in sorted(chem_year_groups):
        convergence[chem] = {}
        for year in sorted(chem_year_groups[chem]):
            counts = chem_year_groups[chem][year]
            hhi = compute_hhi(counts)
            total = sum(counts.values())
            top_groups = counts.most_common(5)
            phase = classify_ua_phase(hhi)

            convergence[chem][str(year)] = {
                "hhi": round(hhi, 4),
                "distinct_groups": len(counts),
                "total_patents": total,
                "top_groups": [{"group": g, "count": c, "share_pct": round(c / total * 100, 1)}
                               for g, c in top_groups],
                "ua_phase": phase,
            }

    # Detect phase transitions
    transitions = []
    for chem, years in convergence.items():
        sorted_years = sorted(years.keys())
        for i in range(1, len(sorted_years)):
            prev_year = sorted_years[i - 1]
            curr_year = sorted_years[i]
            prev_phase = years[prev_year]["ua_phase"]
            curr_phase = years[curr_year]["ua_phase"]
            if prev_phase != curr_phase:
                transitions.append({
                    "chemistry": chem,
                    "year": int(curr_year),
                    "from_phase": prev_phase,
                    "to_phase": curr_phase,
                    "hhi_before": years[prev_year]["hhi"],
                    "hhi_after": years[curr_year]["hhi"],
                })

    # Compute current (latest year) summary per chemistry
    summary = {}
    for chem, years in convergence.items():
        if not years:
            continue
        latest_year = max(years.keys())
        latest = years[latest_year]
        # Trend: compare last 3 years of HHI
        recent_years = sorted(years.keys())[-3:]
        recent_hhi = [years[y]["hhi"] for y in recent_years]
        if len(recent_hhi) >= 2:
            trend = "increasing" if recent_hhi[-1] > recent_hhi[0] + 0.02 else \
                    "decreasing" if recent_hhi[-1] < recent_hhi[0] - 0.02 else "stable"
        else:
            trend = "unknown"

        summary[chem] = {
            "current_phase": latest["ua_phase"],
            "current_hhi": latest["hhi"],
            "trend": trend,
            "scurve_stage": scurve_stages.get(chem, "unknown"),
        }

    return convergence, transitions, summary


def main():
    parser = argparse.ArgumentParser(description="Compute design convergence index (Utterback-Abernathy)")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing")
    parser.add_argument("--csv", default=str(ENRICHED_CSV), help="Input CSV path")
    parser.add_argument("--scurve-json", default=str(SCURVE_JSON), help="S-curve results JSON")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"Error: {csv_path} not found", file=sys.stderr)
        sys.exit(1)

    print("Design Convergence Index (Utterback-Abernathy)")
    print("=" * 50)

    convergence, transitions, summary = compute_convergence(csv_path, args.scurve_json)

    # Print summary
    print(f"\n  Chemistry convergence summary:")
    print(f"  {'Chemistry':20s}  {'Phase':14s}  {'HHI':>6s}  {'Trend':>10s}  {'S-curve':>10s}")
    print(f"  {'-'*20}  {'-'*14}  {'-'*6}  {'-'*10}  {'-'*10}")
    for chem in sorted(summary, key=lambda c: -summary[c]["current_hhi"]):
        s = summary[chem]
        print(f"  {chem:20s}  {s['current_phase']:14s}  {s['current_hhi']:6.3f}  "
              f"{s['trend']:>10s}  {s['scurve_stage']:>10s}")

    if transitions:
        print(f"\n  Phase transitions detected: {len(transitions)}")
        for t in transitions[-10:]:  # Show most recent
            print(f"    {t['chemistry']} {t['year']}: {t['from_phase']} -> {t['to_phase']} "
                  f"(HHI {t['hhi_before']:.3f} -> {t['hhi_after']:.3f})")

    if args.dry_run:
        print("\n  [DRY RUN] Would write to:", OUTPUT_JSON)
        return

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    output = {
        "description": "Design convergence index per chemistry (Utterback-Abernathy model)",
        "analysis_date": datetime.now().isoformat(),
        "phase_thresholds": {
            "fluid": f"HHI < {UA_FLUID_MAX}",
            "transitional": f"{UA_FLUID_MAX} <= HHI <= {UA_TRANSITIONAL_MAX}",
            "specific": f"HHI > {UA_TRANSITIONAL_MAX}",
        },
        "summary": summary,
        "phase_transitions": transitions,
        "convergence_by_chemistry": convergence,
    }
    with open(OUTPUT_JSON, "w") as f:
        json.dump(output, f, indent=2)
    print(f"\n  Wrote {OUTPUT_JSON}")
    print("Done!")


if __name__ == "__main__":
    main()
