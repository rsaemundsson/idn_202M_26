#!/usr/bin/env python3
"""
Enrich existing structured patents with forward citation counts from Lens.org.

Walks patent_data/structured/*.json, skips records that already have
forward_citations_count populated, groups the rest by (jurisdiction, kind),
and batches doc_numbers into Lens search queries (~100 per call). Parses
biblio.cited_by.patents from each match and writes the count back into
the structured record without disturbing other fields.

Usage:
    # Probe — 1 batch only, prints what it would do
    LENS_API_TOKEN=... python3 scripts/fetch_lens_citations.py --probe

    # Real run with quota cap (recommended first)
    LENS_API_TOKEN=... python3 scripts/fetch_lens_citations.py --max-calls 50 --resume

    # Run only for one chemistry (highest-priority chemistries first)
    LENS_API_TOKEN=... python3 scripts/fetch_lens_citations.py --chemistry li-ion --resume

    # Full run
    LENS_API_TOKEN=... python3 scripts/fetch_lens_citations.py --resume
"""

import argparse
import csv
import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STRUCTURED_DIR = PROJECT_ROOT / "patent_data" / "structured"
CONSOLIDATED_CSV = PROJECT_ROOT / "patent_data" / "consolidated" / "all_patents.csv"
ENRICHMENT_DIR = PROJECT_ROOT / "patent_data" / "enrichment"
CHECKPOINT_FILE = ENRICHMENT_DIR / "lens_citations_checkpoint.json"
LENS_API_URL = "https://api.lens.org/patent/search"

# Regex to split a patent number like "US9362552B2" into (US, 9362552, B2).
# Handles a few common kinds: A, A1, A2, B1, B2, U1, etc.
PNUM_RE = re.compile(r"^([A-Z]{2})(\d+)([A-Z]\d?)?$")

BATCH_SIZE = 100  # Lens search returns up to 100 docs per call
SLEEP_BETWEEN_CALLS = 2.0  # be polite — Tier 1 may be running concurrently


def parse_patent_number(pnum):
    """Split a patent_number string into (jurisdiction, doc_number, kind) or None."""
    if not pnum:
        return None
    m = PNUM_RE.match(pnum.strip())
    if not m:
        return None
    return m.group(1), m.group(2), (m.group(3) or "")


def get_value(field):
    """Pull .value out of a structured field dict."""
    if isinstance(field, dict):
        return field.get("value")
    return None


def needs_enrichment(structured):
    """True if the record has no forward_citations_count yet."""
    fwd = structured.get("forward_citations_count", {})
    return get_value(fwd) is None


def patent_chemistry(structured):
    """Pull chemistry value (or None)."""
    return get_value(structured.get("chemistry", {}))


def safe_filename(patent_number):
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(patent_number))


def lens_request(query, token, retries=3):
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
                return json.loads(resp.read().decode("utf-8")), None
        except HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            if e.code == 429:
                wait = min(2 ** (attempt + 2), 60)
                print(f"  Rate limited (429), waiting {wait}s...")
                time.sleep(wait)
                continue
            if e.code == 401:
                return None, "auth"
            if e.code == 403:
                return None, "quota"
            print(f"  HTTP {e.code}: {body[:200]}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            return None, f"http_{e.code}"
        except URLError as e:
            print(f"  Network error: {e}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            return None, "network"
    return None, "retries_exhausted"


def build_batch_query(jurisdiction, kind, doc_numbers):
    """Query for up to BATCH_SIZE patents sharing a jurisdiction/kind."""
    must = [
        {"term": {"jurisdiction": jurisdiction}},
        {"terms": {"doc_number": doc_numbers}},
    ]
    if kind:
        must.append({"term": {"kind": kind}})
    return {
        "query": {"bool": {"must": must}},
        "size": min(BATCH_SIZE, len(doc_numbers)),
        "include": ["jurisdiction", "doc_number", "kind", "biblio"],
    }


def extract_forward_count(doc):
    """Pull len(biblio.cited_by.patents) from a Lens response doc."""
    biblio = doc.get("biblio", {})
    if not isinstance(biblio, dict):
        return 0
    cited_by = biblio.get("cited_by", {})
    if not isinstance(cited_by, dict):
        return 0
    patents = cited_by.get("patents", [])
    if not isinstance(patents, list):
        return 0
    return len(patents)


def extract_pnum_from_doc(doc):
    j = doc.get("jurisdiction", "")
    n = doc.get("doc_number", "")
    k = doc.get("kind", "") or ""
    if j and n:
        return f"{j}{n}{k}"
    return None


def update_structured_file(file_path, forward_count):
    """Merge forward_citations_count into a structured JSON file in place."""
    try:
        with open(file_path) as f:
            data = json.load(f)
    except (json.JSONDecodeError, FileNotFoundError):
        return False
    data["forward_citations_count"] = {
        "value": forward_count,
        "confidence": 0.85,
        "evidence": ["Lens.org search API biblio.cited_by.patents"],
    }
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return True


def collect_targets(chemistry_filter=None):
    """Use the consolidated CSV to find candidates fast.

    Walking 160K+ JSON files takes 10+ minutes. The consolidated CSV has
    chemistry + patent_number + forward_citations_count for ~148K patents.
    Patents added after the CSV was last consolidated are missed by this scan;
    re-run after consolidation to pick them up.
    """
    targets = []
    skipped_already = 0
    skipped_unparseable = 0
    skipped_chem = 0
    skipped_missing_file = 0

    if not CONSOLIDATED_CSV.exists():
        print(f"  ERROR: {CONSOLIDATED_CSV} not found. Run reconsolidate first.", file=sys.stderr)
        sys.exit(1)

    with open(CONSOLIDATED_CSV, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            fwd = (row.get("forward_citations_count") or "").strip()
            if fwd and fwd != "":
                skipped_already += 1
                continue
            chem = row.get("chemistry", "")
            if chemistry_filter and chem != chemistry_filter:
                skipped_chem += 1
                continue
            pnum = (row.get("patent_number") or "").strip()
            parsed = parse_patent_number(pnum)
            if not parsed:
                skipped_unparseable += 1
                continue
            j, n, k = parsed
            file_path = STRUCTURED_DIR / f"{safe_filename(pnum)}.json"
            if not file_path.exists():
                skipped_missing_file += 1
                continue
            targets.append((j, k, n, file_path))
    return targets, {
        "already": skipped_already,
        "unparseable": skipped_unparseable,
        "wrong_chem": skipped_chem,
        "missing_file": skipped_missing_file,
    }


def load_checkpoint():
    if CHECKPOINT_FILE.exists():
        try:
            return json.load(open(CHECKPOINT_FILE))
        except json.JSONDecodeError:
            pass
    return {"completed_groups": [], "total_enriched": 0, "total_calls": 0}


def save_checkpoint(cp):
    ENRICHMENT_DIR.mkdir(parents=True, exist_ok=True)
    with open(CHECKPOINT_FILE, "w") as f:
        json.dump(cp, f, indent=2)


def main():
    parser = argparse.ArgumentParser(description="Enrich structured patents with Lens.org forward citations")
    parser.add_argument("--chemistry", default=None, help="Restrict to one chemistry")
    parser.add_argument("--max-calls", type=int, default=None, help="Cap on API calls (for quota safety)")
    parser.add_argument("--probe", action="store_true", help="Probe mode: 1 batch only, show what was found")
    parser.add_argument("--resume", action="store_true", help="Resume from checkpoint, skip completed groups")
    parser.add_argument("--sleep", type=float, default=SLEEP_BETWEEN_CALLS, help="Seconds between API calls")
    args = parser.parse_args()

    token = os.environ.get("LENS_API_TOKEN", "")
    if not token:
        print("LENS_API_TOKEN not set", file=sys.stderr)
        sys.exit(1)

    print(f"Scanning {STRUCTURED_DIR}...")
    targets, skipped = collect_targets(chemistry_filter=args.chemistry)
    print(f"  Found {len(targets)} patents needing forward-citation enrichment")
    print(f"  Skipped: {skipped['already']} already enriched, "
          f"{skipped['unparseable']} unparseable patent_number, "
          f"{skipped['wrong_chem']} wrong chemistry, "
          f"{skipped['missing_file']} missing structured file")

    if not targets:
        print("Nothing to do.")
        return

    # Group by (jurisdiction, kind) so each batch query has homogeneous filters
    groups = defaultdict(list)  # (j, k) -> list of (doc_number, file_path)
    for j, k, n, f in targets:
        groups[(j, k)].append((n, f))

    print(f"  Grouped into {len(groups)} (jurisdiction, kind) buckets")

    cp = load_checkpoint() if args.resume else {"completed_groups": [], "total_enriched": 0, "total_calls": 0}
    completed = set(tuple(g) for g in cp["completed_groups"])

    total_calls = cp["total_calls"]
    total_enriched = cp["total_enriched"]
    total_zero = 0

    # Process largest groups first — most efficient use of API calls
    sorted_groups = sorted(groups.items(), key=lambda kv: -len(kv[1]))

    for (j, k), patents in sorted_groups:
        if (j, k) in completed:
            print(f"  [skip] {j}/{k or '-'}: already completed")
            continue

        print(f"\n  Processing {j}/{k or '-'}: {len(patents)} patents")
        # Slice into BATCH_SIZE chunks
        for batch_start in range(0, len(patents), BATCH_SIZE):
            if args.max_calls is not None and total_calls >= args.max_calls:
                print(f"  Hit --max-calls limit ({args.max_calls}). Stopping.")
                cp["total_calls"] = total_calls
                cp["total_enriched"] = total_enriched
                save_checkpoint(cp)
                _print_summary(total_calls, total_enriched, total_zero)
                return

            chunk = patents[batch_start:batch_start + BATCH_SIZE]
            doc_numbers = [n for n, _ in chunk]
            file_lookup = {n: f for n, f in chunk}

            query = build_batch_query(j, k, doc_numbers)
            result, err = lens_request(query, token)
            total_calls += 1

            if err == "auth":
                print("  Auth failed (401). Token expired?", file=sys.stderr)
                cp["total_calls"] = total_calls
                cp["total_enriched"] = total_enriched
                save_checkpoint(cp)
                sys.exit(1)
            if err == "quota":
                print("  Quota exhausted (403). Stopping cleanly.", file=sys.stderr)
                cp["total_calls"] = total_calls
                cp["total_enriched"] = total_enriched
                save_checkpoint(cp)
                _print_summary(total_calls, total_enriched, total_zero)
                return
            if not result:
                print(f"  Batch failed ({err}), continuing")
                time.sleep(args.sleep)
                continue

            docs = result.get("data", [])
            print(f"    call #{total_calls}: requested {len(doc_numbers)}, matched {len(docs)}")

            for doc in docs:
                doc_pnum = doc.get("doc_number")
                if not doc_pnum or doc_pnum not in file_lookup:
                    continue
                fwd = extract_forward_count(doc)
                if fwd > 0:
                    total_enriched += 1
                else:
                    total_zero += 1
                update_structured_file(file_lookup[doc_pnum], fwd)

            if args.probe:
                print("\n  [probe] Stopping after 1 batch.")
                _print_summary(total_calls, total_enriched, total_zero)
                return

            time.sleep(args.sleep)

        # Mark group complete
        completed.add((j, k))
        cp["completed_groups"] = [list(g) for g in completed]
        cp["total_calls"] = total_calls
        cp["total_enriched"] = total_enriched
        save_checkpoint(cp)
        print(f"  [done] {j}/{k or '-'}")

    _print_summary(total_calls, total_enriched, total_zero)


def _print_summary(calls, enriched, zero):
    print(f"\n{'=' * 60}")
    print("Forward-citations enrichment summary")
    print(f"  API calls used:        {calls}")
    print(f"  Patents with citations: {enriched}")
    print(f"  Patents with 0 citations: {zero}")
    print(f"  Checkpoint:            {CHECKPOINT_FILE}")


if __name__ == "__main__":
    main()
