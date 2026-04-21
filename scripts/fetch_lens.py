#!/usr/bin/env python3
"""
Fetch battery patent data from Lens.org Patent Search API.

Queries by CPC code and date range to fill gaps in PatentsView bulk data,
especially for recent 2025-2026 patents.

Usage:
    # Fetch all chemistries from 2025 onwards
    python3 scripts/fetch_lens.py --chemistries all --date-from 2025-01-01 --limit 5000

    # Single chemistry
    python3 scripts/fetch_lens.py --chemistries li-ion --date-from 2025-01-01

    # Resume interrupted fetch
    python3 scripts/fetch_lens.py --chemistries all --date-from 2025-01-01 --resume

    # Dry run (show queries without executing)
    python3 scripts/fetch_lens.py --chemistries all --date-from 2025-01-01 --dry-run

Environment:
    LENS_API_TOKEN — required, get free at https://www.lens.org/lens/user/subscriptions
"""

import argparse
import json
import os
import re
import sys
import time
import csv
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PATENT_DATA = PROJECT_ROOT / "patent_data"
STRUCTURED_DIR = PATENT_DATA / "structured"
CONSOLIDATED_DIR = PATENT_DATA / "consolidated"
ENRICHMENT_DIR = PATENT_DATA / "enrichment"
CHECKPOINT_FILE = ENRICHMENT_DIR / "lens_checkpoint.json"

LENS_API_URL = "https://api.lens.org/patent/search"

# CPC → chemistry mapping (same priority as enrich_patents.py)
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
    # Fuel cells — Lens.org doesn't match bare "H01M8/", use sub-groups
    ("fuel-cell", ["H01M8/10", "H01M8/04", "H01M8/02", "H01M8/00",
                   "H01M8/06", "H01M8/08", "H01M8/12", "H01M8/22", "H01M8/24"]),
    # Supercapacitors — sub-groups of H01G11/
    ("supercapacitor", ["H01G11/00", "H01G11/08", "H01G11/22", "H01G11/24",
                        "H01G11/26", "H01G11/28", "H01G11/30", "H01G11/46",
                        "H01G11/52", "H01G11/56", "H01G11/86"]),
    # Primary cells — sub-groups of H01M6/
    ("primary-cell", ["H01M6/00", "H01M6/14", "H01M6/16", "H01M6/04",
                      "H01M6/08", "H01M6/10", "H01M6/50"]),
]

# Schema fields (same as scrape_patents.py / enrich_patents.py)
SCHEMA_FIELDS = [
    "patent_number", "title", "abstract", "inventors", "assignees",
    "filing_date", "publication_date", "grant_date", "priority_date",
    "cpc_classifications", "ipc_classifications",
    "forward_citations_count", "backward_citations_count", "cited_patents",
    "legal_status", "family_members", "claims_count", "independent_claims",
    "description_excerpt",
]

REQUIRED_FIELDS = ["patent_number", "title", "abstract", "inventors", "assignees", "filing_date"]


def get_api_token():
    """Get Lens.org API token from environment."""
    token = os.environ.get("LENS_API_TOKEN", "")
    if not token:
        print("Error: LENS_API_TOKEN environment variable not set.", file=sys.stderr)
        print("Get a free token at: https://www.lens.org/lens/user/subscriptions", file=sys.stderr)
        sys.exit(1)
    return token


LENS_INCLUDE_FIELDS = [
    "lens_id",
    "doc_number",
    "jurisdiction",
    "kind",
    "date_published",
    "doc_key",
    "abstract",
    "biblio",
    "legal_status",
    "families",
]


def build_query(cpc_prefix, date_from=None, date_to=None, offset=0, size=100, scroll=None):
    """Build a Lens.org patent search query.

    If `scroll` is set (e.g. "1m"), use cursor-based pagination — required by
    Lens once a result set exceeds 10,000 hits. Cursor mode forbids `from`,
    so we omit it. Subsequent pages are fetched via build_scroll_query().
    """
    must_clauses = [
        {"match": {"class_cpc.symbol": cpc_prefix}}
    ]

    if date_from or date_to:
        date_range = {}
        if date_from:
            date_range["gte"] = date_from
        if date_to:
            date_range["lte"] = date_to
        must_clauses.append({"range": {"date_published": date_range}})

    query = {
        "query": {
            "bool": {
                "must": must_clauses
            }
        },
        "size": size,
        "include": LENS_INCLUDE_FIELDS,
        "sort": [{"date_published": "desc"}],
    }
    if scroll:
        query["scroll"] = scroll
    else:
        query["from"] = offset
    return query


def build_scroll_query(scroll_id, scroll="1m"):
    """Continuation query for an open scroll cursor."""
    return {"scroll_id": scroll_id, "scroll": scroll}


def lens_api_request(query, token, retries=6):
    """Make a request to the Lens.org patent API with retries.

    Lens enforces a per-hour (and per-day) rate limit. When we hit it,
    a short retry budget gives up too fast and silently drops chemistries.
    The backoff schedule below (4s, 30s, 120s, 300s, 600s, 600s) lets a
    single call ride through ~28 minutes of throttling before giving up,
    which is enough to recover from most per-hour rate windows.
    """
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    data = json.dumps(query).encode("utf-8")
    rate_limit_backoff = [4, 30, 120, 300, 600, 600]

    for attempt in range(retries):
        try:
            req = Request(LENS_API_URL, data=data, headers=headers, method="POST")
            with urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            if e.code == 429:
                wait = rate_limit_backoff[min(attempt, len(rate_limit_backoff) - 1)]
                print(f"  Rate limited (429), waiting {wait}s (attempt {attempt + 1}/{retries})...")
                time.sleep(wait)
                continue
            elif e.code == 401:
                print(f"Error: Invalid API token (401). Check LENS_API_TOKEN.", file=sys.stderr)
                sys.exit(1)
            else:
                print(f"  HTTP {e.code}: {body[:200]}")
                if attempt < retries - 1:
                    time.sleep(2 ** attempt)
                    continue
                return None
        except URLError as e:
            print(f"  Network error: {e}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            return None
        except Exception as e:
            print(f"  Unexpected error: {e}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            return None
    return None


def extract_patent_number(doc):
    """Extract a normalized patent number from a Lens.org document."""
    jurisdiction = doc.get("jurisdiction", "")
    doc_number = doc.get("doc_number", "")
    kind = doc.get("kind", "")

    if jurisdiction and doc_number:
        pnum = f"{jurisdiction}{doc_number}"
        if kind:
            pnum += kind
        return pnum

    # Fallback: try biblio
    biblio = doc.get("biblio", {})
    pub_ref = biblio.get("publication_reference", {})
    if pub_ref:
        j = pub_ref.get("jurisdiction", jurisdiction)
        d = pub_ref.get("doc_number", doc_number)
        k = pub_ref.get("kind", kind)
        if j and d:
            return f"{j}{d}{k}" if k else f"{j}{d}"

    return doc.get("lens_id", "")


def extract_date(doc, field):
    """Extract a date string from a Lens.org document."""
    val = doc.get(field)
    if val:
        return str(val)[:10]
    return None


def extract_parties(doc, party_type="inventors"):
    """Extract inventor or applicant names from biblio.parties."""
    biblio = doc.get("biblio", {})
    parties = biblio.get("parties", {})
    items = parties.get(party_type, [])

    names = []
    for item in items:
        if isinstance(item, str):
            names.append(item)
        elif isinstance(item, dict):
            extracted = item.get("extracted_name", {})
            if isinstance(extracted, dict):
                name = extracted.get("value", "")
            elif isinstance(extracted, str):
                name = extracted
            else:
                name = ""
            if name:
                names.append(name)
    return names


def extract_classifications(doc, cls_type="cpc"):
    """Extract CPC or IPC classification codes from biblio."""
    biblio = doc.get("biblio", {})

    # CPC: biblio.classifications_cpc.classifications[]
    # IPC: biblio.classifications_ipcr.classifications[]
    if cls_type == "cpc":
        cls_block = biblio.get("classifications_cpc", {})
    else:
        cls_block = biblio.get("classifications_ipcr", {})

    items = []
    if isinstance(cls_block, dict):
        items = cls_block.get("classifications", [])
    elif isinstance(cls_block, list):
        items = cls_block

    codes = []
    for item in items:
        if isinstance(item, str):
            codes.append(item)
        elif isinstance(item, dict):
            symbol = item.get("symbol", "")
            if symbol:
                codes.append(symbol)
    return codes


def classify_by_cpc(cpc_codes):
    """Classify chemistry from CPC codes using the priority map."""
    if not cpc_codes:
        return None
    for chemistry, prefixes in CPC_CHEMISTRY_MAP:
        for code in cpc_codes:
            code_clean = code.replace(" ", "")
            for prefix in prefixes:
                if code_clean.startswith(prefix):
                    return chemistry
    return None


def lens_to_project_format(doc, chemistry):
    """Convert a Lens.org patent document to project schema format."""
    patent_number = extract_patent_number(doc)
    biblio = doc.get("biblio", {})

    # Title from biblio.invention_title
    title = ""
    title_data = biblio.get("invention_title", [])
    if isinstance(title_data, list) and title_data:
        title = title_data[0].get("text", "") if isinstance(title_data[0], dict) else str(title_data[0])
    elif isinstance(title_data, str):
        title = title_data

    # Abstract
    abstract_data = doc.get("abstract", "")
    if isinstance(abstract_data, list) and abstract_data:
        abstract = abstract_data[0].get("text", "") if isinstance(abstract_data[0], dict) else str(abstract_data[0])
    elif isinstance(abstract_data, dict):
        abstract = abstract_data.get("text", str(abstract_data))
    else:
        abstract = str(abstract_data) if abstract_data else ""

    inventors = extract_parties(doc, "inventors")
    assignees = extract_parties(doc, "applicants")
    cpc_codes = extract_classifications(doc, "cpc")
    ipc_codes = extract_classifications(doc, "ipc")

    pub_date = extract_date(doc, "date_published")

    # Priority date from biblio.priority_claims
    priority_date = None
    priority_claims = biblio.get("priority_claims", {})
    if isinstance(priority_claims, dict):
        claims_list = priority_claims.get("claims", [])
        if claims_list and isinstance(claims_list, list):
            first_claim = claims_list[0]
            if isinstance(first_claim, dict):
                priority_date = str(first_claim.get("date", ""))[:10] or None

    # Filing date from biblio.application_reference
    filing_date = None
    app_ref = biblio.get("application_reference", {})
    if app_ref and isinstance(app_ref, dict):
        filing_date = str(app_ref.get("date", ""))[:10] if app_ref.get("date") else None
    if not filing_date:
        filing_date = priority_date or pub_date

    # Legal status
    legal = doc.get("legal_status", {})
    if isinstance(legal, dict):
        legal_status = legal.get("patent_status", "")
    elif isinstance(legal, str):
        legal_status = legal
    else:
        legal_status = ""

    # Family members
    families = doc.get("families", {})
    family_members = []
    if isinstance(families, dict):
        simple_family = families.get("simple_family", {})
        if isinstance(simple_family, dict):
            members = simple_family.get("members", [])
            for m in members[:20]:
                if isinstance(m, dict):
                    j = m.get("document_id", {}).get("jurisdiction", "") if isinstance(m.get("document_id"), dict) else ""
                    d = m.get("document_id", {}).get("doc_number", "") if isinstance(m.get("document_id"), dict) else ""
                    if j and d:
                        family_members.append(f"{j}{d}")
                elif isinstance(m, str):
                    family_members.append(m)

    # Citation counts from biblio.references_cited
    refs_cited = biblio.get("references_cited", {})
    citations = []
    if isinstance(refs_cited, dict):
        citations = refs_cited.get("citations", [])
    backward_count = len(citations) if isinstance(citations, list) else 0
    cited_patents = []
    if isinstance(citations, list):
        for c in citations[:50]:
            if isinstance(c, dict):
                patcit = c.get("patcit", {})
                if isinstance(patcit, dict):
                    doc_id = patcit.get("document_id", {})
                    if isinstance(doc_id, dict):
                        j = doc_id.get("jurisdiction", "")
                        d = doc_id.get("doc_number", "")
                        if j and d:
                            cited_patents.append(f"{j}{d}")

    # Forward citations from biblio.cited_by.patents (the search API DOES return this)
    cited_by = biblio.get("cited_by", {})
    forward_count = 0
    if isinstance(cited_by, dict):
        cited_by_patents = cited_by.get("patents", [])
        if isinstance(cited_by_patents, list):
            forward_count = len(cited_by_patents)

    # Build structured record
    def field_entry(value, confidence=0.90, evidence_src="Lens.org API"):
        if value is not None and value != "" and value != []:
            return {"value": value, "confidence": confidence, "evidence": [evidence_src]}
        return {"value": None, "confidence": 0.0, "evidence": ["Not available from Lens.org"]}

    structured = {
        "chemistry": {"value": chemistry, "confidence": 0.95 if chemistry != "other" else 0.3,
                       "evidence": ["CPC-based classification"]},
        "patent_number": field_entry(patent_number, 0.95),
        "title": field_entry(title, 0.95),
        "abstract": field_entry(abstract, 0.90),
        "inventors": field_entry("; ".join(inventors) if inventors else None, 0.90),
        "assignees": field_entry("; ".join(assignees) if assignees else None, 0.90),
        "filing_date": field_entry(filing_date, 0.90),
        "publication_date": field_entry(pub_date, 0.95),
        "grant_date": field_entry(None, 0.0),  # Lens doesn't reliably provide grant date
        "priority_date": field_entry(priority_date, 0.90),
        "cpc_classifications": field_entry("; ".join(cpc_codes) if cpc_codes else None, 0.95),
        "ipc_classifications": field_entry("; ".join(ipc_codes) if ipc_codes else None, 0.90),
        "forward_citations_count": field_entry(forward_count if forward_count > 0 else None, 0.85),
        "backward_citations_count": field_entry(backward_count if backward_count > 0 else None, 0.80),
        "cited_patents": field_entry("; ".join(cited_patents) if cited_patents else None, 0.80),
        "legal_status": field_entry(legal_status if legal_status else None, 0.85),
        "family_members": field_entry("; ".join(family_members) if family_members else None, 0.85),
        "claims_count": field_entry(None, 0.0),
        "independent_claims": field_entry(None, 0.0),
        "description_excerpt": field_entry(None, 0.0),
    }
    return structured


def compute_completeness(structured_record):
    """Compute completeness score for a patent record."""
    if not structured_record:
        return 0.0
    filled = sum(
        1 for f in SCHEMA_FIELDS
        if f in structured_record and structured_record[f].get("value") is not None
    )
    return filled / len(SCHEMA_FIELDS)


def safe_filename(patent_number):
    """Create a safe filename from a patent number."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(patent_number))


def load_existing_patents():
    """Load set of existing patent numbers from structured directory."""
    existing = set()
    if STRUCTURED_DIR.exists():
        for f in STRUCTURED_DIR.glob("*.json"):
            existing.add(f.stem)
    return existing


def load_checkpoint():
    """Load checkpoint for resume support."""
    if CHECKPOINT_FILE.exists():
        with open(CHECKPOINT_FILE) as f:
            return json.load(f)
    return {"fetched_chemistries": {}, "total_new": 0, "total_skipped": 0}


def save_checkpoint(checkpoint):
    """Save checkpoint for resume support."""
    ENRICHMENT_DIR.mkdir(parents=True, exist_ok=True)
    with open(CHECKPOINT_FILE, "w") as f:
        json.dump(checkpoint, f, indent=2)


def _process_docs(docs, chemistry, existing, new_patents):
    """Write structured files for a batch of Lens docs. Returns (new_count, skipped_count)."""
    new_count = 0
    skipped_count = 0
    for doc in docs:
        pnum = extract_patent_number(doc)
        safe_pnum = safe_filename(pnum)

        if safe_pnum in existing:
            skipped_count += 1
            continue

        # Classify using CPC codes from the document
        doc_cpc = extract_classifications(doc, "cpc")
        chem = classify_by_cpc(doc_cpc) or chemistry

        structured = lens_to_project_format(doc, chem)
        completeness = compute_completeness(structured)

        out_file = STRUCTURED_DIR / f"{safe_pnum}.json"
        with open(out_file, "w", encoding="utf-8") as f:
            json.dump(structured, f, indent=2, ensure_ascii=False)

        existing.add(safe_pnum)
        new_patents.append({
            "patent_number": pnum,
            "chemistry": chem,
            "completeness": completeness,
        })
        new_count += 1
    return new_count, skipped_count


def fetch_chemistry(chemistry, cpc_prefixes, token, date_from, date_to, limit, existing, dry_run=False):
    """Fetch patents for a single chemistry from Lens.org.

    Uses Lens's scroll/cursor pagination, which is required for any result set
    larger than 10,000 hits. The first call sends the full query plus
    `"scroll": "1m"` and Lens returns a `scroll_id`; subsequent calls re-POST
    with just `{"scroll_id": ..., "scroll": "1m"}` until the data array is empty
    or we hit `limit`.
    """
    new_patents = []
    skipped = 0
    SCROLL_TTL = "1m"

    for cpc_prefix in cpc_prefixes:
        batch_size = min(100, limit)
        total_for_prefix = 0

        # First call: opens the scroll cursor
        query = build_query(cpc_prefix, date_from, date_to, size=batch_size, scroll=SCROLL_TTL)

        if dry_run:
            print(f"    [DRY RUN] Would scroll-query: CPC={cpc_prefix}, size={batch_size}")
            continue

        result = lens_api_request(query, token)
        if not result:
            print(f"    Failed to open scroll for CPC {cpc_prefix}")
            continue

        total_available = result.get("total", 0)
        scroll_id = result.get("scroll_id")
        print(f"    CPC {cpc_prefix}: {total_available} total results available (scroll)")

        page = 0
        while True:
            docs = result.get("data", [])
            if not docs:
                break

            new_count, skipped_count = _process_docs(docs, chemistry, existing, new_patents)
            total_for_prefix += new_count
            skipped += skipped_count
            page += 1

            if page % 10 == 0:
                print(f"      page {page}: {total_for_prefix} new, {skipped} skipped so far")

            if total_for_prefix >= limit:
                break
            if not scroll_id:
                break

            time.sleep(1.2)  # rate limit

            result = lens_api_request(build_scroll_query(scroll_id, SCROLL_TTL), token)
            if not result:
                print(f"    Scroll continuation failed for CPC {cpc_prefix} after page {page}")
                break
            # scroll_id may rotate
            scroll_id = result.get("scroll_id", scroll_id)

    return new_patents, skipped


def write_lens_enrichment_jsonl(new_patents_data, output_path):
    """Write Lens.org results as JSONL for the enrichment pipeline."""
    with open(output_path, "a", encoding="utf-8") as f:
        for patent in new_patents_data:
            f.write(json.dumps(patent, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser(
        description="Fetch battery patents from Lens.org API",
        epilog="Set LENS_API_TOKEN env var (free at lens.org/lens/user/subscriptions)",
    )
    parser.add_argument(
        "--chemistries", nargs="+", default=["all"],
        help="Chemistries to fetch (names or 'all'). Default: all",
    )
    parser.add_argument("--date-from", default="2025-01-01", help="Start date (YYYY-MM-DD)")
    parser.add_argument("--date-to", default=None, help="End date (YYYY-MM-DD). Default: today")
    parser.add_argument("--limit", type=int, default=500, help="Max patents per chemistry CPC prefix")
    parser.add_argument("--resume", action="store_true", help="Resume from checkpoint")
    parser.add_argument("--dry-run", action="store_true", help="Show queries without executing")
    parser.add_argument("--consolidate", action="store_true", help="Reconsolidate after fetch")
    args = parser.parse_args()

    token = "DRY_RUN" if args.dry_run else get_api_token()

    # Ensure directories exist
    for d in [STRUCTURED_DIR, CONSOLIDATED_DIR, ENRICHMENT_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    # Determine which chemistries to fetch
    all_chemistry_names = [chem for chem, _ in CPC_CHEMISTRY_MAP]
    if "all" in args.chemistries:
        target_chemistries = CPC_CHEMISTRY_MAP
    else:
        target_chemistries = [
            (chem, prefixes) for chem, prefixes in CPC_CHEMISTRY_MAP
            if chem in args.chemistries
        ]
        if not target_chemistries:
            print(f"Error: No matching chemistries. Available: {', '.join(all_chemistry_names)}")
            sys.exit(1)

    # Load existing patents for deduplication
    existing = load_existing_patents()
    print(f"Existing patents in structured/: {len(existing)}")

    # Load checkpoint for resume
    checkpoint = load_checkpoint() if args.resume else {"fetched_chemistries": {}, "total_new": 0, "total_skipped": 0}

    total_new = checkpoint.get("total_new", 0)
    total_skipped = checkpoint.get("total_skipped", 0)

    print(f"\nFetching patents from Lens.org")
    print(f"  Date range: {args.date_from} to {args.date_to or 'today'}")
    print(f"  Chemistries: {len(target_chemistries)}")
    print(f"  Limit per CPC prefix: {args.limit}")
    print(f"{'=' * 60}")

    for chemistry, cpc_prefixes in target_chemistries:
        # Skip if already fetched in a previous run
        if args.resume and chemistry in checkpoint.get("fetched_chemistries", {}):
            prev = checkpoint["fetched_chemistries"][chemistry]
            print(f"\n  Skipping {chemistry} (already fetched {prev['new']} patents)")
            continue

        print(f"\n  Fetching: {chemistry} (CPC: {', '.join(cpc_prefixes)})")

        new_patents, skipped = fetch_chemistry(
            chemistry, cpc_prefixes, token,
            args.date_from, args.date_to, args.limit,
            existing, args.dry_run,
        )

        total_new += len(new_patents)
        total_skipped += skipped

        # Update checkpoint
        checkpoint["fetched_chemistries"][chemistry] = {
            "new": len(new_patents),
            "skipped": skipped,
            "timestamp": datetime.now().isoformat(),
        }
        checkpoint["total_new"] = total_new
        checkpoint["total_skipped"] = total_skipped

        if not args.dry_run:
            save_checkpoint(checkpoint)

        print(f"    New: {len(new_patents)}, Skipped (existing): {skipped}")

        if new_patents:
            completeness_scores = [p["completeness"] for p in new_patents]
            avg_comp = sum(completeness_scores) / len(completeness_scores)
            print(f"    Avg completeness: {avg_comp:.0%}")

    # Summary
    print(f"\n{'=' * 60}")
    print(f"Lens.org Fetch Complete")
    print(f"  Total new patents:   {total_new}")
    print(f"  Total skipped:       {total_skipped}")
    print(f"  Checkpoint saved:    {CHECKPOINT_FILE}")

    if args.dry_run:
        print("\n  [DRY RUN] No files were written.")
        return

    # Optionally reconsolidate
    if args.consolidate and total_new > 0:
        print(f"\nReconsolidating {len(existing)} patents...")
        reconsolidate()

    print("\nDone! Next steps:")
    print("  1. Run enrichment:  python3 scripts/enrich_patents.py")
    print("  2. Run surprises:   python3 scripts/detect_surprises.py")


def reconsolidate():
    """Reconsolidate all structured patent files (lightweight version)."""
    all_patents = []
    for f in sorted(STRUCTURED_DIR.glob("*.json")):
        try:
            with open(f) as fh:
                data = json.load(fh)
            all_patents.append(data)
        except (json.JSONDecodeError, FileNotFoundError):
            continue

    if not all_patents:
        print("  No structured files found.")
        return

    # Write CSV
    csv_out = CONSOLIDATED_DIR / "all_patents.csv"
    fieldnames = ["chemistry"] + SCHEMA_FIELDS + ["completeness_score"]
    with open(csv_out, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for patent in all_patents:
            row = {}
            for field in ["chemistry"] + SCHEMA_FIELDS:
                entry = patent.get(field, {})
                val = entry.get("value", "") if isinstance(entry, dict) else entry
                if isinstance(val, list):
                    val = "; ".join(str(v) for v in val)
                row[field] = val
            row["completeness_score"] = compute_completeness(patent)
            writer.writerow(row)

    # Write JSON
    json_out = CONSOLIDATED_DIR / "all_patents.json"
    with open(json_out, "w", encoding="utf-8") as f:
        json.dump(all_patents, f, indent=2, ensure_ascii=False)

    print(f"  Consolidated {len(all_patents)} patents to {csv_out}")


if __name__ == "__main__":
    main()
