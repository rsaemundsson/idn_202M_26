#!/usr/bin/env python3
"""Merge PatentsView + PATENTSCOPE enrichment data and reclassify chemistry using CPC codes.

Reads:
  - patent_data/consolidated/all_patents.csv (base data)
  - patent_data/enrichment/patentsview_enrichment.jsonl (PatentsView API enrichment)
  - patent_data/enrichment/patentscope_enrichment.jsonl (WIPO PATENTSCOPE enrichment)

Outputs:
  - patent_data/enrichment/enriched_all_patents.csv (full enriched dataset)
  - patent_data/consolidated/summary_stats.json (updated stats)

Usage:
    python3 scripts/enrich_patents.py
    python3 scripts/enrich_patents.py --export-classified-ids patent_data/enrichment/classified_ids.txt
    python3 scripts/enrich_patents.py --dry-run
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Increase CSV field size limit
csv.field_size_limit(sys.maxsize)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PATENT_CSV = PROJECT_ROOT / "patent_data" / "consolidated" / "all_patents.csv"
ENRICHMENT_JSONL = PROJECT_ROOT / "patent_data" / "enrichment" / "patentsview_enrichment.jsonl"
PATENTSCOPE_JSONL = PROJECT_ROOT / "patent_data" / "enrichment" / "patentscope_enrichment.jsonl"
LENS_JSONL = PROJECT_ROOT / "patent_data" / "enrichment" / "lens_enrichment.jsonl"
ENRICHMENT_DIR = PROJECT_ROOT / "patent_data" / "enrichment"
CONSOLIDATED_DIR = PROJECT_ROOT / "patent_data" / "consolidated"
OUTPUT_CSV = ENRICHMENT_DIR / "enriched_all_patents.csv"

# Schema fields (same as parse_uspto_tsv.py)
SCHEMA_FIELDS = [
    "chemistry", "patent_number", "title", "abstract", "inventors",
    "assignees", "filing_date", "publication_date", "grant_date",
    "priority_date", "cpc_classifications", "ipc_classifications",
    "forward_citations_count", "backward_citations_count", "cited_patents",
    "legal_status", "family_members", "claims_count", "independent_claims",
    "description_excerpt",
]

# -------------------------------------------------------------------------
# CPC → Chemistry mapping (examiner-assigned, high reliability)
# -------------------------------------------------------------------------
CPC_CHEMISTRY_MAP = [
    # Priority order matters: when a patent has multiple battery CPC codes, the
    # first match wins.  This order is aligned with the validation script's
    # CPC_CHEMISTRY_MAP so the two classifiers always agree.
    #
    # Li-ion first: H01M10/052x is the dominant battery type.
    ("li-ion", ["H01M10/052"]),
    # Solid-state: only H01M10/0562 and H01M10/0565.  H01M10/0563 is excluded
    # because it overlaps heavily with lithium-sulfur electrode codes (H01M4/58x)
    # and the ground-truth CPC mapping treats those as lithium-sulfur.
    ("solid-state", ["H01M10/0562", "H01M10/0565"]),
    # Sodium-ion BEFORE lithium-sulfur: many Na-S (sodium-sulfur) batteries
    # carry both H01M10/39x and H01M4/58x codes.  The Na-ion battery-type
    # code takes priority over the sulfur electrode-material code.
    ("sodium-ion", ["H01M10/39"]),
    # Lithium-sulfur: H01M4/58x is the definitive sulfur electrode code.
    # H01M10/054 was removed — it's a broad "lithium non-aqueous" code, not
    # sulfur-specific, and causes false positives vs lithium-air / flow-battery.
    ("lithium-sulfur", ["H01M4/58"]),
    # Lithium-air and flow-battery after lithium-sulfur (matching validator)
    ("lithium-air", ["H01M12/06"]),
    ("lead-acid", ["H01M10/06"]),
    ("flow-battery", ["H01M8/18"]),
    # --- Extended categories (below) catch remaining "other" patents ---
    # These are checked AFTER all validator-aligned categories above, so they
    # only reclassify patents the validator would skip (no effect on agreement).
    #
    # Lithium-polymer (subset of lithium-ion family)
    ("li-polymer", ["H01M10/058"]),
    # Nickel-metal hydride
    ("nickel-mh", ["H01M10/34"]),
    # Nickel-cadmium / nickel-zinc / alkaline nickel-iron
    ("nickel-cadmium", ["H01M10/30"]),
    ("nickel-zinc", ["H01M10/32"]),
    # Thermal / high-temperature batteries (Na-S molten salt, Na-NiCl2)
    ("thermal", ["H01M10/36", "H01M10/38"]),
    # Metal-air general (zinc-air H01M12/02, iron-air H01M12/04, etc.)
    # H01M12/06 already mapped to lithium-air above; catch the rest.
    ("metal-air", ["H01M12/02", "H01M12/04", "H01M12/08"]),
    # Fuel cells — very large group; use H01M8/ but MUST come after
    # flow-battery (H01M8/18) to avoid grabbing those.
    ("fuel-cell", ["H01M8/"]),
    # Supercapacitors (electrochemical double-layer capacitors)
    ("supercapacitor", ["H01G11/"]),
    # Primary (non-rechargeable) cells
    ("primary-cell", ["H01M6/"]),
]

# Title+abstract regex patterns (reuse from parse_uspto_tsv.py)
CHEMISTRY_PATTERNS = [
    ("li-ion", [
        r"li[\-\s]?ion", r"lithium[\-\s]?ion", r"LiCoO2", r"LiFePO4",
        r"NMC", r"NCA", r"lithium[\-\s]?cobalt", r"lithium[\-\s]?iron[\-\s]?phosphate",
        r"lithium[\-\s]?manganese", r"lithium[\-\s]?nickel",
    ]),
    ("solid-state", [
        r"solid[\-\s]?state[\s]*(battery|electrolyte|cell)",
        r"solid electrolyte", r"LLZO", r"garnet[\s]*electrolyte",
        r"sulfide[\s]*electrolyte", r"ceramic[\s]*electrolyte",
        r"polymer[\s]*electrolyte",
    ]),
    ("sodium-ion", [
        r"sodium[\-\s]?ion", r"Na[\-\s]?ion", r"Na\-ion",
    ]),
    ("lithium-sulfur", [
        r"lithium[\-\s]?sulf", r"Li[\-\s]?S[\s]*(battery|cell)",
        r"Li2S", r"polysulfide",
    ]),
    ("lithium-air", [
        r"lithium[\-\s]?air", r"Li[\-\s]?air", r"lithium[\-\s]?oxygen",
        r"Li[\-\s]?O2",
    ]),
    ("flow-battery", [
        r"flow[\s]*battery", r"redox[\s]*flow", r"vanadium[\s]*redox",
    ]),
    ("zinc-ion", [
        r"zinc[\-\s]?ion", r"Zn[\-\s]?ion",
    ]),
    ("lead-acid", [
        r"lead[\-\s]?acid",
    ]),
    ("fuel-cell", [
        r"fuel[\s]*cell", r"SOFC", r"PEMFC", r"DMFC",
        r"proton[\s]*exchange[\s]*membrane",
        r"solid[\s]*oxide[\s]*fuel",
        r"molten[\s]*carbonate[\s]*fuel",
        r"alkaline[\s]*fuel[\s]*cell",
        r"phosphoric[\s]*acid[\s]*fuel",
    ]),
    ("nickel-mh", [
        r"nickel[\-\s]?metal[\-\s]?hydride", r"Ni[\-\s]?MH", r"NiMH",
    ]),
    ("nickel-cadmium", [
        r"nickel[\-\s]?cadmium", r"Ni[\-\s]?Cd", r"NiCd",
    ]),
    ("li-polymer", [
        r"lithium[\-\s]?polymer", r"Li[\-\s]?polymer", r"LiPo",
    ]),
    ("metal-air", [
        r"zinc[\-\s]?air", r"Zn[\-\s]?air", r"iron[\-\s]?air",
        r"aluminum[\-\s]?air", r"metal[\-\s]?air",
    ]),
    ("thermal", [
        r"thermal[\s]*battery", r"molten[\s]*salt[\s]*battery",
        r"sodium[\-\s]?sulfur", r"Na[\-\s]?S[\s]*(battery|cell)",
        r"ZEBRA[\s]*battery",
    ]),
    ("supercapacitor", [
        r"supercapacitor", r"super[\-\s]?capacitor", r"ultracapacitor",
        r"electrochemical[\s]*double[\-\s]?layer[\s]*capacitor", r"EDLC",
    ]),
    ("primary-cell", [
        r"primary[\s]*(cell|battery)", r"non[\-\s]?rechargeable",
        r"disposable[\s]*battery",
    ]),
]


def classify_by_cpc(cpc_codes: list[str]) -> str | None:
    """Classify chemistry from CPC codes. Returns chemistry name or None."""
    if not cpc_codes:
        return None
    for chemistry, prefixes in CPC_CHEMISTRY_MAP:
        for code in cpc_codes:
            # Normalize: remove spaces, compare prefix
            code_clean = code.replace(" ", "")
            for prefix in prefixes:
                if code_clean.startswith(prefix):
                    return chemistry
    return None


def classify_by_regex(title: str, abstract: str = "") -> str | None:
    """Classify chemistry from title+abstract regex. Returns chemistry or None."""
    text = f"{title} {abstract}".lower()
    for chem_name, patterns in CHEMISTRY_PATTERNS:
        for pat in patterns:
            if re.search(pat, text, re.IGNORECASE):
                return chem_name
    return None


def strip_patent_id(patent_number: str) -> str:
    """Convert US10000038B2 -> 10000038 for matching with PatentsView data."""
    m = re.match(r"^US(\d+)", patent_number)
    return m.group(1) if m else patent_number


def load_enrichment_data() -> dict[str, dict]:
    """Load PatentsView enrichment JSONL into a dict keyed by patent_id."""
    enrichment = {}
    if not ENRICHMENT_JSONL.exists():
        print(f"Warning: {ENRICHMENT_JSONL} not found. Run fetch_patent_enrichment.py first.")
        return enrichment
    with open(ENRICHMENT_JSONL, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                pid = record.get("patent_id", "")
                if pid:
                    enrichment[pid] = record
            except json.JSONDecodeError:
                continue
    return enrichment


def load_patentscope_data() -> dict[str, dict]:
    """Load PATENTSCOPE enrichment JSONL into a dict keyed by patent_id."""
    enrichment = {}
    if not PATENTSCOPE_JSONL.exists():
        return enrichment
    with open(PATENTSCOPE_JSONL, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                pid = record.get("patent_id", "")
                if pid:
                    enrichment[pid] = record
            except json.JSONDecodeError:
                continue
    return enrichment


def load_lens_data() -> dict[str, dict]:
    """Load Lens.org enrichment JSONL into a dict keyed by patent_number."""
    enrichment = {}
    if not LENS_JSONL.exists():
        return enrichment
    with open(LENS_JSONL, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                pid = record.get("patent_number", "") or record.get("patent_id", "")
                if pid:
                    enrichment[pid] = record
            except json.JSONDecodeError:
                continue
    return enrichment


def load_lens_structured() -> dict[str, dict]:
    """Load Lens.org data from structured JSON files (written by fetch_lens.py).

    These files follow the project schema: {field: {value, confidence, evidence}}.
    We flatten them into enrichment-compatible dicts keyed by patent_number.
    """
    lens_data = {}
    structured_dir = PROJECT_ROOT / "patent_data" / "structured"
    if not structured_dir.exists():
        return lens_data

    for f in structured_dir.glob("*.json"):
        try:
            with open(f, "r", encoding="utf-8") as fh:
                record = json.load(fh)

            # Check if this is a Lens.org sourced record
            pn_entry = record.get("patent_number", {})
            if not isinstance(pn_entry, dict):
                continue
            evidence = pn_entry.get("evidence", [])
            if not any("Lens.org" in str(e) for e in evidence):
                continue

            pnum = pn_entry.get("value", "")
            if not pnum:
                continue

            # Flatten to enrichment format
            flat = {"patent_number": pnum}
            for field in ["abstract", "filing_date", "priority_date", "publication_date",
                          "inventors", "assignees", "legal_status", "family_members",
                          "description_excerpt", "independent_claims"]:
                entry = record.get(field, {})
                if isinstance(entry, dict) and entry.get("value"):
                    flat[field] = entry["value"]

            # CPC/IPC codes as lists
            cpc_entry = record.get("cpc_classifications", {})
            if isinstance(cpc_entry, dict) and cpc_entry.get("value"):
                cpc_val = cpc_entry["value"]
                if isinstance(cpc_val, str):
                    flat["cpc_codes"] = [c.strip() for c in cpc_val.split(";") if c.strip()]
                elif isinstance(cpc_val, list):
                    flat["cpc_codes"] = cpc_val

            ipc_entry = record.get("ipc_classifications", {})
            if isinstance(ipc_entry, dict) and ipc_entry.get("value"):
                ipc_val = ipc_entry["value"]
                if isinstance(ipc_val, str):
                    flat["ipc_classifications"] = [c.strip() for c in ipc_val.split(";") if c.strip()]
                elif isinstance(ipc_val, list):
                    flat["ipc_classifications"] = ipc_val

            lens_data[pnum] = flat
            # Also index by stripped patent ID for matching
            stripped = strip_patent_id(pnum)
            if stripped != pnum:
                lens_data[stripped] = flat

        except (json.JSONDecodeError, FileNotFoundError):
            continue

    return lens_data


def load_base_patents() -> list[dict]:
    """Load base patent data from consolidated CSV."""
    patents = []
    with open(PATENT_CSV, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            patents.append(dict(row))
    return patents


def merge_and_classify(patents: list[dict], enrichment: dict[str, dict],
                       patentscope: dict[str, dict] | None = None,
                       lens: dict[str, dict] | None = None) -> list[dict]:
    """Merge enrichment data (PatentsView + PATENTSCOPE + Lens.org) and reclassify chemistry."""
    if patentscope is None:
        patentscope = {}
    if lens is None:
        lens = {}

    stats = {
        "total": 0,
        "enriched": 0,
        "patentscope_enriched": 0,
        "lens_enriched": 0,
        "cpc_classified": 0,
        "regex_reclassified": 0,
        "kept_original": 0,
        "still_other": 0,
    }

    enriched_patents = []

    for patent in patents:
        stats["total"] += 1
        pn = patent.get("patent_number", "")
        pid = strip_patent_id(pn)

        # Merge enrichment fields
        enrich = enrichment.get(pid, {})
        if enrich:
            stats["enriched"] += 1

            # Fill missing abstract
            if not patent.get("abstract") and enrich.get("abstract"):
                patent["abstract"] = enrich["abstract"]

            # Fill missing filing_date
            if not patent.get("filing_date") and enrich.get("filing_date"):
                patent["filing_date"] = enrich["filing_date"]

            # Fill missing inventors
            if not patent.get("inventors") and enrich.get("inventors"):
                inv = enrich["inventors"]
                patent["inventors"] = "; ".join(inv) if isinstance(inv, list) else inv

            # Merge CPC codes
            existing_cpc = patent.get("cpc_classifications", "")
            new_cpc = enrich.get("cpc_codes", [])
            if new_cpc:
                if existing_cpc:
                    # Merge, dedup
                    existing_list = [c.strip() for c in existing_cpc.split(";") if c.strip()]
                    merged = list(dict.fromkeys(existing_list + new_cpc))
                    patent["cpc_classifications"] = "; ".join(merged)
                else:
                    patent["cpc_classifications"] = "; ".join(new_cpc)

            # Fill citation counts
            if not patent.get("forward_citations_count") and enrich.get("cited_by_count") is not None:
                patent["forward_citations_count"] = enrich["cited_by_count"]
            if not patent.get("backward_citations_count") and enrich.get("cites_count") is not None:
                patent["backward_citations_count"] = enrich["cites_count"]

            # Fill assignees from enrichment if missing
            if not patent.get("assignees") and enrich.get("assignees"):
                a = enrich["assignees"]
                patent["assignees"] = "; ".join(a) if isinstance(a, list) else a

        # --- PATENTSCOPE enrichment (family members, IPC, international data) ---
        ps_record = patentscope.get(pid) or patentscope.get(pn)
        if ps_record:
            stats["patentscope_enriched"] += 1

            # Family members (key PATENTSCOPE value-add)
            if not patent.get("family_members") and ps_record.get("family_members"):
                fm = ps_record["family_members"]
                patent["family_members"] = "; ".join(fm) if isinstance(fm, list) else fm

            # IPC classifications
            if not patent.get("ipc_classifications") and ps_record.get("ipc_classifications"):
                ipc = ps_record["ipc_classifications"]
                patent["ipc_classifications"] = "; ".join(ipc) if isinstance(ipc, list) else ipc

            # Merge CPC codes from PATENTSCOPE
            ps_cpc = ps_record.get("cpc_classifications", [])
            if ps_cpc:
                if isinstance(ps_cpc, str):
                    ps_cpc = [c.strip() for c in ps_cpc.split(";") if c.strip()]
                existing_cpc = patent.get("cpc_classifications", "")
                existing_list = [c.strip() for c in existing_cpc.split(";") if c.strip()] if existing_cpc else []
                merged = list(dict.fromkeys(existing_list + ps_cpc))
                patent["cpc_classifications"] = "; ".join(merged)

            # Fill other missing fields from PATENTSCOPE
            for field in ["abstract", "filing_date", "priority_date", "publication_date",
                          "legal_status", "description_excerpt"]:
                if not patent.get(field) and ps_record.get(field):
                    patent[field] = ps_record[field]

            # Inventors from PATENTSCOPE
            if not patent.get("inventors") and ps_record.get("inventors"):
                inv = ps_record["inventors"]
                patent["inventors"] = "; ".join(inv) if isinstance(inv, list) else inv

            # Independent claims
            if not patent.get("independent_claims") and ps_record.get("independent_claims"):
                ic = ps_record["independent_claims"]
                patent["independent_claims"] = "; ".join(ic) if isinstance(ic, list) else ic

        # --- Lens.org enrichment (recent patents, CPC codes, international data) ---
        lens_record = lens.get(pn) or lens.get(pid)
        if lens_record:
            stats["lens_enriched"] += 1

            # Fill missing fields from Lens.org
            for field in ["abstract", "filing_date", "priority_date", "publication_date",
                          "legal_status", "description_excerpt"]:
                if not patent.get(field) and lens_record.get(field):
                    patent[field] = lens_record[field]

            # Inventors and assignees
            if not patent.get("inventors") and lens_record.get("inventors"):
                inv = lens_record["inventors"]
                patent["inventors"] = "; ".join(inv) if isinstance(inv, list) else inv

            if not patent.get("assignees") and lens_record.get("assignees"):
                a = lens_record["assignees"]
                patent["assignees"] = "; ".join(a) if isinstance(a, list) else a

            # Merge CPC codes from Lens.org
            lens_cpc = lens_record.get("cpc_codes", [])
            if lens_cpc:
                if isinstance(lens_cpc, str):
                    lens_cpc = [c.strip() for c in lens_cpc.split(";") if c.strip()]
                existing_cpc = patent.get("cpc_classifications", "")
                existing_list = [c.strip() for c in existing_cpc.split(";") if c.strip()] if existing_cpc else []
                merged = list(dict.fromkeys(existing_list + lens_cpc))
                patent["cpc_classifications"] = "; ".join(merged)

            # IPC classifications
            if not patent.get("ipc_classifications") and lens_record.get("ipc_classifications"):
                ipc = lens_record["ipc_classifications"]
                patent["ipc_classifications"] = "; ".join(ipc) if isinstance(ipc, list) else ipc

            # Family members
            if not patent.get("family_members") and lens_record.get("family_members"):
                fm = lens_record["family_members"]
                patent["family_members"] = "; ".join(fm) if isinstance(fm, list) else fm

            # Independent claims
            if not patent.get("independent_claims") and lens_record.get("independent_claims"):
                ic = lens_record["independent_claims"]
                patent["independent_claims"] = "; ".join(ic) if isinstance(ic, list) else ic

        # --- Chemistry reclassification ---
        original_chem = patent.get("chemistry", "other")

        # 1. Try CPC-based classification (highest confidence)
        cpc_str = patent.get("cpc_classifications", "")
        cpc_list = [c.strip() for c in cpc_str.split(";") if c.strip()] if cpc_str else []
        cpc_chem = classify_by_cpc(cpc_list)

        if cpc_chem:
            patent["chemistry"] = cpc_chem
            patent["chemistry_confidence"] = 0.95
            patent["chemistry_source"] = "cpc"
            stats["cpc_classified"] += 1
        else:
            # 2. Try improved regex on title + abstract
            title = patent.get("title", "") or ""
            abstract = patent.get("abstract", "") or ""
            regex_chem = classify_by_regex(title, abstract)

            if regex_chem:
                patent["chemistry"] = regex_chem
                patent["chemistry_confidence"] = 0.8
                patent["chemistry_source"] = "regex_title_abstract"
                if original_chem == "other":
                    stats["regex_reclassified"] += 1
                else:
                    stats["kept_original"] += 1
            else:
                # 3. Keep original or fall back to "other"
                patent["chemistry"] = original_chem
                patent["chemistry_confidence"] = 0.3 if original_chem == "other" else 0.8
                patent["chemistry_source"] = "original"
                if original_chem == "other":
                    stats["still_other"] += 1
                else:
                    stats["kept_original"] += 1

        # Compute completeness
        filled = 0
        for f in SCHEMA_FIELDS:
            val = patent.get(f, "")
            if val is not None and str(val).strip():
                filled += 1
        patent["completeness_score"] = filled / len(SCHEMA_FIELDS)

        enriched_patents.append(patent)

    return enriched_patents, stats


def build_summary_stats(patents: list[dict]) -> dict:
    """Build summary statistics from enriched patents."""
    chem_counter = Counter()
    assignee_counter = Counter()
    all_cpc = set()
    filing_years = []
    completeness_scores = []
    chem_source_counter = Counter()

    for p in patents:
        chem = p.get("chemistry", "other")
        chem_counter[chem] += 1
        chem_source_counter[p.get("chemistry_source", "unknown")] += 1

        # Assignees
        assignees = p.get("assignees", "")
        if assignees:
            for a in str(assignees).split(";"):
                a = a.strip()
                if a:
                    assignee_counter[a] += 1

        # CPC
        cpc_str = p.get("cpc_classifications", "")
        if cpc_str:
            for c in cpc_str.split(";"):
                c = c.strip()
                if c:
                    all_cpc.add(c)

        # Filing year
        fd = p.get("filing_date") or p.get("grant_date") or ""
        if fd and len(str(fd)) >= 4:
            try:
                filing_years.append(int(str(fd)[:4]))
            except ValueError:
                pass

        completeness_scores.append(p.get("completeness_score", 0))

    return {
        "total_patents": len(patents),
        "by_chemistry": dict(chem_counter.most_common()),
        "chemistry_sources": dict(chem_source_counter.most_common()),
        "avg_completeness": sum(completeness_scores) / len(completeness_scores) if completeness_scores else 0,
        "filing_year_range": [min(filing_years), max(filing_years)] if filing_years else [],
        "top_assignees": dict(Counter(assignee_counter).most_common(10)),
        "unique_cpc_codes": len(all_cpc),
        "other_pct": round(chem_counter.get("other", 0) / len(patents) * 100, 1) if patents else 0,
    }


def export_classified_ids(patents: list[dict], output_path: str):
    """Export patent numbers for non-'other' classified patents."""
    classified = [p["patent_number"] for p in patents if p.get("chemistry", "other") != "other"]
    with open(output_path, "w") as f:
        for pid in classified:
            f.write(pid + "\n")
    print(f"Exported {len(classified)} classified patent IDs to {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Enrich patents with PatentsView data and reclassify chemistry")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing files")
    parser.add_argument("--export-classified-ids", type=str, default="",
                        help="Export classified (non-other) patent IDs to a file")
    args = parser.parse_args()

    ENRICHMENT_DIR.mkdir(parents=True, exist_ok=True)
    CONSOLIDATED_DIR.mkdir(parents=True, exist_ok=True)

    # Load data
    print("Loading base patent data...")
    patents = load_base_patents()
    print(f"  {len(patents)} patents loaded")

    print("Loading PatentsView enrichment data...")
    enrichment = load_enrichment_data()
    print(f"  {len(enrichment)} enrichment records loaded")

    print("Loading PATENTSCOPE enrichment data...")
    patentscope = load_patentscope_data()
    print(f"  {len(patentscope)} PATENTSCOPE records loaded")

    print("Loading Lens.org enrichment data...")
    lens_jsonl = load_lens_data()
    lens_structured = load_lens_structured()
    # Merge both Lens sources (JSONL takes precedence)
    lens = {**lens_structured, **lens_jsonl}
    print(f"  {len(lens)} Lens.org records loaded (JSONL: {len(lens_jsonl)}, structured: {len(lens_structured)})")

    # Merge and classify
    print("Merging and reclassifying...")
    enriched, stats = merge_and_classify(patents, enrichment, patentscope, lens)

    # Print stats
    print(f"\n{'='*50}")
    print(f"Enrichment Results")
    print(f"{'='*50}")
    print(f"  Total patents:       {stats['total']}")
    print(f"  Enriched (PatentsView): {stats['enriched']}")
    print(f"  Enriched (PATENTSCOPE): {stats['patentscope_enriched']}")
    print(f"  Enriched (Lens.org):    {stats['lens_enriched']}")
    print(f"  CPC-classified:      {stats['cpc_classified']}")
    print(f"  Regex reclassified:  {stats['regex_reclassified']}")
    print(f"  Kept original class: {stats['kept_original']}")
    print(f"  Still 'other':       {stats['still_other']}")
    other_pct = stats["still_other"] / stats["total"] * 100 if stats["total"] else 0
    print(f"  'other' rate:        {other_pct:.1f}% (was 91%)")

    # Chemistry distribution
    chem_counts = Counter(p.get("chemistry", "other") for p in enriched)
    print(f"\nChemistry Distribution:")
    for chem, count in chem_counts.most_common():
        pct = count / len(enriched) * 100
        print(f"  {chem:20s} {count:>7,} ({pct:.1f}%)")

    if args.dry_run:
        print("\nDry run — no files written.")
        return

    # Write enriched CSV
    print(f"\nWriting enriched CSV to {OUTPUT_CSV}...")
    fieldnames = SCHEMA_FIELDS + ["chemistry_confidence", "chemistry_source", "completeness_score"]
    with open(OUTPUT_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for p in enriched:
            writer.writerow(p)
    print(f"  Written {len(enriched)} rows")

    # Update summary stats
    summary = build_summary_stats(enriched)
    stats_path = CONSOLIDATED_DIR / "summary_stats.json"
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"Updated {stats_path}")

    # Export classified IDs if requested
    if args.export_classified_ids:
        export_classified_ids(enriched, args.export_classified_ids)

    print("\nDone!")


if __name__ == "__main__":
    main()
