#!/usr/bin/env python3
"""
Patent scraping pipeline using Firecrawl CLI.

Usage:
    # Full pipeline: search + extract for all chemistries
    python3 scripts/scrape_patents.py --chemistries li-ion solid-state sodium-ion lithium-sulfur --limit 10

    # Single chemistry
    python3 scripts/scrape_patents.py --chemistries solid-state --limit 5

    # Consolidate existing raw data only
    python3 scripts/scrape_patents.py --consolidate-only

    # Resume from progress file
    python3 scripts/scrape_patents.py --resume
"""

import argparse
import json
import csv
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime

# Project paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
PATENT_DATA = PROJECT_ROOT / "patent_data"
RAW_DIR = PATENT_DATA / "raw"
STRUCTURED_DIR = PATENT_DATA / "structured"
CONSOLIDATED_DIR = PATENT_DATA / "consolidated"
QUALITY_DIR = PATENT_DATA / "quality_reports"
FIRECRAWL_DIR = PROJECT_ROOT / ".firecrawl"
SCHEMA_FILE = PROJECT_ROOT / "skills" / "patent-researcher" / "references" / "patent_schema.json"
PROGRESS_FILE = PATENT_DATA / "scrape_progress.json"

# Chemistry search configurations
CHEMISTRY_QUERIES = {
    "li-ion": {
        "queries": [
            "site:patents.google.com lithium ion battery cathode high energy density",
            "site:patents.google.com lithium-ion battery electrode material",
        ],
        "cpc": "H01M 10/052",
    },
    "solid-state": {
        "queries": [
            "site:patents.google.com solid state battery electrolyte",
            "site:patents.google.com solid electrolyte lithium battery",
        ],
        "cpc": "H01M 10/0562",
    },
    "sodium-ion": {
        "queries": [
            "site:patents.google.com sodium ion battery cathode",
            "site:patents.google.com Na-ion battery electrode",
        ],
        "cpc": "H01M 10/39",
    },
    "lithium-sulfur": {
        "queries": [
            "site:patents.google.com lithium sulfur battery cathode",
            "site:patents.google.com Li-S battery sulfur electrode",
        ],
        "cpc": "H01M 4/58",
    },
}

# All schema fields for completeness scoring
SCHEMA_FIELDS = [
    "patent_number", "title", "abstract", "inventors", "assignees",
    "filing_date", "publication_date", "grant_date", "priority_date",
    "cpc_classifications", "ipc_classifications",
    "forward_citations_count", "backward_citations_count", "cited_patents",
    "legal_status", "family_members", "claims_count", "independent_claims",
    "description_excerpt",
]

REQUIRED_FIELDS = ["patent_number", "title", "abstract", "inventors", "assignees", "filing_date"]


def run_firecrawl(args, output_file=None, timeout=300):
    """Run a firecrawl CLI command and return the result."""
    cmd = ["firecrawl"] + args
    if output_file:
        cmd.extend(["-o", str(output_file)])

    print(f"  Running: {' '.join(cmd[:6])}...")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if result.returncode != 0:
            print(f"  Warning: firecrawl returned code {result.returncode}")
            if result.stderr:
                print(f"  stderr: {result.stderr[:200]}")
        return result
    except subprocess.TimeoutExpired:
        print(f"  Timeout after {timeout}s")
        return None


def extract_patent_urls(search_result_file):
    """Extract Google Patents URLs from a firecrawl search result."""
    urls = []
    try:
        with open(search_result_file) as f:
            data = json.load(f)

        # Handle different result structures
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
            if "patents.google.com/patent/" in url:
                urls.append(url)
    except (json.JSONDecodeError, FileNotFoundError) as e:
        print(f"  Error reading {search_result_file}: {e}")
    return urls


def extract_patent_id(url):
    """Extract patent ID from a Google Patents URL."""
    match = re.search(r"patents\.google\.com/patent/([A-Z0-9]+)", url)
    return match.group(1) if match else None


def search_patents(chemistry, limit_per_query=5):
    """Search for patent URLs for a given chemistry."""
    config = CHEMISTRY_QUERIES[chemistry]
    all_urls = []
    seen_ids = set()

    for i, query in enumerate(config["queries"]):
        out_file = FIRECRAWL_DIR / f"search-{chemistry}-{i}.json"
        run_firecrawl(
            ["search", query, "--scrape", "--limit", str(limit_per_query), "--json"],
            output_file=out_file,
        )

        if out_file.exists():
            urls = extract_patent_urls(out_file)
            for url in urls:
                pid = extract_patent_id(url)
                if pid and pid not in seen_ids:
                    seen_ids.add(pid)
                    all_urls.append({"url": url, "patent_id": pid, "chemistry": chemistry})

    print(f"  Found {len(all_urls)} unique patents for {chemistry}")
    return all_urls


def extract_patent_metadata(patent_info):
    """Extract metadata for a single patent using firecrawl agent."""
    patent_id = patent_info["patent_id"]
    url = patent_info["url"]
    raw_file = RAW_DIR / f"{patent_id}.json"

    # Skip if already extracted
    if raw_file.exists():
        print(f"  Skipping {patent_id} (already extracted)")
        with open(raw_file) as f:
            return json.load(f)

    prompt = (
        "Extract all patent metadata from this Google Patents page. "
        "Include patent number, title, abstract, all inventors, assignees, "
        "filing date, publication date, grant date, priority date, "
        "CPC and IPC classifications, citation counts, legal status, "
        "claims count, and independent claims text."
    )

    out_file = FIRECRAWL_DIR / f"patent-{patent_id}.json"
    result = run_firecrawl(
        ["agent", prompt, "--urls", url,
         "--schema-file", str(SCHEMA_FILE),
         "--wait", "--pretty"],
        output_file=out_file,
        timeout=600,
    )

    if out_file.exists():
        try:
            data = _parse_firecrawl_agent_output(out_file)
            if data:
                # Save to raw directory
                with open(raw_file, "w") as f:
                    json.dump(data, f, indent=2)
                return data
            else:
                print(f"  No JSON found in output for {patent_id}")
        except Exception as e:
            print(f"  Failed to parse output for {patent_id}: {e}")
    return None


def _parse_firecrawl_agent_output(filepath):
    """Parse firecrawl agent output which has header lines before JSON."""
    with open(filepath) as f:
        content = f.read()

    # Try direct JSON parse first
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    # Find the first '{' and parse from there
    idx = content.find("{")
    if idx >= 0:
        try:
            return json.loads(content[idx:])
        except json.JSONDecodeError:
            pass

    # Try to find JSON between braces (handle trailing text)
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
                    return json.loads(content[start:i+1])
                except json.JSONDecodeError:
                    pass
    return None


def to_project_format(raw_data, chemistry):
    """Convert raw firecrawl output to project's {value, confidence, evidence} format."""
    if not raw_data:
        return None

    # Handle nested result structures from firecrawl agent
    patent_data = raw_data
    if isinstance(raw_data, dict):
        if "data" in raw_data:
            patent_data = raw_data["data"]
        if "result" in raw_data:
            patent_data = raw_data["result"]
        # Sometimes it's nested in a list
        if isinstance(patent_data, list) and len(patent_data) > 0:
            patent_data = patent_data[0]

    structured = {"chemistry": {"value": chemistry, "confidence": 1.0, "evidence": ["assigned"]}}

    for field in SCHEMA_FIELDS:
        value = patent_data.get(field)
        if value is not None and value != "" and value != []:
            confidence = 0.95 if field in REQUIRED_FIELDS else 0.85
            evidence = [f"Extracted from Google Patents page"]
            structured[field] = {
                "value": value,
                "confidence": confidence,
                "evidence": evidence,
            }
        else:
            structured[field] = {
                "value": None,
                "confidence": 0.0,
                "evidence": ["Not found on page"],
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


def validate_record(structured_record):
    """Validate a structured patent record, return list of issues."""
    issues = []
    if not structured_record:
        return ["Record is None"]

    # Check required fields
    for field in REQUIRED_FIELDS:
        if field not in structured_record or structured_record[field].get("value") is None:
            issues.append(f"Missing required field: {field}")

    # Validate date formats
    date_fields = ["filing_date", "publication_date", "grant_date", "priority_date"]
    for field in date_fields:
        val = structured_record.get(field, {}).get("value")
        if val:
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(val)):
                issues.append(f"Invalid date format for {field}: {val}")

    # Validate patent number format
    pnum = structured_record.get("patent_number", {}).get("value")
    if pnum and not re.match(r"^[A-Z]{2}\d+", str(pnum)):
        issues.append(f"Unusual patent number format: {pnum}")

    return issues


def consolidate(structured_dir, output_dir):
    """Consolidate all structured patent files into a single JSON and CSV."""
    all_patents = []
    files = list(Path(structured_dir).glob("*.json"))

    for f in files:
        try:
            with open(f) as fh:
                data = json.load(fh)
            all_patents.append(data)
        except (json.JSONDecodeError, FileNotFoundError):
            continue

    if not all_patents:
        print("No structured patent files found to consolidate.")
        return

    # Write consolidated JSON
    json_out = Path(output_dir) / "all_patents.json"
    with open(json_out, "w") as f:
        json.dump(all_patents, f, indent=2)
    print(f"Consolidated {len(all_patents)} patents to {json_out}")

    # Write CSV
    csv_out = Path(output_dir) / "all_patents.csv"
    fieldnames = ["chemistry"] + SCHEMA_FIELDS + ["completeness_score"]
    with open(csv_out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for patent in all_patents:
            row = {}
            for field in ["chemistry"] + SCHEMA_FIELDS:
                entry = patent.get(field, {})
                val = entry.get("value", "")
                if isinstance(val, list):
                    val = "; ".join(str(v) for v in val)
                row[field] = val
            row["completeness_score"] = compute_completeness(patent)
            writer.writerow(row)
    print(f"Wrote CSV to {csv_out}")


def generate_quality_report(structured_dir, output_dir):
    """Generate a quality report for all extracted patents."""
    files = list(Path(structured_dir).glob("*.json"))
    report = {
        "timestamp": datetime.now().isoformat(),
        "total_patents": len(files),
        "by_chemistry": {},
        "completeness_scores": [],
        "validation_issues": [],
        "field_coverage": {f: 0 for f in SCHEMA_FIELDS},
    }

    for f in files:
        try:
            with open(f) as fh:
                data = json.load(fh)
        except (json.JSONDecodeError, FileNotFoundError):
            continue

        chemistry = data.get("chemistry", {}).get("value", "unknown")
        report["by_chemistry"].setdefault(chemistry, 0)
        report["by_chemistry"][chemistry] += 1

        score = compute_completeness(data)
        report["completeness_scores"].append(score)

        issues = validate_record(data)
        if issues:
            pid = data.get("patent_number", {}).get("value", f.stem)
            report["validation_issues"].append({"patent": pid, "issues": issues})

        for field in SCHEMA_FIELDS:
            if field in data and data[field].get("value") is not None:
                report["field_coverage"][field] += 1

    # Compute summary stats
    scores = report["completeness_scores"]
    if scores:
        report["avg_completeness"] = sum(scores) / len(scores)
        report["min_completeness"] = min(scores)
        report["max_completeness"] = max(scores)
        report["patents_above_70pct"] = sum(1 for s in scores if s >= 0.7)
    else:
        report["avg_completeness"] = 0

    # Convert field coverage to percentages
    total = report["total_patents"] or 1
    report["field_coverage_pct"] = {
        f: round(c / total * 100, 1) for f, c in report["field_coverage"].items()
    }

    out_file = Path(output_dir) / "quality_report.json"
    with open(out_file, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nQuality Report: {out_file}")
    print(f"  Total patents: {report['total_patents']}")
    print(f"  Avg completeness: {report.get('avg_completeness', 0):.1%}")
    print(f"  Patents >= 70% complete: {report.get('patents_above_70pct', 0)}")
    print(f"  Validation issues: {len(report['validation_issues'])}")

    return report


def save_progress(progress):
    """Save progress to file for resumability."""
    with open(PROGRESS_FILE, "w") as f:
        json.dump(progress, f, indent=2)


def load_progress():
    """Load progress from file."""
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE) as f:
            return json.load(f)
    return {"searched": [], "extracted": [], "failed": []}


def main():
    parser = argparse.ArgumentParser(description="Patent scraping pipeline using Firecrawl")
    parser.add_argument(
        "--chemistries", nargs="+",
        choices=list(CHEMISTRY_QUERIES.keys()),
        default=["li-ion", "solid-state", "sodium-ion", "lithium-sulfur"],
        help="Battery chemistries to search",
    )
    parser.add_argument("--limit", type=int, default=10, help="Patents per chemistry (approx)")
    parser.add_argument("--consolidate-only", action="store_true", help="Only consolidate existing data")
    parser.add_argument("--resume", action="store_true", help="Resume from progress file")
    parser.add_argument("--quality-report-only", action="store_true", help="Only generate quality report")
    parser.add_argument(
        "--patent-ids-file", type=str, default="",
        help="File with patent IDs (one per line) to scrape directly from Google Patents",
    )
    args = parser.parse_args()

    # Ensure directories exist
    for d in [RAW_DIR, STRUCTURED_DIR, CONSOLIDATED_DIR, QUALITY_DIR, FIRECRAWL_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    if args.consolidate_only:
        consolidate(STRUCTURED_DIR, CONSOLIDATED_DIR)
        generate_quality_report(STRUCTURED_DIR, QUALITY_DIR)
        return

    if args.quality_report_only:
        generate_quality_report(STRUCTURED_DIR, QUALITY_DIR)
        return

    # --- Direct patent-IDs-file mode (Phase 3: deep scrape classified patents) ---
    if args.patent_ids_file:
        ids_path = Path(args.patent_ids_file)
        if not ids_path.exists():
            print(f"Error: Patent IDs file not found: {ids_path}", file=sys.stderr)
            sys.exit(1)

        patent_ids = [line.strip() for line in ids_path.read_text().splitlines() if line.strip()]
        print(f"Loaded {len(patent_ids)} patent IDs from {ids_path}")

        if args.limit and args.limit < len(patent_ids):
            patent_ids = patent_ids[:args.limit]
            print(f"Limited to first {args.limit} patents")

        progress = load_progress() if args.resume else {"searched": [], "extracted": [], "failed": []}

        for i, pid in enumerate(patent_ids):
            if pid in progress["extracted"] and args.resume:
                continue

            # Construct Google Patents URL
            url = f"https://patents.google.com/patent/{pid}"
            patent_info = {"patent_id": pid, "url": url, "chemistry": "unknown"}

            print(f"\n[{i+1}/{len(patent_ids)}] Extracting: {pid}")
            raw_data = extract_patent_metadata(patent_info)

            if raw_data:
                structured = to_project_format(raw_data, "unknown")
                out_file = STRUCTURED_DIR / f"{pid}.json"
                with open(out_file, "w") as f:
                    json.dump(structured, f, indent=2)

                score = compute_completeness(structured)
                print(f"  Completeness: {score:.0%}")
                progress["extracted"].append(pid)
            else:
                print(f"  Failed to extract {pid}")
                progress["failed"].append(pid)

            save_progress(progress)
            time.sleep(1)

        # Consolidate and report
        consolidate(STRUCTURED_DIR, CONSOLIDATED_DIR)
        generate_quality_report(STRUCTURED_DIR, QUALITY_DIR)

        print(f"\nDirect scrape complete!")
        print(f"  Extracted: {len(progress['extracted'])}")
        print(f"  Failed: {len(progress['failed'])}")
        return

    # Load or initialize progress
    progress = load_progress() if args.resume else {"searched": [], "extracted": [], "failed": []}

    # Step 1: Search for patent URLs
    all_patent_infos = []
    limit_per_query = max(1, args.limit // 2)  # Split across queries

    for chemistry in args.chemistries:
        if chemistry in progress["searched"] and args.resume:
            print(f"Skipping search for {chemistry} (already done, loading cached URLs)")
            # Re-scan existing search result files for patent URLs
            config = CHEMISTRY_QUERIES[chemistry]
            for i in range(len(config["queries"])):
                cached_file = FIRECRAWL_DIR / f"search-{chemistry}-{i}.json"
                if cached_file.exists():
                    urls = extract_patent_urls(cached_file)
                    seen_ids = {info["patent_id"] for info in all_patent_infos}
                    for url in urls:
                        pid = extract_patent_id(url)
                        if pid and pid not in seen_ids:
                            seen_ids.add(pid)
                            all_patent_infos.append({"url": url, "patent_id": pid, "chemistry": chemistry})
            continue

        print(f"\n{'='*60}")
        print(f"Searching patents for: {chemistry}")
        print(f"{'='*60}")

        patent_infos = search_patents(chemistry, limit_per_query=limit_per_query)
        all_patent_infos.extend(patent_infos)
        progress["searched"].append(chemistry)
        save_progress(progress)

    # Deduplicate across chemistries
    seen_ids = set()
    unique_patents = []
    for info in all_patent_infos:
        if info["patent_id"] not in seen_ids:
            seen_ids.add(info["patent_id"])
            unique_patents.append(info)

    print(f"\nTotal unique patents to extract: {len(unique_patents)}")

    # Step 2: Extract metadata for each patent
    for i, patent_info in enumerate(unique_patents):
        pid = patent_info["patent_id"]

        if pid in progress["extracted"] and args.resume:
            print(f"  Skipping {pid} (already extracted)")
            continue

        print(f"\n[{i+1}/{len(unique_patents)}] Extracting: {pid}")

        raw_data = extract_patent_metadata(patent_info)

        if raw_data:
            # Convert to project format
            structured = to_project_format(raw_data, patent_info["chemistry"])
            out_file = STRUCTURED_DIR / f"{pid}.json"
            with open(out_file, "w") as f:
                json.dump(structured, f, indent=2)

            score = compute_completeness(structured)
            print(f"  Completeness: {score:.0%}")

            if score < 0.5:
                print(f"  Warning: Low completeness ({score:.0%})")

            progress["extracted"].append(pid)
        else:
            print(f"  Failed to extract {pid}")
            progress["failed"].append(pid)

        save_progress(progress)

        # Brief pause between requests to be respectful
        time.sleep(1)

    # Step 3: Consolidate
    print(f"\n{'='*60}")
    print("Consolidating results...")
    print(f"{'='*60}")
    consolidate(STRUCTURED_DIR, CONSOLIDATED_DIR)

    # Step 4: Quality report
    generate_quality_report(STRUCTURED_DIR, QUALITY_DIR)

    # Summary
    print(f"\nPipeline complete!")
    print(f"  Extracted: {len(progress['extracted'])}")
    print(f"  Failed: {len(progress['failed'])}")
    print(f"  Output: {CONSOLIDATED_DIR}/all_patents.json")


if __name__ == "__main__":
    main()
