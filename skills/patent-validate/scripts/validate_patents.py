#!/usr/bin/env python3
"""
Patent Validation — Data quality auditing and ground truth checking.

Usage:
    python3 skills/patent-validate/scripts/validate_patents.py
    python3 skills/patent-validate/scripts/validate_patents.py --check-classifications
    python3 skills/patent-validate/scripts/validate_patents.py --build-gold-set --n 100
    python3 skills/patent-validate/scripts/validate_patents.py --report
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PATENT_CSV = PROJECT_ROOT / "patent_data" / "enrichment" / "enriched_all_patents.csv"
REPORT_DIR = PROJECT_ROOT / "patent_data" / "quality_reports"

# CPC codes that definitively map to chemistries (examiner-assigned ground truth)
CPC_CHEMISTRY_MAP = {
    "H01M10/052": "li-ion",
    "H01M10/0525": "li-ion",
    "H01M10/0562": "solid-state",
    "H01M10/0565": "solid-state",
    "H01M10/39": "sodium-ion",
    "H01M4/58": "lithium-sulfur",
    "H01M4/581": "lithium-sulfur",
    "H01M12/06": "lithium-air",
    "H01M12/065": "lithium-air",
    "H01M10/06": "lead-acid",
    "H01M8/18": "flow-battery",
}


def load_patents():
    """Load enriched patent data."""
    df = pd.read_csv(PATENT_CSV, low_memory=False)
    for col in ["filing_date", "publication_date", "grant_date", "priority_date"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


# =====================================================================
# Classification Validation
# =====================================================================

def check_classifications(df):
    """Validate chemistry classifications against CPC ground truth."""
    results = {
        "total_patents": len(df),
        "classification_sources": df["chemistry_source"].value_counts().to_dict() if "chemistry_source" in df.columns else {},
        "per_chemistry": {},
        "disagreements": [],
    }

    # For patents with CPC codes, derive chemistry from CPC and compare to assigned chemistry
    cpc_col = "cpc_classifications"
    if cpc_col not in df.columns:
        results["error"] = "No CPC classification column found"
        return results

    agreements = 0
    disagreements = 0
    per_chem = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})

    for _, row in df.iterrows():
        cpcs = str(row.get(cpc_col, ""))
        if not cpcs or cpcs == "nan":
            continue

        # Derive chemistry from CPC codes
        cpc_chemistry = None
        for cpc_prefix, chem in CPC_CHEMISTRY_MAP.items():
            if cpc_prefix in cpcs:
                cpc_chemistry = chem
                break

        if cpc_chemistry is None:
            continue

        assigned = row.get("chemistry", "other")

        if assigned == cpc_chemistry:
            agreements += 1
            per_chem[cpc_chemistry]["tp"] += 1
        else:
            disagreements += 1
            per_chem[cpc_chemistry]["fn"] += 1
            per_chem[assigned]["fp"] += 1
            if len(results["disagreements"]) < 100:  # Limit stored disagreements
                results["disagreements"].append({
                    "patent": row.get("patent_number", "?"),
                    "assigned": assigned,
                    "cpc_derived": cpc_chemistry,
                    "cpc_codes": cpcs[:200],
                })

    total_checked = agreements + disagreements
    results["checked_against_cpc"] = total_checked
    results["agreement_rate"] = agreements / max(total_checked, 1)
    results["disagreement_count"] = disagreements

    # Per-chemistry precision/recall
    for chem, counts in per_chem.items():
        tp = counts["tp"]
        fp = counts["fp"]
        fn = counts["fn"]
        precision = tp / max(tp + fp, 1)
        recall = tp / max(tp + fn, 1)
        f1 = 2 * precision * recall / max(precision + recall, 1e-10)
        results["per_chemistry"][chem] = {
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "f1": round(f1, 3),
            "true_positives": tp,
            "false_positives": fp,
            "false_negatives": fn,
        }

    return results


# =====================================================================
# Completeness Audit
# =====================================================================

def check_completeness(df):
    """Audit data completeness across all fields."""
    results = {"total_patents": len(df), "fields": {}}

    key_fields = [
        "patent_number", "title", "abstract", "inventors", "assignees",
        "filing_date", "grant_date", "cpc_classifications", "claims_count",
        "forward_citations_count",
    ]

    for field in key_fields:
        if field in df.columns:
            non_null = df[field].notna().sum()
            non_empty = (df[field].fillna("").astype(str).str.strip() != "").sum()
            results["fields"][field] = {
                "present": int(non_null),
                "non_empty": int(non_empty),
                "coverage": round(non_empty / len(df), 3),
            }

    # Overall completeness distribution
    if "completeness_score" in df.columns:
        scores = df["completeness_score"].dropna()
        results["completeness_distribution"] = {
            "mean": round(float(scores.mean()), 3),
            "median": round(float(scores.median()), 3),
            "std": round(float(scores.std()), 3),
            "below_50pct": int((scores < 0.5).sum()),
            "above_80pct": int((scores >= 0.8).sum()),
        }

    return results


# =====================================================================
# Temporal Consistency
# =====================================================================

def check_temporal(df):
    """Check for date inconsistencies."""
    results = {"issues": []}
    issue_counts = Counter()

    for _, row in df.iterrows():
        filing = row.get("filing_date")
        grant = row.get("grant_date")
        priority = row.get("priority_date")
        pub = row.get("publication_date")
        patent = row.get("patent_number", "?")

        # Grant before filing
        if pd.notna(filing) and pd.notna(grant) and grant < filing:
            issue_counts["grant_before_filing"] += 1

        # Filing before priority (should not happen — priority is earliest)
        if pd.notna(filing) and pd.notna(priority):
            if isinstance(priority, str):
                try:
                    priority = pd.to_datetime(priority)
                except Exception:
                    continue
            if pd.notna(priority) and filing < priority:
                issue_counts["filing_before_priority"] += 1

        # Suspiciously old patents (before 1970 in battery tech)
        if pd.notna(filing) and hasattr(filing, "year") and filing.year < 1970:
            issue_counts["very_old_patent"] += 1

    results["issue_counts"] = dict(issue_counts)
    results["total_issues"] = sum(issue_counts.values())
    return results


# =====================================================================
# Cross-Reference Integrity
# =====================================================================

def check_cross_reference(df):
    """Validate data integrity across fields."""
    results = {}

    # Duplicate patent numbers
    if "patent_number" in df.columns:
        dupes = df["patent_number"].dropna()
        dupe_counts = dupes.value_counts()
        duplicates = dupe_counts[dupe_counts > 1]
        results["duplicate_patent_numbers"] = len(duplicates)
        if len(duplicates) > 0:
            results["top_duplicates"] = duplicates.head(10).to_dict()

    # Patent number format validation
    if "patent_number" in df.columns:
        valid_pattern = re.compile(r"^[A-Z]{2}\d+[A-Z]?\d*$")
        invalid = df["patent_number"].dropna().apply(lambda x: not bool(valid_pattern.match(str(x))))
        results["invalid_patent_numbers"] = int(invalid.sum())

    # Chemistry-CPC consistency
    if "chemistry" in df.columns and "cpc_classifications" in df.columns:
        # Check if "other" patents actually have battery-related CPC codes
        other_with_battery_cpc = 0
        battery_cpcs = ["H01M10", "H01M4", "H01M8", "H01M12"]
        others = df[df["chemistry"] == "other"]
        for _, row in others.iterrows():
            cpcs = str(row.get("cpc_classifications", ""))
            if any(code in cpcs for code in battery_cpcs):
                other_with_battery_cpc += 1
        results["other_with_battery_cpc"] = other_with_battery_cpc
        results["other_reclassification_opportunity"] = other_with_battery_cpc

    return results


# =====================================================================
# Gold Standard Set
# =====================================================================

def build_gold_set(df, n=100):
    """Build a gold standard validation set stratified by chemistry."""
    # Only use patents with CPC-derived chemistry (highest confidence)
    cpc_df = df[df.get("chemistry_source", "") == "cpc"].copy()
    if len(cpc_df) < n:
        cpc_df = df[df["chemistry"] != "other"].copy()

    # Stratified sample
    chemistries = cpc_df["chemistry"].unique()
    per_chem = max(n // len(chemistries), 5)
    samples = []

    for chem in chemistries:
        chem_df = cpc_df[cpc_df["chemistry"] == chem]
        sample_n = min(per_chem, len(chem_df))
        if sample_n > 0:
            samples.append(chem_df.sample(n=sample_n, random_state=42))

    gold = pd.concat(samples).head(n)

    # Build gold set with ground truth
    gold_records = []
    for _, row in gold.iterrows():
        gold_records.append({
            "patent_number": row.get("patent_number"),
            "title": row.get("title"),
            "chemistry_assigned": row.get("chemistry"),
            "chemistry_source": row.get("chemistry_source"),
            "chemistry_confidence": row.get("chemistry_confidence"),
            "cpc_codes": row.get("cpc_classifications"),
            "completeness_score": row.get("completeness_score"),
        })

    return gold_records


# =====================================================================
# Report Generation
# =====================================================================

def generate_report(classification, completeness, temporal, cross_ref, gold_set=None):
    """Generate human-readable validation report."""
    lines = ["# Patent Data Validation Report\n"]
    lines.append(f"Generated: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}\n")

    # Classification
    lines.append("## Classification Accuracy\n")
    lines.append(f"- Patents checked against CPC ground truth: **{classification.get('checked_against_cpc', 0):,}**")
    lines.append(f"- Agreement rate: **{classification.get('agreement_rate', 0):.1%}**")
    lines.append(f"- Disagreements: **{classification.get('disagreement_count', 0):,}**\n")

    if classification.get("per_chemistry"):
        lines.append("| Chemistry | Precision | Recall | F1 |")
        lines.append("|-----------|-----------|--------|----|")
        for chem, metrics in sorted(classification["per_chemistry"].items()):
            lines.append(f"| {chem} | {metrics['precision']:.3f} | {metrics['recall']:.3f} | {metrics['f1']:.3f} |")
        lines.append("")

    # Completeness
    lines.append("## Data Completeness\n")
    if completeness.get("completeness_distribution"):
        dist = completeness["completeness_distribution"]
        lines.append(f"- Mean completeness: **{dist['mean']:.1%}**")
        lines.append(f"- Below 50% complete: **{dist['below_50pct']:,}** patents")
        lines.append(f"- Above 80% complete: **{dist['above_80pct']:,}** patents\n")

    lines.append("| Field | Coverage |")
    lines.append("|-------|----------|")
    for field, info in sorted(completeness.get("fields", {}).items(), key=lambda x: -x[1]["coverage"]):
        lines.append(f"| {field} | {info['coverage']:.1%} |")
    lines.append("")

    # Temporal
    lines.append("## Temporal Consistency\n")
    lines.append(f"- Total date issues: **{temporal.get('total_issues', 0):,}**")
    for issue, count in temporal.get("issue_counts", {}).items():
        lines.append(f"  - {issue.replace('_', ' ')}: {count:,}")
    lines.append("")

    # Cross-reference
    lines.append("## Cross-Reference Integrity\n")
    lines.append(f"- Duplicate patent numbers: **{cross_ref.get('duplicate_patent_numbers', 0):,}**")
    lines.append(f"- Invalid patent number format: **{cross_ref.get('invalid_patent_numbers', 0):,}**")
    lines.append(f"- 'Other' patents with battery CPC codes (reclassification opportunity): "
                 f"**{cross_ref.get('other_reclassification_opportunity', 0):,}**\n")

    # Gold set
    if gold_set:
        lines.append(f"## Gold Standard Set\n")
        lines.append(f"- Size: **{len(gold_set)}** patents")
        chems = Counter(r["chemistry_assigned"] for r in gold_set)
        lines.append(f"- Chemistries: {dict(chems)}\n")

    lines.append("## Recommendations\n")
    if classification.get("agreement_rate", 1) < 0.95:
        lines.append("- **Improve classification**: Agreement rate below 95%. Review disagreements.")
    if cross_ref.get("other_reclassification_opportunity", 0) > 100:
        opp = cross_ref["other_reclassification_opportunity"]
        lines.append(f"- **Reclassify**: {opp:,} 'other' patents have battery CPC codes and could be reclassified.")
    if completeness.get("completeness_distribution", {}).get("mean", 1) < 0.5:
        lines.append("- **Enrich data**: Mean completeness below 50%. Consider additional data sources.")
    lines.append("")

    return "\n".join(lines)


# =====================================================================
# Main
# =====================================================================

def main():
    parser = argparse.ArgumentParser(description="Patent Data Validation")
    parser.add_argument("--check-classifications", action="store_true")
    parser.add_argument("--check-completeness", action="store_true")
    parser.add_argument("--check-temporal", action="store_true")
    parser.add_argument("--cross-reference", action="store_true")
    parser.add_argument("--build-gold-set", action="store_true")
    parser.add_argument("--n", type=int, default=100, help="Gold set size")
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()

    # Default: run everything
    run_all = not any([args.check_classifications, args.check_completeness,
                       args.check_temporal, args.cross_reference,
                       args.build_gold_set, args.report])

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading patent data...")
    df = load_patents()
    print(f"  {len(df):,} patents loaded\n")

    results = {}

    if run_all or args.check_classifications:
        print("Checking classifications...")
        results["classification"] = check_classifications(df)
        rate = results["classification"].get("agreement_rate", 0)
        print(f"  Agreement rate: {rate:.1%}")
        print(f"  Disagreements: {results['classification'].get('disagreement_count', 0):,}\n")

    if run_all or args.check_completeness:
        print("Checking completeness...")
        results["completeness"] = check_completeness(df)
        dist = results["completeness"].get("completeness_distribution", {})
        print(f"  Mean completeness: {dist.get('mean', 0):.1%}\n")

    if run_all or args.check_temporal:
        print("Checking temporal consistency...")
        results["temporal"] = check_temporal(df)
        print(f"  Issues found: {results['temporal'].get('total_issues', 0):,}\n")

    if run_all or args.cross_reference:
        print("Checking cross-reference integrity...")
        results["cross_reference"] = check_cross_reference(df)
        opp = results["cross_reference"].get("other_reclassification_opportunity", 0)
        print(f"  Reclassification opportunities: {opp:,}\n")

    gold_set = None
    if run_all or args.build_gold_set:
        print(f"Building gold standard set (n={args.n})...")
        gold_set = build_gold_set(df, args.n)
        gold_path = REPORT_DIR / "gold_set.json"
        with open(gold_path, "w") as f:
            json.dump(gold_set, f, indent=2, default=str)
        print(f"  Saved: {gold_path} ({len(gold_set)} patents)\n")

    # Save JSON results
    results_path = REPORT_DIR / "validation_report.json"
    with open(results_path, "w") as f:
        json.dump(results, f, indent=2, default=str)
    print(f"Saved: {results_path}")

    # Generate report
    if run_all or args.report:
        report = generate_report(
            results.get("classification", {}),
            results.get("completeness", {}),
            results.get("temporal", {}),
            results.get("cross_reference", {}),
            gold_set,
        )
        report_path = REPORT_DIR / "validation_summary.md"
        report_path.write_text(report)
        print(f"Saved: {report_path}")
        print("\n" + report)


if __name__ == "__main__":
    main()
