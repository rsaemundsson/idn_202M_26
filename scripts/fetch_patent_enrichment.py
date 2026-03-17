#!/usr/bin/env python3
"""Fetch enrichment data from PatentsView bulk TSV downloads.

Downloads bulk TSV files from PatentsView's S3 bucket and filters for our
battery patent IDs. This replaces the old API approach (discontinued May 2025).

Bulk files downloaded:
  - g_cpc_current.tsv      (CPC classifications — critical for chemistry)
  - g_application.tsv       (filing dates)
  - g_patent_abstract.tsv   (abstracts — for regex classification fallback)
  - g_assignee_disambiguated.tsv  (assignee organizations)
  - g_inventor_disambiguated.tsv  (inventor names)

Usage:
    python3 scripts/fetch_patent_enrichment.py                  # download + process all
    python3 scripts/fetch_patent_enrichment.py --skip-download  # process already-downloaded TSVs
    python3 scripts/fetch_patent_enrichment.py --dry-run        # preview without downloading
    python3 scripts/fetch_patent_enrichment.py --tables cpc application  # specific tables only

Output: patent_data/enrichment/patentsview_enrichment.jsonl
"""

import argparse
import csv
import io
import json
import re
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PATENT_CSV = PROJECT_ROOT / "patent_data" / "consolidated" / "all_patents.csv"
ENRICHMENT_DIR = PROJECT_ROOT / "patent_data" / "enrichment"
OUTPUT_FILE = ENRICHMENT_DIR / "patentsview_enrichment.jsonl"
DOWNLOAD_DIR = PROJECT_ROOT / "patent_data" / "uspto_raw"

# Increase CSV field size limit
csv.field_size_limit(sys.maxsize)

# PatentsView bulk TSV files on S3
S3_BASE = "https://s3.amazonaws.com/data.patentsview.org/download"

BULK_TABLES = {
    "cpc": {
        "file": "g_cpc_current.tsv.zip",
        "description": "CPC classifications (495 MB)",
        "key_col": "patent_id",
        "value_cols": ["cpc_group", "cpc_type", "cpc_sequence"],
        "multi_row": True,  # multiple CPC codes per patent
    },
    "application": {
        "file": "g_application.tsv.zip",
        "description": "Application/filing dates (71 MB)",
        "key_col": "patent_id",
        "value_cols": ["filing_date"],
        "multi_row": False,
    },
    "abstract": {
        "file": "g_patent_abstract.tsv.zip",
        "description": "Patent abstracts (1.7 GB)",
        "key_col": "patent_id",
        "value_cols": ["patent_abstract"],
        "multi_row": False,
    },
    "assignee": {
        "file": "g_assignee_disambiguated.tsv.zip",
        "description": "Assignee organizations (359 MB)",
        "key_col": "patent_id",
        "value_cols": ["disambig_assignee_organization", "assignee_sequence"],
        "multi_row": True,
    },
    "inventor": {
        "file": "g_inventor_disambiguated.tsv.zip",
        "description": "Inventor names (699 MB)",
        "key_col": "patent_id",
        "value_cols": [
            "disambig_inventor_name_first", "disambig_inventor_name_last",
            "inventor_sequence",
        ],
        "multi_row": True,
    },
}


def strip_patent_id(patent_number: str) -> str | None:
    """Convert e.g. US10000038B2 -> 10000038 for PatentsView lookup."""
    if not patent_number.startswith("US"):
        return None
    m = re.match(r"^US(\d+)", patent_number)
    return m.group(1) if m else None


def load_patent_ids() -> set[str]:
    """Load all US patent IDs from the consolidated CSV."""
    ids = set()
    with open(PATENT_CSV, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pn = row.get("patent_number", "")
            pid = strip_patent_id(pn)
            if pid:
                ids.add(pid)
    return ids


def download_table(table_name: str, force: bool = False) -> Path:
    """Download a bulk TSV zip from S3 if not already present."""
    config = BULK_TABLES[table_name]
    zip_path = DOWNLOAD_DIR / config["file"]

    if zip_path.exists() and not force:
        size_mb = zip_path.stat().st_size / 1_000_000
        print(f"  Already downloaded: {zip_path.name} ({size_mb:.0f} MB)")
        return zip_path

    url = f"{S3_BASE}/{config['file']}"
    print(f"  Downloading {config['file']} ({config['description']})...")
    print(f"    URL: {url}")

    try:
        subprocess.run(
            ["curl", "-#", "-o", str(zip_path), url],
            check=True,
            timeout=1800,  # 30 min max
        )
        size_mb = zip_path.stat().st_size / 1_000_000
        print(f"    Done: {size_mb:.0f} MB")
    except subprocess.CalledProcessError as e:
        print(f"    Download failed: {e}")
        if zip_path.exists():
            zip_path.unlink()
        raise
    except subprocess.TimeoutExpired:
        print("    Download timed out after 30 minutes")
        if zip_path.exists():
            zip_path.unlink()
        raise

    return zip_path


def stream_tsv_from_zip(zip_path: Path, patent_ids: set[str],
                        table_name: str) -> dict:
    """Stream through a zipped TSV, keeping only rows matching our patent IDs.

    Returns a dict of {patent_id: data} where data structure depends on table.
    """
    config = BULK_TABLES[table_name]
    key_col = config["key_col"]
    value_cols = config["value_cols"]
    multi_row = config["multi_row"]

    results = defaultdict(list) if multi_row else {}
    matched = 0
    total = 0

    print(f"  Processing {zip_path.name}...", flush=True)

    with zipfile.ZipFile(zip_path) as zf:
        tsv_name = zf.namelist()[0]
        with zf.open(tsv_name) as raw:
            reader = csv.DictReader(
                io.TextIOWrapper(raw, encoding="utf-8", errors="replace"),
                delimiter="\t",
                quotechar='"',
            )
            for row in reader:
                total += 1
                if total % 5_000_000 == 0:
                    print(f"    ...{total:,} rows scanned, {matched:,} matched", flush=True)

                pid = row.get(key_col, "").strip('"')
                if pid not in patent_ids:
                    continue

                matched += 1
                extracted = {col: row.get(col, "").strip('"') for col in value_cols}

                if multi_row:
                    results[pid].append(extracted)
                else:
                    results[pid] = extracted

    print(f"    Scanned {total:,} rows, matched {matched:,} for our patents")
    return dict(results)


def merge_enrichment(patent_ids: set[str], cpc_data: dict, app_data: dict,
                     abstract_data: dict, assignee_data: dict,
                     inventor_data: dict) -> list[dict]:
    """Merge all enrichment data into one record per patent."""
    records = []

    for pid in sorted(patent_ids):
        record = {"patent_id": pid}

        # CPC codes
        cpc_entries = cpc_data.get(pid, [])
        record["cpc_codes"] = [
            e["cpc_group"] for e in cpc_entries
            if e.get("cpc_group") and e.get("cpc_type") != "additional"
        ]
        # Also keep all CPC codes (including additional) for thoroughness
        record["cpc_codes_all"] = [
            e["cpc_group"] for e in cpc_entries if e.get("cpc_group")
        ]

        # Filing date
        app = app_data.get(pid, {})
        filing_date = app.get("filing_date", "")
        if filing_date and not filing_date.startswith("1074"):  # bad data sentinel
            record["filing_date"] = filing_date

        # Abstract
        abstract_entry = abstract_data.get(pid, {})
        abstract = abstract_entry.get("patent_abstract", "")
        if abstract:
            record["abstract"] = abstract

        # Assignees
        assignee_entries = assignee_data.get(pid, [])
        assignees = [
            e["disambig_assignee_organization"]
            for e in assignee_entries
            if e.get("disambig_assignee_organization")
        ]
        if assignees:
            record["assignees"] = assignees

        # Inventors
        inventor_entries = inventor_data.get(pid, [])
        inventors = [
            f"{e.get('disambig_inventor_name_first', '')} {e.get('disambig_inventor_name_last', '')}".strip()
            for e in inventor_entries
            if e.get("disambig_inventor_name_first") or e.get("disambig_inventor_name_last")
        ]
        if inventors:
            record["inventors"] = inventors

        # Only write records that have at least some enrichment data
        if len(record) > 1:
            records.append(record)

    return records


def main():
    parser = argparse.ArgumentParser(
        description="Fetch PatentsView bulk TSV data for battery patent enrichment"
    )
    parser.add_argument("--skip-download", action="store_true",
                        help="Skip downloading, process already-downloaded TSVs")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview what would be downloaded")
    parser.add_argument("--tables", nargs="+",
                        default=list(BULK_TABLES.keys()),
                        choices=list(BULK_TABLES.keys()),
                        help="Which tables to download/process (default: all)")
    parser.add_argument("--force-download", action="store_true",
                        help="Re-download even if files exist")
    args = parser.parse_args()

    ENRICHMENT_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

    # Load our patent IDs
    print("Loading patent IDs from CSV...")
    patent_ids = load_patent_ids()
    print(f"Found {len(patent_ids):,} unique US patent IDs to enrich")

    if args.dry_run:
        print(f"\nDry run — would download and process:")
        for name in args.tables:
            config = BULK_TABLES[name]
            print(f"  {config['file']}: {config['description']}")
        print(f"\nWould filter for {len(patent_ids):,} patent IDs")
        print(f"Output: {OUTPUT_FILE}")
        return

    # Step 1: Download bulk TSV files
    if not args.skip_download:
        print(f"\n{'='*60}")
        print("Step 1: Downloading PatentsView bulk TSV files")
        print(f"{'='*60}")
        for name in args.tables:
            download_table(name, force=args.force_download)

    # Step 2: Process each table
    print(f"\n{'='*60}")
    print("Step 2: Filtering bulk data for our patent IDs")
    print(f"{'='*60}")

    cpc_data = {}
    app_data = {}
    abstract_data = {}
    assignee_data = {}
    inventor_data = {}

    for name in args.tables:
        config = BULK_TABLES[name]
        zip_path = DOWNLOAD_DIR / config["file"]
        if not zip_path.exists():
            print(f"  Skipping {name}: {zip_path.name} not found")
            continue

        data = stream_tsv_from_zip(zip_path, patent_ids, name)

        if name == "cpc":
            cpc_data = data
        elif name == "application":
            app_data = data
        elif name == "abstract":
            abstract_data = data
        elif name == "assignee":
            assignee_data = data
        elif name == "inventor":
            inventor_data = data

    # Step 3: Merge and write output
    print(f"\n{'='*60}")
    print("Step 3: Merging enrichment data")
    print(f"{'='*60}")

    records = merge_enrichment(
        patent_ids, cpc_data, app_data, abstract_data,
        assignee_data, inventor_data
    )

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    # Summary
    has_cpc = sum(1 for r in records if r.get("cpc_codes"))
    has_abstract = sum(1 for r in records if r.get("abstract"))
    has_filing = sum(1 for r in records if r.get("filing_date"))
    has_assignee = sum(1 for r in records if r.get("assignees"))
    has_inventor = sum(1 for r in records if r.get("inventors"))

    print(f"\nDone! Wrote {len(records):,} enrichment records to {OUTPUT_FILE}")
    print(f"  With CPC codes:  {has_cpc:,} ({100*has_cpc/max(len(records),1):.1f}%)")
    print(f"  With abstracts:  {has_abstract:,} ({100*has_abstract/max(len(records),1):.1f}%)")
    print(f"  With filing date: {has_filing:,} ({100*has_filing/max(len(records),1):.1f}%)")
    print(f"  With assignees:  {has_assignee:,} ({100*has_assignee/max(len(records),1):.1f}%)")
    print(f"  With inventors:  {has_inventor:,} ({100*has_inventor/max(len(records),1):.1f}%)")


if __name__ == "__main__":
    main()
