#!/usr/bin/env python3
"""
Patent Data Query Tool — Search, filter, and summarize battery patent data.

Usage:
    python3 skills/patent-data/scripts/query_patents.py --summary
    python3 skills/patent-data/scripts/query_patents.py --chemistry solid-state
    python3 skills/patent-data/scripts/query_patents.py --assignee "TOYOTA" --from-year 2020
    python3 skills/patent-data/scripts/query_patents.py --keyword "cathode" --export results.csv
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PATENT_CSV = PROJECT_ROOT / "patent_data" / "enrichment" / "enriched_all_patents.csv"


def load_patents(csv_path=PATENT_CSV):
    """Load the enriched patent dataset."""
    df = pd.read_csv(csv_path, low_memory=False)
    # Parse dates
    for col in ["filing_date", "publication_date", "grant_date"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    # Extract filing year
    if "filing_date" in df.columns:
        df["filing_year"] = df["filing_date"].dt.year
    return df


def apply_filters(df, args):
    """Apply user-specified filters."""
    if args.chemistry:
        df = df[df["chemistry"].str.lower() == args.chemistry.lower()]
    if args.assignee:
        mask = df["assignees"].fillna("").str.contains(args.assignee, case=False, na=False)
        df = df[mask]
    if args.from_year:
        df = df[df.get("filing_year", pd.Series(dtype=float)) >= args.from_year]
    if args.to_year:
        df = df[df.get("filing_year", pd.Series(dtype=float)) <= args.to_year]
    if args.keyword:
        text = df["title"].fillna("") + " " + df["abstract"].fillna("")
        mask = text.str.contains(args.keyword, case=False, na=False)
        df = df[mask]
    if args.cpc:
        mask = df["cpc_classifications"].fillna("").str.contains(args.cpc, case=False, na=False)
        df = df[mask]
    return df


def print_summary(df, label="Dataset"):
    """Print summary statistics for a patent dataframe."""
    print(f"\n{'='*60}")
    print(f"  {label}: {len(df):,} patents")
    print(f"{'='*60}")

    if len(df) == 0:
        print("  No patents match the filters.")
        return

    # Chemistry breakdown
    if "chemistry" in df.columns:
        print("\n  Chemistry breakdown:")
        for chem, count in df["chemistry"].value_counts().items():
            pct = count / len(df) * 100
            print(f"    {chem:20s} {count:>7,}  ({pct:.1f}%)")

    # Date range
    if "filing_year" in df.columns:
        years = df["filing_year"].dropna()
        if len(years) > 0:
            print(f"\n  Filing years: {int(years.min())} – {int(years.max())}")

    # Top assignees
    if "assignees" in df.columns:
        print("\n  Top 10 assignees:")
        top = df["assignees"].dropna().value_counts().head(10)
        for assignee, count in top.items():
            print(f"    {str(assignee)[:40]:40s} {count:>6,}")

    # Data quality
    if "completeness_score" in df.columns:
        avg_comp = df["completeness_score"].mean()
        print(f"\n  Avg completeness: {avg_comp:.1%}")

    if "chemistry_source" in df.columns:
        print("\n  Classification sources:")
        for src, count in df["chemistry_source"].value_counts().items():
            print(f"    {src:20s} {count:>7,}")

    print()


def print_top_assignees(df, n=20):
    """Print top N assignees with patent counts."""
    if "assignees" not in df.columns:
        print("No assignee data available.")
        return
    print(f"\n  Top {n} assignees ({len(df):,} patents):\n")
    top = df["assignees"].dropna().value_counts().head(n)
    for i, (assignee, count) in enumerate(top.items(), 1):
        print(f"  {i:3d}. {str(assignee)[:50]:50s} {count:>6,}")
    print()


def main():
    parser = argparse.ArgumentParser(description="Query battery patent dataset")
    parser.add_argument("--summary", action="store_true", help="Show dataset summary")
    parser.add_argument("--chemistry", type=str, help="Filter by chemistry type")
    parser.add_argument("--assignee", type=str, help="Filter by assignee (substring match)")
    parser.add_argument("--from-year", type=int, help="Filter: filing year >= value")
    parser.add_argument("--to-year", type=int, help="Filter: filing year <= value")
    parser.add_argument("--keyword", type=str, help="Search in titles and abstracts")
    parser.add_argument("--cpc", type=str, help="Filter by CPC classification code")
    parser.add_argument("--top-assignees", type=int, help="Show top N assignees")
    parser.add_argument("--export", type=str, help="Export filtered results to CSV")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--limit", type=int, default=0, help="Limit number of results shown")
    args = parser.parse_args()

    print("Loading patent data...")
    df = load_patents()
    print(f"  Loaded {len(df):,} patents")

    # Apply filters
    filtered = apply_filters(df, args)

    if args.summary or (not args.top_assignees and not args.export):
        label = "Filtered results" if len(filtered) != len(df) else "Full dataset"
        print_summary(filtered, label)

    if args.top_assignees:
        print_top_assignees(filtered, args.top_assignees)

    if args.export:
        export_path = Path(args.export)
        if not export_path.is_absolute():
            export_path = PROJECT_ROOT / "patent_data" / export_path
        filtered.to_csv(export_path, index=False)
        print(f"Exported {len(filtered):,} patents to {export_path}")

    if args.json:
        # Output first N records as JSON
        n = args.limit if args.limit > 0 else min(100, len(filtered))
        records = filtered.head(n).to_dict(orient="records")
        print(json.dumps(records, indent=2, default=str))

    if args.limit > 0 and not args.json:
        print(f"\nShowing first {args.limit} results:\n")
        cols = ["patent_number", "title", "chemistry", "assignees", "filing_date"]
        cols = [c for c in cols if c in filtered.columns]
        print(filtered[cols].head(args.limit).to_string(index=False))


if __name__ == "__main__":
    main()
