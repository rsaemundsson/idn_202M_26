#!/usr/bin/env python3
"""
Autoresearch freshness loop — orchestrates the full patent data pipeline.

Runs Lens.org fetch → dedup → enrich → classify → validate → surprise detection
with quality gates to ensure data integrity.

Usage:
    # Full backfill from 2025 onwards
    python3 scripts/autoresearch_freshness.py

    # Incremental update since last run
    python3 scripts/autoresearch_freshness.py --since last_run

    # Dry run to preview what would happen
    python3 scripts/autoresearch_freshness.py --dry-run

    # Custom date range
    python3 scripts/autoresearch_freshness.py --date-from 2025-06-01

Environment:
    LENS_API_TOKEN — required for Lens.org fetching
"""

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PATENT_DATA = PROJECT_ROOT / "patent_data"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
LOG_FILE = PATENT_DATA / "autoresearch_log.json"
ENRICHED_CSV = PATENT_DATA / "enrichment" / "enriched_all_patents.csv"
CONSOLIDATED_CSV = PATENT_DATA / "consolidated" / "all_patents.csv"
SUMMARY_STATS = PATENT_DATA / "consolidated" / "summary_stats.json"


def load_log():
    """Load the autoresearch log."""
    if LOG_FILE.exists():
        with open(LOG_FILE) as f:
            return json.load(f)
    return {"runs": []}


def save_log(log_data):
    """Save the autoresearch log."""
    PATENT_DATA.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "w") as f:
        json.dump(log_data, f, indent=2)


def get_last_run_date(log_data):
    """Get the date of the last successful run."""
    runs = log_data.get("runs", [])
    for run in reversed(runs):
        if run.get("status") == "success":
            return run.get("date_from", "2025-01-01")
    return "2025-01-01"


def run_script(script_name, args=None, dry_run=False):
    """Run a Python script and return success status + output."""
    cmd = [sys.executable, str(SCRIPTS_DIR / script_name)]
    if args:
        cmd.extend(args)

    if dry_run:
        print(f"  [DRY RUN] Would run: {' '.join(cmd)}")
        return True, ""

    print(f"  Running: {' '.join(cmd)}")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600,
                                cwd=str(PROJECT_ROOT))
        if result.stdout:
            # Print last few lines of output
            lines = result.stdout.strip().split("\n")
            for line in lines[-10:]:
                print(f"    {line}")
        if result.returncode != 0:
            print(f"  Error (exit code {result.returncode}):")
            if result.stderr:
                print(f"    {result.stderr[:500]}")
            return False, result.stderr
        return True, result.stdout
    except subprocess.TimeoutExpired:
        print(f"  Timeout running {script_name}")
        return False, "Timeout"
    except Exception as e:
        print(f"  Failed to run {script_name}: {e}")
        return False, str(e)


def count_patents_by_year(csv_path):
    """Quick count of patents per chemistry per year from CSV."""
    import csv as csv_mod
    csv_mod.field_size_limit(sys.maxsize)

    counts = {}  # {chemistry: {year: count}}
    total = 0

    if not csv_path.exists():
        return counts, total

    with open(csv_path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv_mod.DictReader(f)
        for row in reader:
            total += 1
            chem = row.get("chemistry", "other")
            filing_date = row.get("filing_date", "")
            if filing_date and len(filing_date) >= 4:
                try:
                    year = int(filing_date[:4])
                except ValueError:
                    continue
                if chem not in counts:
                    counts[chem] = Counter()
                counts[chem][year] += 1

    return counts, total


def compute_quality_metrics(counts_before, counts_after, total_before, total_after):
    """Compute quality metrics comparing before/after states."""
    metrics = {
        "total_before": total_before,
        "total_after": total_after,
        "new_patents": total_after - total_before,
    }

    # 2025 gap closure for li-ion
    li_ion_2025_before = counts_before.get("li-ion", {}).get(2025, 0)
    li_ion_2025_after = counts_after.get("li-ion", {}).get(2025, 0)
    metrics["li_ion_2025_before"] = li_ion_2025_before
    metrics["li_ion_2025_after"] = li_ion_2025_after
    metrics["li_ion_2025_gap_closed"] = li_ion_2025_after >= 150

    # Chemistry distribution change
    chem_before = Counter()
    chem_after = Counter()
    for chem, year_counts in counts_before.items():
        chem_before[chem] = sum(year_counts.values())
    for chem, year_counts in counts_after.items():
        chem_after[chem] = sum(year_counts.values())

    metrics["chemistry_changes"] = {}
    all_chems = set(list(chem_before.keys()) + list(chem_after.keys()))
    for chem in sorted(all_chems):
        before = chem_before.get(chem, 0)
        after = chem_after.get(chem, 0)
        if after != before:
            metrics["chemistry_changes"][chem] = {
                "before": before, "after": after, "delta": after - before,
            }

    # Check quality gates
    metrics["quality_gates"] = {
        "new_patents_added": total_after > total_before,
        "li_ion_2025_target_met": li_ion_2025_after >= 150,
        "no_data_loss": total_after >= total_before,
    }
    metrics["all_gates_passed"] = all(metrics["quality_gates"].values())

    return metrics


def main():
    parser = argparse.ArgumentParser(description="Autoresearch freshness loop")
    parser.add_argument("--date-from", default=None, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--since", choices=["last_run"], default=None,
                        help="Fetch since last successful run date")
    parser.add_argument("--limit", type=int, default=500, help="Max patents per CPC prefix from Lens.org")
    parser.add_argument("--dry-run", action="store_true", help="Preview without executing")
    parser.add_argument("--skip-fetch", action="store_true", help="Skip Lens.org fetch (re-run enrichment only)")
    parser.add_argument("--skip-market", action="store_true", help="Skip market data collection")
    parser.add_argument("--skip-audit", action="store_true", help="Skip coverage audit")
    parser.add_argument("--skip-dedup", action="store_true", help="Skip family deduplication")
    args = parser.parse_args()

    log_data = load_log()

    # Determine date range
    if args.since == "last_run":
        date_from = get_last_run_date(log_data)
        print(f"Fetching since last run: {date_from}")
    elif args.date_from:
        date_from = args.date_from
    else:
        date_from = "2025-01-01"

    run_record = {
        "timestamp": datetime.now().isoformat(),
        "date_from": date_from,
        "dry_run": args.dry_run,
        "steps": [],
        "status": "in_progress",
    }

    print("=" * 60)
    print("Autoresearch Freshness Loop")
    print(f"  Date range: {date_from} → today")
    print(f"  Limit: {args.limit} per CPC prefix")
    print("=" * 60)

    # Snapshot before state
    print("\nStep 0: Snapshot current state...")
    csv_for_before = ENRICHED_CSV if ENRICHED_CSV.exists() else CONSOLIDATED_CSV
    counts_before, total_before = count_patents_by_year(csv_for_before)
    print(f"  Current total: {total_before} patents")
    li_ion_2025 = counts_before.get("li-ion", {}).get(2025, 0)
    print(f"  Li-ion 2025: {li_ion_2025} patents")

    # Step 1: Lens.org fetch
    if not args.skip_fetch:
        print(f"\nStep 1: Fetch patents from Lens.org (since {date_from})...")
        success, output = run_script("fetch_lens.py", [
            "--chemistries", "all",
            "--date-from", date_from,
            "--limit", str(args.limit),
            "--consolidate",
        ] + (["--dry-run"] if args.dry_run else []), dry_run=False)
        run_record["steps"].append({"step": "fetch_lens", "success": success})
        if not success:
            print("  Warning: Lens.org fetch failed. Continuing with existing data.")
    else:
        print("\nStep 1: Skipped Lens.org fetch (--skip-fetch)")
        run_record["steps"].append({"step": "fetch_lens", "success": True, "skipped": True})

    # Step 2: Enrichment
    print("\nStep 2: Run enrichment pipeline...")
    success, output = run_script("enrich_patents.py", dry_run=args.dry_run)
    run_record["steps"].append({"step": "enrich", "success": success})
    if not success:
        print("  Warning: Enrichment failed.")

    # Step 3: Coverage audit (optional, requires LENS_API_TOKEN)
    if not args.skip_audit and not args.skip_fetch:
        print("\nStep 3: Coverage audit...")
        success, output = run_script("audit_coverage.py", dry_run=args.dry_run)
        run_record["steps"].append({"step": "coverage_audit", "success": success})
    else:
        print("\nStep 3: Skipped coverage audit")
        run_record["steps"].append({"step": "coverage_audit", "success": True, "skipped": True})

    # Step 4: Family deduplication
    if not args.skip_dedup:
        print("\nStep 4: Deduplicate patent families...")
        success, output = run_script("deduplicate_families.py", dry_run=args.dry_run)
        run_record["steps"].append({"step": "family_dedup", "success": success})
    else:
        print("\nStep 4: Skipped family deduplication")
        run_record["steps"].append({"step": "family_dedup", "success": True, "skipped": True})

    # Step 5: Design convergence index (Utterback-Abernathy)
    print("\nStep 5: Compute design convergence index...")
    success, output = run_script("compute_design_convergence.py", dry_run=args.dry_run)
    run_record["steps"].append({"step": "design_convergence", "success": success})

    # Step 6: Surprise detection
    print("\nStep 6: Run surprise detection...")
    success, output = run_script("detect_surprises.py", dry_run=args.dry_run)
    run_record["steps"].append({"step": "detect_surprises", "success": success})

    # Step 7: Market data (optional)
    if not args.skip_market:
        print("\nStep 7: Collect market data...")
        success, output = run_script("fetch_market_data.py",
                                     ["--update"] if (PATENT_DATA / "market_data.json").exists() else [],
                                     dry_run=args.dry_run)
        run_record["steps"].append({"step": "market_data", "success": success})
    else:
        print("\nStep 7: Skipped market data (--skip-market)")

    # Step 8: Compute quality metrics
    print("\nStep 8: Computing quality metrics...")
    csv_for_after = ENRICHED_CSV if ENRICHED_CSV.exists() else CONSOLIDATED_CSV
    counts_after, total_after = count_patents_by_year(csv_for_after)
    metrics = compute_quality_metrics(counts_before, counts_after, total_before, total_after)

    run_record["metrics"] = metrics
    run_record["status"] = "success" if metrics.get("all_gates_passed") else "partial"

    # Print results
    print(f"\n{'=' * 60}")
    print("Results")
    print(f"{'=' * 60}")
    print(f"  New patents added:  {metrics['new_patents']}")
    print(f"  Li-ion 2025:        {metrics['li_ion_2025_before']} → {metrics['li_ion_2025_after']}"
          f" (target: ≥150, {'MET' if metrics['li_ion_2025_gap_closed'] else 'NOT MET'})")

    if metrics.get("chemistry_changes"):
        print(f"\n  Chemistry changes:")
        for chem, change in sorted(metrics["chemistry_changes"].items(),
                                    key=lambda x: -abs(x[1]["delta"])):
            print(f"    {chem:20s}: {change['before']:>6} → {change['after']:>6} ({change['delta']:+d})")

    print(f"\n  Quality gates:")
    for gate, passed in metrics.get("quality_gates", {}).items():
        status = "PASS" if passed else "FAIL"
        print(f"    {gate}: {status}")

    # Save log
    if not args.dry_run:
        log_data["runs"].append(run_record)
        # Keep only last 50 runs
        if len(log_data["runs"]) > 50:
            log_data["runs"] = log_data["runs"][-50:]
        save_log(log_data)
        print(f"\n  Log saved to: {LOG_FILE}")

    # Suggestions
    if not metrics.get("li_ion_2025_gap_closed"):
        print("\n  Suggestion: Li-ion 2025 gap not closed. Consider:")
        print("    - Running with higher --limit (e.g., --limit 2000)")
        print("    - Using Firecrawl for gap-fill: python3 scripts/scrape_patents.py --chemistries li-ion --date-from 2025-01-01")

    if metrics["new_patents"] == 0 and not args.dry_run and not args.skip_fetch:
        print("\n  Warning: No new patents added. Check:")
        print("    - LENS_API_TOKEN is set correctly")
        print("    - Network connectivity to api.lens.org")

    print("\nDone!")


if __name__ == "__main__":
    main()
