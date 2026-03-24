#!/usr/bin/env python3
"""
Surprise detection for patent data.

Analyzes the enriched patent dataset and S-curve results to find
statistical anomalies, unexpected patterns, and edge cases worth
human investigation. Outputs a structured surprise log (JSON) that
the vault generator consumes.

Surprise categories:
  - filing_spike      : Sudden year-over-year change in filing rate for a chemistry
  - assignee_anomaly  : Company filing in an unexpected technology area
  - citation_outlier  : Patent with unusually high/low citation counts
  - scurve_conflict   : S-curve stage contradicts recent filing momentum
  - classification_gap: High-value patent stuck in "other" category
  - concentration     : Technology area dominated by very few assignees (Herfindahl)
"""

import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime
from math import log
from statistics import mean, stdev

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENRICHED_CSV = os.path.join(REPO, "patent_data", "enrichment", "enriched_all_patents.csv")
SCURVE_JSON = os.path.join(REPO, "patent_data", "trends", "scurve_results.json")
SUMMARY_JSON = os.path.join(REPO, "patent_data", "consolidated", "summary_stats.json")
OUTPUT_JSON = os.path.join(REPO, "patent_data", "surprises.json")


def load_patents(path):
    patents = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Parse numeric fields
            for field in ("forward_citations_count", "backward_citations_count", "claims_count"):
                try:
                    row[field] = int(row[field]) if row[field] else 0
                except ValueError:
                    row[field] = 0
            try:
                row["completeness_score"] = float(row["completeness_score"]) if row["completeness_score"] else 0.0
            except ValueError:
                row["completeness_score"] = 0.0
            # Extract filing year
            if row.get("filing_date") and len(row["filing_date"]) >= 4:
                try:
                    row["filing_year"] = int(row["filing_date"][:4])
                except ValueError:
                    row["filing_year"] = None
            else:
                row["filing_year"] = None
            patents.append(row)
    return patents


def load_scurve(path):
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def load_summary(path):
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Surprise detectors
# ---------------------------------------------------------------------------

def estimate_data_completeness(year_counts, current_year=None):
    """Estimate whether recent years have complete data.

    Returns a dict of {year: completeness_estimate} for years that may have
    incomplete data. A year is flagged as potentially incomplete if its count
    is <30% of the trailing 3-year average.
    """
    if current_year is None:
        current_year = datetime.now().year
    years = sorted(year_counts.keys())
    if len(years) < 4:
        return {}

    incomplete = {}
    # Only check the last 2 years (most likely to have collection gaps)
    for y in range(current_year - 1, current_year + 1):
        if y not in year_counts:
            continue
        # Trailing 3-year average (years y-3 to y-1)
        trailing = [year_counts.get(yr, 0) for yr in range(y - 3, y)]
        trailing = [v for v in trailing if v > 0]
        if not trailing:
            continue
        avg = sum(trailing) / len(trailing)
        if avg > 0 and year_counts[y] < avg * 0.30:
            completeness = year_counts[y] / avg
            incomplete[y] = round(completeness, 2)

    return incomplete


def detect_filing_spikes(patents, threshold_z=2.0):
    """Find years where a chemistry's filing rate jumps or drops unusually."""
    surprises = []
    current_year = datetime.now().year

    # Group by chemistry -> year -> count
    chem_year = defaultdict(Counter)
    for p in patents:
        if p["filing_year"] and p["chemistry"] != "other":
            chem_year[p["chemistry"]][p["filing_year"]] += 1

    for chem, year_counts in chem_year.items():
        years = sorted(year_counts.keys())
        if len(years) < 5:
            continue

        # Check for data completeness issues in recent years
        incomplete_years = estimate_data_completeness(year_counts, current_year)

        # Flag data gaps as their own surprise type
        for gap_year, completeness in incomplete_years.items():
            trailing = [year_counts.get(yr, 0) for yr in range(gap_year - 3, gap_year)]
            trailing = [v for v in trailing if v > 0]
            expected = round(sum(trailing) / len(trailing)) if trailing else 0
            surprises.append({
                "type": "data_gap",
                "chemistry": chem,
                "year": gap_year,
                "filings_actual": year_counts[gap_year],
                "filings_expected": expected,
                "completeness_estimate": completeness,
                "severity": "medium",
                "summary": (f"{chem}: {gap_year} appears to have incomplete data "
                           f"({year_counts[gap_year]} filings vs ~{expected} expected, "
                           f"{completeness:.0%} complete)"),
            })

        # Year-over-year changes
        changes = []
        for i in range(1, len(years)):
            if years[i] == years[i - 1] + 1:
                prev = year_counts[years[i - 1]]
                curr = year_counts[years[i]]
                pct = (curr - prev) / max(prev, 1) * 100
                changes.append((years[i], curr, prev, pct))

        if len(changes) < 3:
            continue
        pcts = [c[3] for c in changes]
        mu = mean(pcts)
        sd = stdev(pcts) if len(pcts) > 1 else 1
        if sd == 0:
            continue

        for year, curr, prev, pct in changes:
            z = (pct - mu) / sd
            if abs(z) >= threshold_z and year >= 2010:
                direction = "spike" if z > 0 else "drop"

                # Check if this spike/drop is likely a data collection artifact
                is_data_gap = year in incomplete_years
                severity = "high" if abs(z) >= 3 else "medium"
                if is_data_gap:
                    severity = "low"  # Downgrade severity for known gaps

                surprises.append({
                    "type": "filing_spike",
                    "chemistry": chem,
                    "year": year,
                    "direction": direction,
                    "filings_current": curr,
                    "filings_previous": prev,
                    "change_pct": round(pct, 1),
                    "z_score": round(z, 2),
                    "severity": severity,
                    "data_complete": not is_data_gap,
                    "summary": f"{chem}: {direction} in {year} ({prev}→{curr}, {pct:+.0f}%, z={z:.1f})"
                               + (" [likely incomplete data]" if is_data_gap else ""),
                })
    return surprises


def detect_assignee_anomalies(patents, min_patents=3):
    """Find assignees filing in chemistry areas where they're unexpected."""
    surprises = []
    # Build assignee -> chemistry profile
    assignee_chem = defaultdict(Counter)
    for p in patents:
        if p["chemistry"] == "other" or not p.get("assignees"):
            continue
        for assignee in p["assignees"].split("; "):
            assignee = assignee.strip()
            if assignee:
                assignee_chem[assignee][p["chemistry"]] += 1

    # For each assignee, find chemistries that are <5% of their portfolio
    for assignee, chem_counts in assignee_chem.items():
        total = sum(chem_counts.values())
        if total < 20:
            continue
        primary = chem_counts.most_common(1)[0][0]
        for chem, count in chem_counts.items():
            share = count / total
            if share < 0.05 and count >= min_patents and chem != primary:
                surprises.append({
                    "type": "assignee_anomaly",
                    "assignee": assignee,
                    "chemistry": chem,
                    "patent_count": count,
                    "portfolio_share_pct": round(share * 100, 1),
                    "primary_chemistry": primary,
                    "total_patents": total,
                    "severity": "medium",
                    "summary": f"{assignee}: {count} patents in {chem} (only {share*100:.1f}% of portfolio, primary={primary})",
                })
    # Sort by how surprising (lowest share first)
    surprises.sort(key=lambda s: s["portfolio_share_pct"])
    return surprises[:30]  # Cap to avoid noise


def detect_citation_outliers(patents, threshold_z=3.0):
    """Find patents with extreme citation counts.

    Since citation data is sparse (most patents have 0), we use a simple
    threshold: any patent with >5 forward citations is flagged as notable.
    """
    surprises = []
    # With sparse data, z-score is unreliable. Flag any patent with meaningful citations.
    min_citations = 3
    for p in patents:
        if p["forward_citations_count"] >= min_citations:
            fwd = p["forward_citations_count"]
            surprises.append({
                "type": "citation_outlier",
                "patent_number": p["patent_number"],
                "title": p["title"][:120],
                "chemistry": p["chemistry"],
                "forward_citations": fwd,
                "chemistry_mean": 0,
                "z_score": float(fwd),
                "assignees": p.get("assignees", ""),
                "filing_year": p.get("filing_year"),
                "severity": "high" if fwd >= 20 else "medium",
                "summary": f"{p['patent_number']}: {fwd} fwd citations in {p['chemistry']}",
            })
    surprises.sort(key=lambda s: -s["z_score"])
    return surprises[:30]


def detect_scurve_conflicts(patents, scurve_data):
    """Find chemistries where S-curve stage contradicts recent filing momentum."""
    if not scurve_data:
        return []
    surprises = []
    # Get recent filing momentum (last 3 years vs prior 3 years)
    chem_year = defaultdict(Counter)
    for p in patents:
        if p["filing_year"] and p["chemistry"] != "other":
            chem_year[p["chemistry"]][p["filing_year"]] += 1

    chemistries = scurve_data.get("chemistries", {})
    for chem, info in chemistries.items():
        stage = info.get("lifecycle_stage", "")
        pct_of_k = info.get("lifecycle_ratio", 0) * 100 if info.get("lifecycle_ratio") else 0

        year_counts = chem_year.get(chem, {})
        recent = sum(year_counts.get(y, 0) for y in range(2022, 2025))
        prior = sum(year_counts.get(y, 0) for y in range(2019, 2022))

        if prior == 0:
            continue
        momentum = (recent - prior) / prior * 100

        # Conflict: S-curve says mature/saturated but filings are accelerating
        if stage in ("maturity", "saturation") and momentum > 30:
            surprises.append({
                "type": "scurve_conflict",
                "chemistry": chem,
                "scurve_stage": stage,
                "pct_of_k": round(pct_of_k, 1),
                "recent_filings_2022_2024": recent,
                "prior_filings_2019_2021": prior,
                "momentum_pct": round(momentum, 1),
                "severity": "high",
                "summary": f"{chem}: S-curve says {stage} ({pct_of_k:.0f}% of K) but filings up {momentum:.0f}% (2019-21→2022-24)",
            })
        # Conflict: S-curve says growth but filings are declining
        elif stage in ("emergence", "growth") and momentum < -20:
            surprises.append({
                "type": "scurve_conflict",
                "chemistry": chem,
                "scurve_stage": stage,
                "pct_of_k": round(pct_of_k, 1),
                "recent_filings_2022_2024": recent,
                "prior_filings_2019_2021": prior,
                "momentum_pct": round(momentum, 1),
                "severity": "high",
                "summary": f"{chem}: S-curve says {stage} ({pct_of_k:.0f}% of K) but filings down {momentum:.0f}% (2019-21→2022-24)",
            })
    return surprises


def detect_classification_gaps(patents, min_citations=1):
    """Find patents with citations stuck in 'other' that likely belong to a real chemistry."""
    surprises = []
    for p in patents:
        if p["chemistry"] == "other" and p["forward_citations_count"] >= min_citations:
            surprises.append({
                "type": "classification_gap",
                "patent_number": p["patent_number"],
                "title": p["title"][:120],
                "forward_citations": p["forward_citations_count"],
                "assignees": p.get("assignees", ""),
                "filing_year": p.get("filing_year"),
                "cpc_codes": p.get("cpc_classifications", "")[:200],
                "severity": "low" if p["forward_citations_count"] < 30 else "medium",
                "summary": f"{p['patent_number']}: {p['forward_citations_count']} citations but classified as 'other'",
            })
    surprises.sort(key=lambda s: -s["forward_citations"])
    return surprises[:20]


def detect_concentration(patents, min_patents=50):
    """Find technology areas dominated by very few assignees (Herfindahl index)."""
    surprises = []
    chem_assignees = defaultdict(Counter)
    for p in patents:
        if p["chemistry"] == "other" or not p.get("assignees"):
            continue
        for assignee in p["assignees"].split("; "):
            assignee = assignee.strip()
            if assignee:
                chem_assignees[p["chemistry"]][assignee] += 1

    for chem, assignee_counts in chem_assignees.items():
        total = sum(assignee_counts.values())
        if total < min_patents:
            continue
        # Herfindahl-Hirschman Index
        hhi = sum((count / total) ** 2 for count in assignee_counts.values())
        top3 = assignee_counts.most_common(3)
        top3_share = sum(c for _, c in top3) / total

        if hhi > 0.03 or top3_share > 0.25:
            surprises.append({
                "type": "concentration",
                "chemistry": chem,
                "hhi": round(hhi, 4),
                "top3_share_pct": round(top3_share * 100, 1),
                "top3_assignees": [{"name": n, "count": c, "share_pct": round(c / total * 100, 1)} for n, c in top3],
                "total_patents": total,
                "severity": "high" if hhi > 0.10 else "medium",
                "summary": f"{chem}: HHI={hhi:.3f}, top 3 own {top3_share*100:.0f}% ({', '.join(n for n,_ in top3)})",
            })
    surprises.sort(key=lambda s: -s["hhi"])
    return surprises


def detect_convergence_shifts():
    """Find chemistries where the Utterback-Abernathy phase has shifted.

    Reads design_convergence.json and emits surprises for phase transitions.
    """
    convergence_file = os.path.join(REPO, "patent_data", "trends", "design_convergence.json")
    if not os.path.exists(convergence_file):
        return []

    with open(convergence_file) as f:
        data = json.load(f)

    surprises = []
    for transition in data.get("phase_transitions", []):
        # Only report recent transitions (last 10 years)
        if transition.get("year", 0) < 2015:
            continue

        severity = "high" if transition["to_phase"] == "specific" else "medium"
        surprises.append({
            "type": "convergence_shift",
            "chemistry": transition["chemistry"],
            "year": transition["year"],
            "from_phase": transition["from_phase"],
            "to_phase": transition["to_phase"],
            "hhi_before": transition["hhi_before"],
            "hhi_after": transition["hhi_after"],
            "severity": severity,
            "summary": (f"{transition['chemistry']}: dominant design shift "
                        f"{transition['from_phase']} -> {transition['to_phase']} "
                        f"in {transition['year']} (HHI {transition['hhi_before']:.3f} -> {transition['hhi_after']:.3f})"),
        })

    return surprises


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Detect surprises in patent data")
    parser.add_argument("--enriched-csv", default=ENRICHED_CSV, help="Path to enriched CSV")
    parser.add_argument("--scurve-json", default=SCURVE_JSON, help="Path to S-curve results")
    parser.add_argument("--output", default=OUTPUT_JSON, help="Output surprise log JSON")
    parser.add_argument("--z-threshold", type=float, default=2.0, help="Z-score threshold for outliers")
    args = parser.parse_args()

    print(f"Loading patents from {args.enriched_csv}...")
    patents = load_patents(args.enriched_csv)
    print(f"  Loaded {len(patents)} patents")

    scurve = load_scurve(args.scurve_json)
    if scurve:
        print(f"  Loaded S-curve data for {len(scurve.get('chemistries', {}))} chemistries")

    all_surprises = []

    print("\nDetecting filing spikes...")
    spikes = detect_filing_spikes(patents, threshold_z=args.z_threshold)
    all_surprises.extend(spikes)
    print(f"  Found {len(spikes)} filing spikes/drops")

    print("Detecting assignee anomalies...")
    anomalies = detect_assignee_anomalies(patents)
    all_surprises.extend(anomalies)
    print(f"  Found {len(anomalies)} assignee anomalies")

    print("Detecting citation outliers...")
    outliers = detect_citation_outliers(patents, threshold_z=args.z_threshold + 1)
    all_surprises.extend(outliers)
    print(f"  Found {len(outliers)} citation outliers")

    print("Detecting S-curve conflicts...")
    conflicts = detect_scurve_conflicts(patents, scurve)
    all_surprises.extend(conflicts)
    print(f"  Found {len(conflicts)} S-curve conflicts")

    print("Detecting classification gaps...")
    gaps = detect_classification_gaps(patents)
    all_surprises.extend(gaps)
    print(f"  Found {len(gaps)} classification gaps")

    print("Detecting market concentration...")
    conc = detect_concentration(patents)
    all_surprises.extend(conc)
    print(f"  Found {len(conc)} concentrated markets")

    print("Detecting design convergence shifts...")
    shifts = detect_convergence_shifts()
    all_surprises.extend(shifts)
    print(f"  Found {len(shifts)} convergence shifts")

    # Summary
    by_type = Counter(s["type"] for s in all_surprises)
    by_severity = Counter(s["severity"] for s in all_surprises)

    output = {
        "analysis_date": datetime.now().isoformat(),
        "total_patents_analyzed": len(patents),
        "total_surprises": len(all_surprises),
        "by_type": dict(by_type),
        "by_severity": dict(by_severity),
        "surprises": all_surprises,
    }

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w") as f:
        json.dump(output, f, indent=2)

    print(f"\n{'='*50}")
    print(f"Total surprises: {len(all_surprises)}")
    for t, c in sorted(by_type.items()):
        print(f"  {t}: {c}")
    print(f"Severity: {dict(by_severity)}")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
