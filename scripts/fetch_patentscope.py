#!/usr/bin/env python3
"""Fetch international patent data from WIPO PATENTSCOPE.

Uses the PATENTSCOPE search interface to find PCT/international equivalents
of battery patents and extract family data, IPC codes, and international
filing information not available from USPTO PatentsView.

Two modes:
  1. Search mode: Query PATENTSCOPE Advanced Search by CPC code for each
     battery chemistry, scrape detail pages via Firecrawl for rich metadata.
  2. Lookup mode: Look up specific patent numbers on PATENTSCOPE detail pages.

PATENTSCOPE field codes (for Advanced Search):
  FP  = Front Page (title, abstract, names, numbers)
  EN_TI = English Title
  EN_AB = English Abstract
  IC  = IPC classification
  CPC = CPC classification
  IN  = Inventor name
  AN  = Applicant name
  DP  = Publication date
  AD  = Application date
  ID  = Publication number
  EN_ALLTXT = English full text (title + abstract + description + claims)

Usage:
    # Search by chemistry CPC codes (uses Firecrawl)
    python3 scripts/fetch_patentscope.py --search --limit 50

    # Look up specific patents by number
    python3 scripts/fetch_patentscope.py --lookup-file patent_data/enrichment/classified_ids.txt --limit 100

    # Dry run: preview search queries without fetching
    python3 scripts/fetch_patentscope.py --search --dry-run

Output: patent_data/enrichment/patentscope_enrichment.jsonl
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PATENT_DATA = PROJECT_ROOT / "patent_data"
ENRICHMENT_DIR = PATENT_DATA / "enrichment"
OUTPUT_FILE = ENRICHMENT_DIR / "patentscope_enrichment.jsonl"
CHECKPOINT_FILE = ENRICHMENT_DIR / "patentscope_checkpoint.json"
FIRECRAWL_DIR = PROJECT_ROOT / ".firecrawl"
SCHEMA_FILE = PROJECT_ROOT / "skills" / "patent-researcher" / "references" / "patent_schema.json"

# PATENTSCOPE URLs
PATENTSCOPE_SEARCH_URL = "https://patentscope.wipo.int/search/en/result.jsf"
PATENTSCOPE_DETAIL_URL = "https://patentscope.wipo.int/search/en/detail.jsf"

# CPC-based search queries for each battery chemistry
# Uses PATENTSCOPE Advanced Search syntax
CHEMISTRY_SEARCHES = {
    "li-ion": {
        "query": 'CPC:(H01M10/052) AND EN_TI:(battery OR cell)',
        "description": "Lithium-ion batteries (CPC H01M10/052)",
    },
    "solid-state": {
        "query": 'CPC:(H01M10/0562 OR H01M10/0563 OR H01M10/0565) AND EN_TI:(battery OR electrolyte)',
        "description": "Solid-state batteries (CPC H01M10/056x)",
    },
    "sodium-ion": {
        "query": 'CPC:(H01M10/39) AND EN_TI:(battery OR cell OR sodium)',
        "description": "Sodium-ion batteries (CPC H01M10/39)",
    },
    "lithium-sulfur": {
        "query": 'CPC:(H01M10/054 OR H01M4/58) AND EN_TI:(battery OR sulfur OR lithium)',
        "description": "Lithium-sulfur batteries (CPC H01M10/054, H01M4/58)",
    },
    "lithium-air": {
        "query": 'CPC:(H01M12/06) AND EN_TI:(battery OR lithium OR air)',
        "description": "Lithium-air batteries (CPC H01M12/06)",
    },
    "flow-battery": {
        "query": 'CPC:(H01M8/18) AND EN_TI:(battery OR flow OR redox)',
        "description": "Flow batteries (CPC H01M8/18)",
    },
    "lead-acid": {
        "query": 'CPC:(H01M10/06) AND EN_TI:(battery OR lead OR acid)',
        "description": "Lead-acid batteries (CPC H01M10/06)",
    },
}


def run_firecrawl(args, output_file=None, timeout=300):
    """Run a firecrawl CLI command and return the result."""
    cmd = ["firecrawl"] + args
    if output_file:
        cmd.extend(["-o", str(output_file)])

    print(f"    Running: {' '.join(cmd[:6])}...")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if result.returncode != 0:
            print(f"    Warning: firecrawl returned code {result.returncode}")
            if result.stderr:
                print(f"    stderr: {result.stderr[:200]}")
        return result
    except subprocess.TimeoutExpired:
        print(f"    Timeout after {timeout}s")
        return None
    except FileNotFoundError:
        print("    Error: firecrawl CLI not found. Install with: pip install firecrawl")
        return None


def parse_firecrawl_output(filepath):
    """Parse firecrawl agent output, handling header lines before JSON."""
    if not filepath.exists():
        return None
    with open(filepath) as f:
        content = f.read()

    # Try direct JSON parse
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    # Find first '{' and try to parse
    idx = content.find("{")
    if idx >= 0:
        try:
            return json.loads(content[idx:])
        except json.JSONDecodeError:
            pass

    # Balanced brace matching
    depth = 0
    start = content.find("{")
    if start < 0:
        return None
    for i in range(start, len(content)):
        if content[i] == "{":
            depth += 1
        elif content[i] == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(content[start:i + 1])
                except json.JSONDecodeError:
                    pass
    return None


def build_patentscope_detail_url(patent_id: str) -> str:
    """Build a PATENTSCOPE detail page URL for a patent number.

    PATENTSCOPE uses docId parameter which can be various formats:
    - WO numbers: WO2020123456
    - US patents: US10000038 (without kind code)
    - EP patents: EP4008029
    """
    # Strip kind code for PATENTSCOPE lookup
    clean_id = re.sub(r'[A-Z]\d*$', '', patent_id)
    return f"{PATENTSCOPE_DETAIL_URL}?docId={clean_id}"


def build_search_url(query: str, office: str = "", sort: str = "Pub Date Desc",
                     limit: int = 200) -> str:
    """Build a PATENTSCOPE search results URL."""
    import urllib.parse
    params = {
        "query": query,
        "office": office,
        "sortOption": sort,
        "resultLimit": str(limit),
    }
    return f"{PATENTSCOPE_SEARCH_URL}?{urllib.parse.urlencode(params)}"


def extract_from_patentscope_page(patent_id: str, url: str) -> dict | None:
    """Extract patent metadata from a PATENTSCOPE detail page using Firecrawl."""
    out_file = FIRECRAWL_DIR / f"patentscope-{patent_id}.json"

    # Skip if already fetched
    if out_file.exists():
        data = parse_firecrawl_output(out_file)
        if data:
            return data

    prompt = (
        "Extract all patent metadata from this PATENTSCOPE/WIPO patent page. "
        "Include: publication number, title, abstract, all inventors, applicants/assignees, "
        "international filing date, publication date, priority date, "
        "IPC and CPC classifications, family member patent numbers, "
        "national phase entries, and the application number. "
        "Return structured JSON."
    )

    result = run_firecrawl(
        ["agent", prompt, "--urls", url,
         "--schema-file", str(SCHEMA_FILE),
         "--wait", "--pretty"],
        output_file=out_file,
        timeout=600,
    )

    if out_file.exists():
        data = parse_firecrawl_output(out_file)
        if data:
            return data
        print(f"    No JSON found in output for {patent_id}")
    return None


def flatten_patentscope_record(raw: dict, patent_id: str) -> dict:
    """Flatten a PATENTSCOPE extraction result into enrichment format."""
    # Handle nested structures
    data = raw
    if isinstance(raw, dict):
        if "data" in raw:
            data = raw["data"]
        if "result" in raw:
            data = raw["result"]
        if isinstance(data, list) and len(data) > 0:
            data = data[0]

    record = {
        "patent_id": patent_id,
        "source": "patentscope",
    }

    # Map fields from extraction
    field_map = {
        "patent_number": "patent_number",
        "title": "title",
        "abstract": "abstract",
        "filing_date": "filing_date",
        "publication_date": "publication_date",
        "grant_date": "grant_date",
        "priority_date": "priority_date",
        "legal_status": "legal_status",
        "claims_count": "claims_count",
        "description_excerpt": "description_excerpt",
    }

    for src_key, dst_key in field_map.items():
        val = data.get(src_key)
        if val is not None and val != "" and val != []:
            record[dst_key] = val

    # List fields
    for list_field in ["inventors", "assignees", "cpc_classifications",
                       "ipc_classifications", "family_members",
                       "cited_patents", "independent_claims"]:
        val = data.get(list_field)
        if val and isinstance(val, list):
            record[list_field] = val
        elif val and isinstance(val, str):
            record[list_field] = [v.strip() for v in val.split(";") if v.strip()]

    # Citation counts
    for count_field in ["forward_citations_count", "backward_citations_count"]:
        val = data.get(count_field)
        if val is not None:
            try:
                record[count_field] = int(val)
            except (ValueError, TypeError):
                pass

    return record


def load_checkpoint() -> dict:
    if CHECKPOINT_FILE.exists():
        with open(CHECKPOINT_FILE) as f:
            return json.load(f)
    return {"fetched": [], "failed": [], "search_done": []}


def save_checkpoint(checkpoint: dict):
    with open(CHECKPOINT_FILE, "w") as f:
        json.dump(checkpoint, f, indent=2)


def search_mode(chemistries: list[str], limit_per_chem: int, dry_run: bool):
    """Search PATENTSCOPE by CPC codes and scrape detail pages."""
    checkpoint = load_checkpoint()

    for chem in chemistries:
        if chem not in CHEMISTRY_SEARCHES:
            print(f"Skipping unknown chemistry: {chem}")
            continue

        config = CHEMISTRY_SEARCHES[chem]
        query = config["query"]
        search_url = build_search_url(query, limit=min(limit_per_chem, 200))

        print(f"\n{'='*60}")
        print(f"{config['description']}")
        print(f"Query: {query}")
        print(f"URL: {search_url}")
        print(f"{'='*60}")

        if dry_run:
            print("  (dry run — skipping)")
            continue

        if chem in checkpoint.get("search_done", []):
            print("  Already searched (use fresh run to repeat)")
            continue

        # Use Firecrawl to search and find patent URLs from PATENTSCOPE
        search_out = FIRECRAWL_DIR / f"patentscope-search-{chem}.json"
        run_firecrawl(
            ["search", f"site:patentscope.wipo.int {config['description']}",
             "--scrape", "--limit", str(min(limit_per_chem, 20)), "--json"],
            output_file=search_out,
        )

        # Extract PATENTSCOPE URLs from results
        patent_urls = []
        if search_out.exists():
            try:
                with open(search_out) as f:
                    data = json.load(f)
                web_results = []
                if isinstance(data, dict):
                    if "data" in data and "web" in data["data"]:
                        web_results = data["data"]["web"]
                    elif "data" in data and isinstance(data["data"], list):
                        web_results = data["data"]
                    elif "results" in data:
                        web_results = data["results"]
                for item in web_results:
                    url = item.get("url", "")
                    if "patentscope.wipo.int" in url and "detail" in url:
                        # Extract doc ID from URL
                        m = re.search(r'docId=([A-Z0-9]+)', url)
                        if m:
                            patent_urls.append({"id": m.group(1), "url": url, "chemistry": chem})
            except (json.JSONDecodeError, FileNotFoundError):
                pass

        print(f"  Found {len(patent_urls)} PATENTSCOPE detail URLs for {chem}")

        # Scrape each detail page
        out_fh = open(OUTPUT_FILE, "a", encoding="utf-8")
        for i, info in enumerate(patent_urls[:limit_per_chem]):
            pid = info["id"]
            if pid in checkpoint.get("fetched", []):
                continue

            print(f"  [{i+1}/{len(patent_urls)}] Extracting: {pid}")
            raw = extract_from_patentscope_page(pid, info["url"])

            if raw:
                record = flatten_patentscope_record(raw, pid)
                record["chemistry"] = chem
                out_fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                checkpoint.setdefault("fetched", []).append(pid)
            else:
                checkpoint.setdefault("failed", []).append(pid)

            save_checkpoint(checkpoint)
            time.sleep(2)  # Be respectful to PATENTSCOPE

        out_fh.close()
        checkpoint.setdefault("search_done", []).append(chem)
        save_checkpoint(checkpoint)


def lookup_mode(ids_file: str, limit: int, dry_run: bool):
    """Look up specific patent numbers on PATENTSCOPE."""
    ids_path = Path(ids_file)
    if not ids_path.exists():
        print(f"Error: File not found: {ids_path}", file=sys.stderr)
        sys.exit(1)

    patent_ids = [line.strip() for line in ids_path.read_text().splitlines() if line.strip()]
    print(f"Loaded {len(patent_ids)} patent IDs from {ids_path}")

    if limit and limit < len(patent_ids):
        patent_ids = patent_ids[:limit]
        print(f"Limited to first {limit}")

    if dry_run:
        print("\nDry run — sample URLs:")
        for pid in patent_ids[:5]:
            url = build_patentscope_detail_url(pid)
            print(f"  {pid} -> {url}")
        return

    checkpoint = load_checkpoint()
    out_fh = open(OUTPUT_FILE, "a", encoding="utf-8")

    for i, pid in enumerate(patent_ids):
        if pid in checkpoint.get("fetched", []):
            continue

        url = build_patentscope_detail_url(pid)
        print(f"[{i+1}/{len(patent_ids)}] Looking up: {pid}")
        print(f"  URL: {url}")

        raw = extract_from_patentscope_page(pid, url)

        if raw:
            record = flatten_patentscope_record(raw, pid)
            out_fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            checkpoint.setdefault("fetched", []).append(pid)
            print(f"  OK — got {len(record)} fields")
        else:
            checkpoint.setdefault("failed", []).append(pid)
            print(f"  Failed")

        save_checkpoint(checkpoint)
        time.sleep(2)

    out_fh.close()

    print(f"\nLookup complete!")
    print(f"  Fetched: {len(checkpoint.get('fetched', []))}")
    print(f"  Failed: {len(checkpoint.get('failed', []))}")
    print(f"  Output: {OUTPUT_FILE}")


def main():
    parser = argparse.ArgumentParser(
        description="Fetch international patent data from WIPO PATENTSCOPE"
    )
    parser.add_argument("--search", action="store_true",
                        help="Search PATENTSCOPE by CPC codes for each battery chemistry")
    parser.add_argument("--lookup-file", type=str, default="",
                        help="File with patent IDs to look up on PATENTSCOPE")
    parser.add_argument("--chemistries", nargs="+",
                        default=list(CHEMISTRY_SEARCHES.keys()),
                        help="Chemistries to search (default: all)")
    parser.add_argument("--limit", type=int, default=50,
                        help="Max patents per chemistry (search) or total (lookup)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview queries without fetching")
    args = parser.parse_args()

    ENRICHMENT_DIR.mkdir(parents=True, exist_ok=True)
    FIRECRAWL_DIR.mkdir(parents=True, exist_ok=True)

    if not args.search and not args.lookup_file:
        print("Specify --search or --lookup-file. Use --help for details.")
        sys.exit(1)

    if args.search:
        search_mode(args.chemistries, args.limit, args.dry_run)

    if args.lookup_file:
        lookup_mode(args.lookup_file, args.limit, args.dry_run)


if __name__ == "__main__":
    main()
