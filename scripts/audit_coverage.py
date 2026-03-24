#!/usr/bin/env python3
"""Audit patent coverage gaps by comparing local data vs Lens.org totals.

For each CPC chemistry prefix, queries Lens.org with size=0 to get total counts,
then compares against local enriched dataset to identify gaps.

Output:
    patent_data/quality_reports/coverage_audit.json

Usage:
    python3 scripts/audit_coverage.py                  # Full audit with API
    python3 scripts/audit_coverage.py --skip-api        # Local counts only
    python3 scripts/audit_coverage.py --dry-run

Environment:
    LENS_API_TOKEN — required for Lens.org queries (skip with --skip-api)
"""

import argparse
import csv
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENRICHED_CSV = PROJECT_ROOT / "patent_data" / "enrichment" / "enriched_all_patents.csv"
OUTPUT_JSON = PROJECT_ROOT / "patent_data" / "quality_reports" / "coverage_audit.json"

csv.field_size_limit(sys.maxsize)

LENS_API_URL = "https://api.lens.org/patent/search"

# CPC -> chemistry mapping (from fetch_lens.py)
CPC_CHEMISTRY_MAP = [
    ("li-ion", ["H01M10/052"]),
    ("solid-state", ["H01M10/0562", "H01M10/0565"]),
    ("sodium-ion", ["H01M10/39"]),
    ("lithium-sulfur", ["H01M4/58"]),
    ("lithium-air", ["H01M12/06"]),
    ("lead-acid", ["H01M10/06"]),
    ("flow-battery", ["H01M8/18"]),
    ("li-polymer", ["H01M10/058"]),
    ("nickel-mh", ["H01M10/34"]),
    ("nickel-cadmium", ["H01M10/30"]),
    ("nickel-zinc", ["H01M10/32"]),
    ("thermal", ["H01M10/36", "H01M10/38"]),
    ("metal-air", ["H01M12/02", "H01M12/04", "H01M12/08"]),
    ("fuel-cell", ["H01M8/10", "H01M8/04", "H01M8/02", "H01M8/00",
                   "H01M8/06", "H01M8/08", "H01M8/12", "H01M8/22", "H01M8/24"]),
    ("supercapacitor", ["H01G11/00", "H01G11/08", "H01G11/22", "H01G11/24",
                        "H01G11/26", "H01G11/28", "H01G11/30", "H01G11/46",
                        "H01G11/52", "H01G11/56", "H01G11/86"]),
    ("primary-cell", ["H01M6/00", "H01M6/14", "H01M6/16", "H01M6/04",
                      "H01M6/08", "H01M6/10", "H01M6/50"]),
]


def count_local_patents(csv_path):
    """Count local patents by chemistry."""
    counts = Counter()
    if not csv_path.exists():
        return counts
    with open(csv_path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            chem = row.get("chemistry", "other")
            counts[chem] += 1
    return counts


def lens_api_request(query, token, retries=3):
    """Make a request to the Lens.org patent API with retries."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    data = json.dumps(query).encode("utf-8")

    for attempt in range(retries):
        try:
            req = Request(LENS_API_URL, data=data, headers=headers, method="POST")
            with urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            if e.code == 429:
                wait = min(2 ** (attempt + 2), 60)
                print(f"    Rate limited (429), waiting {wait}s...")
                time.sleep(wait)
                continue
            elif e.code == 401:
                print("Error: Invalid API token (401).", file=sys.stderr)
                return None
            else:
                print(f"    HTTP {e.code}: {e.read().decode('utf-8', errors='replace')[:200]}")
                return None
        except Exception as e:
            print(f"    Request failed: {e}")
            if attempt < retries - 1:
                time.sleep(2)
    return None


def query_lens_total(cpc_prefix, token):
    """Query Lens.org with size=0 to get total count for a CPC prefix."""
    query = {
        "query": {
            "bool": {
                "must": [{"match": {"class_cpc.symbol": cpc_prefix}}]
            }
        },
        "size": 0,
    }
    result = lens_api_request(query, token)
    if result:
        return result.get("total", 0)
    return None


def run_audit(csv_path, skip_api=False):
    """Run coverage audit comparing local vs Lens.org counts."""
    print("  Counting local patents...")
    local_counts = count_local_patents(csv_path)
    total_local = sum(local_counts.values())
    print(f"  Total local: {total_local:,}")

    results = {}
    total_lens = 0

    token = None
    if not skip_api:
        token = os.environ.get("LENS_API_TOKEN", "")
        if not token:
            print("  Warning: LENS_API_TOKEN not set. Running local-only mode.")
            skip_api = True

    for chemistry, cpc_prefixes in CPC_CHEMISTRY_MAP:
        local = local_counts.get(chemistry, 0)
        entry = {
            "local_count": local,
            "cpc_prefixes": cpc_prefixes,
        }

        if not skip_api and token:
            # Query each CPC prefix and take the max (prefixes overlap)
            lens_total = 0
            for prefix in cpc_prefixes:
                count = query_lens_total(prefix, token)
                if count is not None:
                    lens_total += count
                time.sleep(0.5)  # Rate limiting

            entry["lens_total"] = lens_total
            entry["gap"] = lens_total - local
            entry["coverage_pct"] = round(local / lens_total * 100, 1) if lens_total > 0 else 100.0
            entry["priority"] = "high" if entry["coverage_pct"] < 50 else \
                                "medium" if entry["coverage_pct"] < 75 else "low"
            total_lens += lens_total
            print(f"  {chemistry:20s}  local={local:>6,}  lens={lens_total:>6,}  "
                  f"coverage={entry['coverage_pct']:.0f}%  [{entry['priority']}]")
        else:
            print(f"  {chemistry:20s}  local={local:>6,}")

        results[chemistry] = entry

    # Also count "other" (unclassified)
    other_count = local_counts.get("other", 0)
    results["other"] = {
        "local_count": other_count,
        "note": "Unclassified patents — candidates for NLP reclassification",
    }

    return results, total_local, total_lens


def main():
    parser = argparse.ArgumentParser(description="Audit patent coverage gaps")
    parser.add_argument("--skip-api", action="store_true", help="Skip Lens.org queries")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing")
    parser.add_argument("--csv", default=str(ENRICHED_CSV), help="Input CSV path")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"Error: {csv_path} not found", file=sys.stderr)
        sys.exit(1)

    print("Patent Coverage Audit")
    print("=" * 50)

    results, total_local, total_lens = run_audit(csv_path, skip_api=args.skip_api)

    # Generate recommendations
    recommendations = []
    for chem, data in sorted(results.items(), key=lambda x: x[1].get("coverage_pct", 100)):
        if "gap" in data and data["gap"] > 100:
            recommendations.append({
                "chemistry": chem,
                "action": "fetch",
                "estimated_new": data["gap"],
                "priority": data.get("priority", "low"),
                "coverage_pct": data["coverage_pct"],
            })

    if recommendations:
        print(f"\n  Recommendations ({len(recommendations)} chemistries with gaps):")
        for r in recommendations[:10]:
            print(f"    [{r['priority']:>6s}] {r['chemistry']:20s}  "
                  f"~{r['estimated_new']:,} patents to fetch ({r['coverage_pct']:.0f}% coverage)")

    output = {
        "audit_date": datetime.now().isoformat(),
        "total_local": total_local,
        "total_lens": total_lens if total_lens > 0 else None,
        "overall_coverage_pct": round(total_local / total_lens * 100, 1) if total_lens > 0 else None,
        "by_chemistry": results,
        "recommendations": recommendations,
    }

    if args.dry_run:
        print(f"\n  [DRY RUN] Would write to {OUTPUT_JSON}")
        return

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_JSON, "w") as f:
        json.dump(output, f, indent=2)
    print(f"\n  Wrote {OUTPUT_JSON}")
    print("Done!")


if __name__ == "__main__":
    main()
