#!/usr/bin/env python3
"""Fetch enrichment data from the PatentsView API for all US patents.

Queries the free, keyless PatentsView API in batches of 1,000 to fetch:
- CPC codes, abstracts, filing dates, inventors, citation counts

Usage:
    python3 scripts/fetch_patent_enrichment.py
    python3 scripts/fetch_patent_enrichment.py --resume          # resume from checkpoint
    python3 scripts/fetch_patent_enrichment.py --batch-size 500  # smaller batches
    python3 scripts/fetch_patent_enrichment.py --dry-run         # preview without fetching

Output: patent_data/enrichment/patentsview_enrichment.jsonl
"""

import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path

try:
    import urllib.request
    import urllib.error
except ImportError:
    pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PATENT_CSV = PROJECT_ROOT / "patent_data" / "consolidated" / "all_patents.csv"
ENRICHMENT_DIR = PROJECT_ROOT / "patent_data" / "enrichment"
OUTPUT_FILE = ENRICHMENT_DIR / "patentsview_enrichment.jsonl"
CHECKPOINT_FILE = ENRICHMENT_DIR / "fetch_checkpoint.json"

# Increase CSV field size limit
csv.field_size_limit(sys.maxsize)

PATENTSVIEW_API = "https://api.patentsview.org/patents/query"

# Fields to request from PatentsView
API_FIELDS = [
    "patent_id",
    "patent_abstract",
    "patent_date",
    "app_date",
    "patent_title",
    "cpc_current",
    "inventor",
    "assignee",
    "citedby_patent_count",
    "cited_patent_count",
]


def strip_patent_id(patent_number: str) -> str | None:
    """Convert e.g. US10000038B2 -> 10000038 for PatentsView API."""
    if not patent_number.startswith("US"):
        return None
    # Remove US prefix and kind code (letter+digit suffix)
    m = re.match(r"^US(\d+)", patent_number)
    return m.group(1) if m else None


def load_patent_ids() -> list[str]:
    """Load all US patent IDs from the consolidated CSV."""
    ids = []
    with open(PATENT_CSV, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pn = row.get("patent_number", "")
            pid = strip_patent_id(pn)
            if pid:
                ids.append(pid)
    return ids


def load_checkpoint() -> dict:
    """Load checkpoint with last completed batch index."""
    if CHECKPOINT_FILE.exists():
        with open(CHECKPOINT_FILE) as f:
            return json.load(f)
    return {"last_batch": -1, "total_fetched": 0, "errors": 0}


def save_checkpoint(checkpoint: dict):
    with open(CHECKPOINT_FILE, "w") as f:
        json.dump(checkpoint, f, indent=2)


def query_patentsview(patent_ids: list[str], retries: int = 3) -> list[dict]:
    """Query PatentsView API for a batch of patent IDs."""
    payload = {
        "q": {"patent_id": patent_ids},
        "f": API_FIELDS,
        "o": {"per_page": len(patent_ids)},
    }

    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "UniversityOfIceland-IDN202M/1.0",
    }

    for attempt in range(retries):
        try:
            req = urllib.request.Request(PATENTSVIEW_API, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            return result.get("patents", [])
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 5 * (attempt + 1)
                print(f"    Rate limited, waiting {wait}s...")
                time.sleep(wait)
            elif e.code >= 500:
                wait = 3 * (attempt + 1)
                print(f"    Server error {e.code}, retrying in {wait}s...")
                time.sleep(wait)
            else:
                print(f"    HTTP error {e.code}: {e.reason}")
                return []
        except Exception as e:
            wait = 2 * (attempt + 1)
            print(f"    Error: {e}, retrying in {wait}s...")
            time.sleep(wait)

    return []


def flatten_patent(raw: dict) -> dict:
    """Flatten PatentsView API response into our enrichment format."""
    result = {
        "patent_id": raw.get("patent_id", ""),
        "abstract": raw.get("patent_abstract", ""),
        "grant_date": raw.get("patent_date", ""),
        "filing_date": raw.get("app_date", ""),
        "title": raw.get("patent_title", ""),
    }

    # CPC codes
    cpc_list = raw.get("cpc_current") or []
    result["cpc_codes"] = [
        c.get("cpc_group_id", "") for c in cpc_list if c.get("cpc_group_id")
    ]

    # Inventors
    inventors = raw.get("inventor") or []
    result["inventors"] = [
        f"{inv.get('inventor_first_name', '')} {inv.get('inventor_last_name', '')}".strip()
        for inv in inventors
        if inv.get("inventor_first_name") or inv.get("inventor_last_name")
    ]

    # Assignees
    assignees = raw.get("assignee") or []
    result["assignees"] = [
        a.get("assignee_organization", "")
        for a in assignees
        if a.get("assignee_organization")
    ]

    # Citations
    result["cited_by_count"] = raw.get("citedby_patent_count")
    result["cites_count"] = raw.get("cited_patent_count")

    return result


def main():
    parser = argparse.ArgumentParser(description="Fetch PatentsView enrichment data")
    parser.add_argument("--resume", action="store_true", help="Resume from checkpoint")
    parser.add_argument("--batch-size", type=int, default=1000, help="Patents per API call")
    parser.add_argument("--dry-run", action="store_true", help="Preview without fetching")
    parser.add_argument("--max-batches", type=int, default=0, help="Stop after N batches (0=all)")
    args = parser.parse_args()

    ENRICHMENT_DIR.mkdir(parents=True, exist_ok=True)

    # Load patent IDs
    print("Loading patent IDs from CSV...")
    all_ids = load_patent_ids()
    print(f"Found {len(all_ids)} US patent IDs")

    # Deduplicate
    all_ids = list(dict.fromkeys(all_ids))
    print(f"After dedup: {len(all_ids)} unique IDs")

    # Create batches
    batches = [all_ids[i:i + args.batch_size] for i in range(0, len(all_ids), args.batch_size)]
    print(f"Batches: {len(batches)} (size {args.batch_size})")

    if args.dry_run:
        print(f"\nDry run — would fetch {len(batches)} batches")
        print(f"Sample IDs: {all_ids[:5]}")
        print(f"Estimated time: ~{len(batches) * 1.5 / 60:.0f} minutes at 1 req/sec")
        return

    # Resume support
    checkpoint = load_checkpoint() if args.resume else {"last_batch": -1, "total_fetched": 0, "errors": 0}
    start_batch = checkpoint["last_batch"] + 1

    if start_batch > 0:
        print(f"Resuming from batch {start_batch} ({checkpoint['total_fetched']} already fetched)")

    # Open output file in append mode if resuming, write mode if fresh
    mode = "a" if args.resume and start_batch > 0 else "w"
    out_fh = open(OUTPUT_FILE, mode, encoding="utf-8")

    total_fetched = checkpoint["total_fetched"]
    errors = checkpoint["errors"]

    try:
        for batch_idx in range(start_batch, len(batches)):
            if args.max_batches and (batch_idx - start_batch) >= args.max_batches:
                print(f"\nStopped after {args.max_batches} batches (--max-batches)")
                break

            batch = batches[batch_idx]
            print(f"Batch {batch_idx + 1}/{len(batches)} ({len(batch)} IDs)...", end=" ", flush=True)

            patents = query_patentsview(batch)

            if patents:
                for raw in patents:
                    record = flatten_patent(raw)
                    out_fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                total_fetched += len(patents)
                print(f"got {len(patents)} results (total: {total_fetched})")
            else:
                errors += 1
                print(f"EMPTY (errors: {errors})")

            # Update checkpoint
            checkpoint = {"last_batch": batch_idx, "total_fetched": total_fetched, "errors": errors}
            save_checkpoint(checkpoint)

            # Rate limit: 1 request per second
            time.sleep(1)

    except KeyboardInterrupt:
        print(f"\n\nInterrupted. Progress saved at batch {checkpoint['last_batch'] + 1}")
    finally:
        out_fh.close()

    print(f"\nDone!")
    print(f"  Total records fetched: {total_fetched}")
    print(f"  Errors: {errors}")
    print(f"  Output: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
