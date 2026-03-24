#!/usr/bin/env python3
"""Deduplicate patents by patent family using union-find on family_members column.

Groups patents that share family members into invention families, picking the
earliest filing as the primary representative. Outputs:
  - patent_data/enrichment/family_dedup.json  (family grouping map)
  - patent_data/consolidated/family_groups.csv (one row per family)
  - patent_data/trends/family_scurve_counts.json (deduplicated counts for S-curve)

Usage:
    python3 scripts/deduplicate_families.py
    python3 scripts/deduplicate_families.py --dry-run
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
FAMILY_JSON = PROJECT_ROOT / "patent_data" / "enrichment" / "family_dedup.json"
FAMILY_CSV = PROJECT_ROOT / "patent_data" / "consolidated" / "family_groups.csv"
SCURVE_COUNTS = PROJECT_ROOT / "patent_data" / "trends" / "family_scurve_counts.json"

csv.field_size_limit(sys.maxsize)


class UnionFind:
    """Disjoint-set data structure with path compression and union by rank."""

    def __init__(self):
        self.parent = {}
        self.rank = {}

    def find(self, x):
        if x not in self.parent:
            self.parent[x] = x
            self.rank[x] = 0
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]  # path compression
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1


def parse_semicolon_field(val):
    """Parse semicolon-delimited string into list of stripped values."""
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        return [x.strip() for x in val.split(";") if x.strip()]
    return []


def build_family_groups(csv_path):
    """Read enriched CSV, build union-find from family_members, return groups.

    Returns:
        patent_to_family: {patent_number: family_id}
        family_groups: {family_id: {primary, members, chemistry, earliest_filing, count}}
        patent_data: {patent_number: {chemistry, filing_date}} for all patents
    """
    uf = UnionFind()
    patent_data = {}  # patent_number -> {chemistry, filing_date}

    print("  Reading patents and building family graph...")
    with open(csv_path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pn = row.get("patent_number", "").strip()
            if not pn:
                continue

            patent_data[pn] = {
                "chemistry": row.get("chemistry", "other"),
                "filing_date": row.get("filing_date", ""),
            }

            # Parse family members and union them
            members = parse_semicolon_field(row.get("family_members", ""))
            for member in members:
                member = member.strip()
                if member and member != pn:
                    uf.union(pn, member)

    print(f"  Loaded {len(patent_data)} patents")

    # Group patents by their union-find root
    root_to_patents = defaultdict(set)
    for pn in patent_data:
        root = uf.find(pn)
        root_to_patents[root].add(pn)

    # Also add family members that aren't in our dataset (external references)
    # but are connected to our patents
    for pn in list(uf.parent.keys()):
        root = uf.find(pn)
        if root in root_to_patents or any(uf.find(p) == root for p in patent_data):
            root_to_patents[root].add(pn)

    # Build family groups using only patents we have data for
    family_groups = {}
    patent_to_family = {}

    for root, all_members in root_to_patents.items():
        # Only include members that are in our dataset
        our_members = [m for m in all_members if m in patent_data]
        if not our_members:
            continue

        # Find primary: earliest filing date
        primary = min(our_members, key=lambda p: patent_data[p]["filing_date"] or "9999")

        # Consensus chemistry: most common among our members
        chem_counts = Counter(patent_data[m]["chemistry"] for m in our_members)
        chemistry = chem_counts.most_common(1)[0][0]

        family_id = f"FAM-{primary}"
        family_groups[family_id] = {
            "primary": primary,
            "members": sorted(our_members),
            "all_family_refs": len(all_members),  # includes external refs
            "chemistry": chemistry,
            "earliest_filing": patent_data[primary]["filing_date"],
            "count": len(our_members),
        }

        for m in our_members:
            patent_to_family[m] = family_id

    # Patents without any family members are singleton families
    for pn in patent_data:
        if pn not in patent_to_family:
            family_id = f"FAM-{pn}"
            family_groups[family_id] = {
                "primary": pn,
                "members": [pn],
                "all_family_refs": 1,
                "chemistry": patent_data[pn]["chemistry"],
                "earliest_filing": patent_data[pn]["filing_date"],
                "count": 1,
            }
            patent_to_family[pn] = family_id

    return patent_to_family, family_groups, patent_data


def compute_scurve_counts(family_groups):
    """Compute {chemistry: {year: count}} using only primary family members."""
    counts = defaultdict(Counter)
    for fam in family_groups.values():
        filing = fam["earliest_filing"]
        if filing and len(filing) >= 4:
            try:
                year = int(filing[:4])
                counts[fam["chemistry"]][year] += 1
            except ValueError:
                pass
    # Convert to plain dict with string keys
    return {chem: {str(y): c for y, c in sorted(yc.items())}
            for chem, yc in sorted(counts.items())}


def write_outputs(patent_to_family, family_groups, patent_data, dry_run=False):
    """Write family_dedup.json, family_groups.csv, and family_scurve_counts.json."""
    total_patents = len(patent_data)
    unique_families = len(family_groups)
    singleton_families = sum(1 for f in family_groups.values() if f["count"] == 1)
    multi_member = unique_families - singleton_families

    # Family size distribution
    sizes = [f["count"] for f in family_groups.values()]
    size_dist = Counter(sizes)

    stats = {
        "total_patents": total_patents,
        "unique_families": unique_families,
        "singleton_families": singleton_families,
        "multi_member_families": multi_member,
        "dedup_ratio": round(1 - unique_families / total_patents, 4) if total_patents > 0 else 0,
        "avg_family_size": round(sum(sizes) / len(sizes), 2) if sizes else 0,
        "max_family_size": max(sizes) if sizes else 0,
        "size_distribution": {str(k): v for k, v in sorted(size_dist.items())[:20]},
        "analysis_date": datetime.now().isoformat(),
    }

    print(f"\n  Results:")
    print(f"    Total patents:        {total_patents:,}")
    print(f"    Unique families:      {unique_families:,}")
    print(f"    Deduplication ratio:  {stats['dedup_ratio']:.1%}")
    print(f"    Singleton families:   {singleton_families:,}")
    print(f"    Multi-member families: {multi_member:,}")
    print(f"    Avg family size:      {stats['avg_family_size']:.1f}")
    print(f"    Max family size:      {stats['max_family_size']}")

    # Chemistry breakdown
    chem_counts_raw = Counter()
    chem_counts_dedup = Counter()
    for fam in family_groups.values():
        chem_counts_dedup[fam["chemistry"]] += 1
        chem_counts_raw[fam["chemistry"]] += fam["count"]

    print(f"\n  Per-chemistry deduplication:")
    for chem in sorted(chem_counts_raw, key=lambda c: -chem_counts_raw[c]):
        raw = chem_counts_raw[chem]
        dedup = chem_counts_dedup[chem]
        ratio = 1 - dedup / raw if raw > 0 else 0
        print(f"    {chem:20s}  {raw:>6,} -> {dedup:>6,}  ({ratio:.0%} dedup)")

    if dry_run:
        print("\n  [DRY RUN] Would write outputs")
        return

    # Write family_dedup.json
    FAMILY_JSON.parent.mkdir(parents=True, exist_ok=True)
    output = {
        "stats": stats,
        "patent_to_family": patent_to_family,
        # Don't write full family_groups to JSON (too large), just stats + lookup
    }
    with open(FAMILY_JSON, "w") as f:
        json.dump(output, f, indent=2)
    print(f"\n  Wrote {FAMILY_JSON}")

    # Write family_groups.csv
    FAMILY_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(FAMILY_CSV, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["family_id", "primary_patent", "family_size",
                         "chemistry", "earliest_filing", "members"])
        for fid in sorted(family_groups, key=lambda k: -family_groups[k]["count"]):
            fam = family_groups[fid]
            writer.writerow([
                fid, fam["primary"], fam["count"], fam["chemistry"],
                fam["earliest_filing"], "; ".join(fam["members"]),
            ])
    print(f"  Wrote {FAMILY_CSV}")

    # Write S-curve counts
    scurve_counts = compute_scurve_counts(family_groups)
    SCURVE_COUNTS.parent.mkdir(parents=True, exist_ok=True)
    with open(SCURVE_COUNTS, "w") as f:
        json.dump({
            "description": "Family-deduplicated patent counts per chemistry per year",
            "analysis_date": datetime.now().isoformat(),
            "counts": scurve_counts,
        }, f, indent=2)
    print(f"  Wrote {SCURVE_COUNTS}")


def main():
    parser = argparse.ArgumentParser(description="Deduplicate patents by family")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing")
    parser.add_argument("--csv", default=str(ENRICHED_CSV), help="Input CSV path")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"Error: {csv_path} not found", file=sys.stderr)
        sys.exit(1)

    print("Patent Family Deduplication")
    print("=" * 50)

    patent_to_family, family_groups, patent_data = build_family_groups(csv_path)
    write_outputs(patent_to_family, family_groups, patent_data, dry_run=args.dry_run)

    print("\nDone!")


if __name__ == "__main__":
    main()
