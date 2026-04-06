#!/usr/bin/env python3
"""
One-shot probe to discover how Lens.org exposes forward citations.

Sends a SINGLE search API request for one well-known battery patent,
asking for every plausible citation-related include field. Dumps the
full response to disk so we can inspect the schema and pick the
correct field names for the bulk enrichment script.

Usage:
    LENS_API_TOKEN=... python3 scripts/probe_lens_citations.py
"""

import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

LENS_API_URL = "https://api.lens.org/patent/search"
OUT = Path(__file__).resolve().parent.parent / "patent_data" / "enrichment" / "lens_probe_response.json"

# US9362552B2 — high-value li-ion patent we know has 106 forward citations.
# We use doc_key (jurisdiction + doc_number + kind) which is the canonical Lens identifier.
QUERY = {
    "query": {
        "bool": {
            "must": [
                {"term": {"jurisdiction": "US"}},
                {"term": {"doc_number": "9362552"}},
                {"term": {"kind": "B2"}}
            ]
        }
    },
    "size": 1,
    "include": [
        "lens_id",
        "doc_number",
        "jurisdiction",
        "kind",
        "doc_key",
        "biblio",
    ],
}


def main():
    token = os.environ.get("LENS_API_TOKEN", "")
    if not token:
        print("LENS_API_TOKEN not set", file=sys.stderr)
        sys.exit(1)

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    data = json.dumps(QUERY).encode("utf-8")
    req = Request(LENS_API_URL, data=data, headers=headers, method="POST")

    try:
        with urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except HTTPError as e:
        body_text = e.read().decode("utf-8", errors="replace")
        print(f"HTTP {e.code}: {body_text[:500]}", file=sys.stderr)
        sys.exit(1)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(body, f, indent=2)

    total = body.get("total", 0)
    docs = body.get("data", [])
    print(f"Total matches: {total}")
    print(f"Docs returned: {len(docs)}")

    if docs:
        doc = docs[0]
        print(f"\nTop-level keys: {sorted(doc.keys())}")
        biblio = doc.get("biblio", {})
        if isinstance(biblio, dict):
            print(f"Biblio keys: {sorted(biblio.keys())}")
        # Look for any field that smells like forward citation
        citation_keys = [k for k in doc.keys() if "cit" in k.lower() or "referenc" in k.lower()]
        print(f"Citation-ish top-level keys: {citation_keys}")
        for k in citation_keys:
            v = doc[k]
            preview = json.dumps(v)[:300] if isinstance(v, (dict, list)) else str(v)
            print(f"  {k}: {preview}")

    print(f"\nFull response written to: {OUT}")


if __name__ == "__main__":
    main()
