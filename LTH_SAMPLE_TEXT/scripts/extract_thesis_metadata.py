#!/usr/bin/env python3
"""Best-effort metadata extraction for thesis .txt files.

Outputs one JSON file per input thesis with value/confidence/evidence per field.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


@dataclass
class FieldResult:
    value: Any
    confidence: float
    evidence: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "confidence": round(float(self.confidence), 3),
            "evidence": self.evidence,
        }


def normalize_text(raw: str) -> str:
    # Remove null bytes frequently present in OCR/PDF text dumps.
    text = raw.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text


def read_text(path: Path) -> str:
    return normalize_text(path.read_text(encoding="utf-8", errors="replace"))


def compact_whitespace(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def set_missing() -> FieldResult:
    return FieldResult(value=None, confidence=0.0, evidence=[])


def first_match(lines: list[str], pattern: str, flags: int = 0) -> tuple[int, re.Match[str]] | None:
    rgx = re.compile(pattern, flags)
    for i, line in enumerate(lines):
        m = rgx.search(line)
        if m:
            return i, m
    return None


def looks_like_name(line: str) -> bool:
    candidate = line.strip()
    if not candidate or len(candidate) > 80:
        return False
    if re.search(r"\d", candidate):
        return False
    if any(token.lower() in candidate.lower() for token in ["department", "university", "thesis", "abstract", "citation"]):
        return False
    words = [w for w in candidate.split() if w]
    if len(words) < 2 or len(words) > 5:
        return False
    return all(w[:1].isupper() for w in words if w[0].isalpha())


def extract_title_author(lines: list[str]) -> tuple[FieldResult, FieldResult]:
    thesis_idx = None
    for i, line in enumerate(lines[:300]):
        if re.search(r"\bPhD\b.*\bThesis\b", line, re.I):
            thesis_idx = i
            break

    if thesis_idx is None:
        return set_missing(), set_missing()

    author_idx = None
    for i in range(max(0, thesis_idx - 8), thesis_idx):
        if looks_like_name(lines[i]):
            author_idx = i

    author = set_missing()
    if author_idx is not None:
        author = FieldResult(lines[author_idx].strip(), 0.95, [lines[author_idx].strip()])

    title_lines: list[str] = []
    if author_idx is not None:
        j = author_idx - 1
        while j >= 0:
            line = lines[j].strip()
            if not line:
                if title_lines:
                    break
                j -= 1
                continue
            if re.search(r"department|university|citation|publication|copyright", line, re.I):
                break
            if len(line) <= 3:
                j -= 1
                continue
            title_lines.append(line)
            if len(title_lines) >= 3:
                break
            j -= 1

    title_lines.reverse()
    if title_lines:
        title_text = compact_whitespace(" ".join(title_lines))
        return FieldResult(title_text, 0.9, title_lines), author

    return set_missing(), author


def extract_degree(lines: list[str]) -> FieldResult:
    m = first_match(lines[:300], r"\b(PhD|Doctoral)\b.*\bThesis\b", re.I)
    if m:
        return FieldResult("PhD", 0.98, [lines[m[0]].strip()])
    return set_missing()


def extract_university(lines: list[str]) -> FieldResult:
    m = first_match(lines[:300], r"\b([A-Z][A-Za-z\s]+University)\b")
    if m:
        return FieldResult(m[1].group(1).strip(), 0.95, [lines[m[0]].strip()])
    return set_missing()


def extract_department(lines: list[str]) -> FieldResult:
    candidates: list[tuple[int, str]] = []
    rgx = re.compile(r"\bDepartment of [A-Za-z\s\-]+(?:\|\s*[A-Za-z\s]+)?", re.I)
    for i, line in enumerate(lines[:500]):
        m = rgx.search(line)
        if m:
            candidates.append((i, compact_whitespace(m.group(0))))
    if candidates:
        i, best = max(candidates, key=lambda x: len(x[1]))
        return FieldResult(best, 0.95, [lines[i].strip()])
    return set_missing()


def extract_year(lines: list[str]) -> FieldResult:
    for i, line in enumerate(lines[:350]):
        m = re.search(r"\b(19|20)\d{2}\b", line)
        if m and ("lund" in line.lower() or "copyright" in line.lower() or "©" in line):
            return FieldResult(int(m.group(0)), 0.92, [line.strip()])
    for i, line in enumerate(lines[:250]):
        m = re.search(r"\b(19|20)\d{2}\b", line)
        if m:
            return FieldResult(int(m.group(0)), 0.7, [line.strip()])
    return set_missing()


def extract_supervisors(lines: list[str]) -> FieldResult:
    m = first_match(lines, r"\bMy supervisors\b", re.I)
    if not m:
        return set_missing()

    window = compact_whitespace(" ".join(lines[m[0] : min(len(lines), m[0] + 4)]))
    s = re.search(r"\bMy supervisors\b\s+(.*?)\.", window, re.I)
    if not s:
        return set_missing()

    segment = s.group(1)
    segment = re.split(r"\b(?:are|is)\b", segment, maxsplit=1, flags=re.I)[0]
    raw_names = re.split(r",| and ", segment)
    names = [compact_whitespace(n).strip(" .") for n in raw_names if compact_whitespace(n)]
    names = [n for n in names if len(n.split()) >= 2 and not re.search(r"\b(supervisor|thanks?)\b", n, re.I)]
    if not names:
        return set_missing()
    return FieldResult(names, 0.9, [window])


def extract_examiner_opponent(lines: list[str]) -> tuple[FieldResult, FieldResult]:
    examiner = set_missing()
    opponent = set_missing()

    em = first_match(lines[:1200], r"\bExaminer\b\s*[:\-]?\s*(.+)", re.I)
    if em:
        examiner = FieldResult(compact_whitespace(em[1].group(1)), 0.85, [lines[em[0]].strip()])

    om = first_match(lines[:1200], r"\bOpponent\b\s*[:\-]?\s*(.+)", re.I)
    if om:
        opponent = FieldResult(compact_whitespace(om[1].group(1)), 0.85, [lines[om[0]].strip()])

    return examiner, opponent


def extract_location(lines: list[str]) -> FieldResult:
    country_idx = None
    city = None
    country = None

    for i, line in enumerate(lines[:300]):
        if re.search(r"\bSweden\b", line, re.I):
            country_idx = i
            country = "Sweden"
            break
    for i, line in enumerate(lines[:300]):
        if re.search(r"\bLund\b\s+(19|20)\d{2}\b", line, re.I):
            city = "Lund"
            break

    if city or country:
        value = {"city": city, "country": country}
        evidence = []
        if country_idx is not None:
            evidence.append(lines[country_idx].strip())
        if city:
            for line in lines[:300]:
                if re.search(r"\bLund\b\s+(19|20)\d{2}\b", line, re.I):
                    evidence.append(line.strip())
                    break
        return FieldResult(value, 0.9, evidence)

    return set_missing()


def extract_publisher(lines: list[str]) -> FieldResult:
    m = first_match(lines[:600], r"Printed in .* by\s+(.+?)\.", re.I)
    if m:
        return FieldResult(compact_whitespace(m[1].group(1)), 0.65, [lines[m[0]].strip()])
    return set_missing()


def extract_isbn_issn(text: str) -> tuple[FieldResult, FieldResult]:
    isbn_matches = re.findall(r"\bISBN\s*([0-9\-–Xx]+(?:\s*\([^\)]+\))?)", text, re.I)
    issn_matches = re.findall(r"\bISSN\s*([0-9\-–Xx]+)", text, re.I)

    isbn_values = [compact_whitespace(x) for x in isbn_matches]
    issn_values = [compact_whitespace(x) for x in issn_matches]

    isbn = FieldResult(isbn_values or None, 0.98 if isbn_values else 0.0, [f"ISBN {v}" for v in isbn_values[:3]])
    issn = FieldResult(issn_values or None, 0.98 if issn_values else 0.0, [f"ISSN {v}" for v in issn_values[:2]])
    return isbn, issn


def find_heading_index(lines: list[str], heading: str) -> int | None:
    for i, line in enumerate(lines):
        if line.strip().lower() == heading.lower():
            return i
    return None


def extract_abstract(lines: list[str]) -> FieldResult:
    start = find_heading_index(lines, "Abstract")
    if start is None:
        start = find_heading_index(lines, "ABSTRACT")
    if start is None:
        return set_missing()

    end = None
    for i in range(start + 1, min(len(lines), start + 450)):
        if lines[i].strip() in {"Acknowledgments", "Acknowledgements", "Contents", "Sammanfattning"}:
            end = i
            break
    if end is None:
        end = min(len(lines), start + 220)

    chunk = "\n".join(lines[start + 1 : end]).strip()
    chunk = re.sub(r"\n\s*\n", "\n\n", chunk)
    chunk = re.sub(r"\n\d+\s*$", "", chunk).strip()
    chunk = chunk.strip()
    if not chunk:
        return set_missing()

    evidence = [lines[start].strip(), lines[min(start + 1, len(lines) - 1)].strip()]
    return FieldResult(chunk, 0.92, evidence)


def extract_keywords(lines: list[str]) -> FieldResult:
    for i, line in enumerate(lines):
        m = re.match(r"^\s*(Keywords?|Key words?)\s*[:\-]\s*(.+)\s*$", line, re.I)
        if m:
            words = [compact_whitespace(x) for x in re.split(r",|;", m.group(2)) if compact_whitespace(x)]
            return FieldResult(words, 0.95, [line.strip()])
    return set_missing()


def _find_heading_line(lines: list[str], heading: str) -> int | None:
    for i, line in enumerate(lines):
        if line.strip().lower() == heading.lower():
            return i
    return None


def _build_ai_context(lines: list[str], max_chars: int) -> str:
    """Build a compact context for API extraction to minimize token usage."""
    parts: list[str] = []

    # Front matter is usually enough for title/author/year.
    front = [ln.strip() for ln in lines[:220] if ln.strip()]
    if front:
        parts.append("FRONT_MATTER\n" + "\n".join(front))

    # Extract a limited abstract window if available.
    abstract_start = _find_heading_line(lines, "Abstract") or _find_heading_line(lines, "ABSTRACT")
    if abstract_start is not None:
        abstract_end = min(len(lines), abstract_start + 180)
        abstract_lines = [ln.strip() for ln in lines[abstract_start:abstract_end] if ln.strip()]
        if abstract_lines:
            parts.append("ABSTRACT_WINDOW\n" + "\n".join(abstract_lines))

    # Only include lines likely relevant for supervisor names.
    supervisor_lines = []
    for ln in lines:
        if re.search(r"\b(supervisor|supervisors|advisor|adviser|handledare)\b", ln, re.I):
            clean = compact_whitespace(ln)
            if clean:
                supervisor_lines.append(clean)
    if supervisor_lines:
        parts.append("SUPERVISOR_LINES\n" + "\n".join(supervisor_lines[:30]))

    context = "\n\n".join(parts).strip()
    if len(context) > max_chars:
        context = context[:max_chars]
    return context


def _extract_json_object(s: str) -> dict[str, Any]:
    s = s.strip()
    if not s:
        return {}
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else {}
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", s, flags=re.S)
        if not m:
            return {}
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else {}
        except json.JSONDecodeError:
            return {}


def extract_main_fields_with_ai(lines: list[str], model: str, max_input_chars: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Extract only the requested core fields using the API."""
    try:
        from openai import OpenAI  # type: ignore
    except Exception as exc:
        raise RuntimeError("OpenAI SDK is not installed. Install with: pip install openai") from exc

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set.")

    context = _build_ai_context(lines, max_chars=max_input_chars)
    if not context:
        return {}, {"model": model, "input_chars": 0, "note": "empty_context"}

    prompt = (
        "Extract metadata from the text snippet.\n"
        "Return ONLY strict JSON with keys: title, author, year, supervisor, abstract.\n"
        "Rules:\n"
        "- Use null if missing.\n"
        "- year must be an integer.\n"
        "- supervisor can be a string or array of strings.\n"
        "- abstract should be plain text without extra labels.\n\n"
        f"TEXT:\n{context}"
    )

    client = OpenAI(api_key=api_key)
    # Some reasoning models (for example gpt-5-nano) do not accept temperature.
    request_kwargs: dict[str, Any] = {
        "model": model,
        "input": prompt,
        "max_output_tokens": 320,
    }
    if not model.startswith("gpt-5"):
        request_kwargs["temperature"] = 0

    response = client.responses.create(**request_kwargs)
    output_text = getattr(response, "output_text", "") or ""
    parsed = _extract_json_object(output_text)

    usage_obj = getattr(response, "usage", None)
    usage = {
        "model": model,
        "input_chars": len(context),
        "input_tokens": int(getattr(usage_obj, "input_tokens", 0) or 0),
        "output_tokens": int(getattr(usage_obj, "output_tokens", 0) or 0),
    }
    return parsed, usage


def detect_language(text: str) -> FieldResult:
    sample = text[:120_000].lower()
    english_markers = [" the ", " and ", " of ", " in ", " controller ", "thesis"]
    swedish_markers = [" och ", " att ", " i ", " som ", " det ", " av ", "för ", "å", "ä", "ö"]
    en = sum(sample.count(m) for m in english_markers)
    sv = sum(sample.count(m) for m in swedish_markers)

    if en == 0 and sv == 0:
        return FieldResult("unknown", 0.2, ["insufficient language markers"])

    if en >= sv:
        conf = min(0.99, 0.6 + (en - sv) / max(en + sv, 1))
        return FieldResult("en", conf, [f"marker_counts en={en} sv={sv}"])

    conf = min(0.99, 0.6 + (sv - en) / max(en + sv, 1))
    return FieldResult("sv", conf, [f"marker_counts en={en} sv={sv}"])


def counts(text: str) -> tuple[FieldResult, FieldResult]:
    words = re.findall(r"\b[\w'-]+\b", text, flags=re.UNICODE)
    wc = FieldResult(len(words), 1.0, ["regex word tokenization"]) 
    cc = FieldResult(len(text), 1.0, ["character length after normalization"])
    return wc, cc


def parse_toc(lines: list[str]) -> tuple[FieldResult, FieldResult, FieldResult]:
    start = find_heading_index(lines, "Contents")
    if start is None:
        return set_missing(), set_missing(), set_missing()

    entries: list[dict[str, Any]] = []
    i = start + 1
    stop_tokens = {"Paper I.", "Paper I", "Abstract"}

    while i < min(len(lines), start + 450):
        line = lines[i].strip()
        if any(line.startswith(token) for token in stop_tokens):
            break
        if line == "Bibliography":
            entries.append({"level": 1, "id": None, "title": "Bibliography", "page": None})
            break

        chap = re.match(r"^(\d+)\.$", line)
        sec = re.match(r"^(\d+\.\d+)$", line)

        if chap or sec:
            ident = chap.group(1) if chap else sec.group(1)
            level = 1 if chap else 2

            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            title = lines[j].strip() if j < len(lines) else ""

            k = j + 1
            while k < len(lines) and not lines[k].strip():
                k += 1
            page = None
            if k < len(lines) and re.match(r"^\d+$", lines[k].strip()):
                page = int(lines[k].strip())

            if title and not re.match(r"^\d+(\.\d+)?\.?$", title):
                entries.append({"level": level, "id": ident, "title": title, "page": page})
            i = k
            continue

        # Non-numbered heading followed by a page number (e.g., Nomenclature)
        if line and re.match(r"^[A-Za-z][A-Za-z\s\-]+$", line):
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if re.match(r"^\d+$", nxt):
                entries.append({"level": 1, "id": None, "title": line, "page": int(nxt)})
                i += 2
                continue

        i += 1

    if not entries:
        return set_missing(), set_missing(), set_missing()

    chapter_count = sum(1 for e in entries if e["level"] == 1 and e.get("id") is not None)
    section_count = sum(1 for e in entries if e["level"] == 2)

    toc = FieldResult(entries, 0.82, ["Contents section parsed"])
    chapters = FieldResult(chapter_count, 0.85, [f"counted {chapter_count} level-1 numbered entries in TOC"])
    sections = FieldResult(section_count, 0.85, [f"counted {section_count} level-2 entries in TOC"])
    return toc, chapters, sections


def estimate_reference_count(lines: list[str]) -> tuple[FieldResult, FieldResult]:
    ref_starts = [i for i, l in enumerate(lines) if l.strip().lower() in {"references", "bibliography"}]
    if not ref_starts:
        return FieldResult(False, 0.99, ["No 'References' or 'Bibliography' heading found"]), FieldResult(0, 0.5, [])

    estimates: list[int] = []
    evidences: list[str] = []

    for start in ref_starts[:8]:
        chunk = lines[start + 1 : min(len(lines), start + 220)]
        text_chunk = "\n".join(chunk)

        numbered = len(re.findall(r"(?m)^\s*(\[\d+\]|\d+\.)\s+", text_chunk))
        author_year = len(re.findall(r"(?m)^\s*[A-Z][A-Za-z\-]+.*\((19|20)\d{2}\)", text_chunk))

        count = max(numbered, author_year)
        if count > 0:
            estimates.append(count)
            evidences.append(f"section@line{start + 1}: numbered={numbered}, author_year={author_year}")

    estimate = max(estimates) if estimates else 0
    conf = 0.8 if estimate else 0.45

    return (
        FieldResult(True, 0.98, [f"Found heading(s) at lines: {', '.join(str(i + 1) for i in ref_starts[:5])}"]),
        FieldResult(estimate, conf, evidences[:4]),
    )


def extract_metadata(path: Path, use_ai: bool = False, ai_model: str = "gpt-5-nano", ai_max_input_chars: int = 12000) -> dict[str, Any]:
    text = read_text(path)
    lines = text.split("\n")

    title, author = extract_title_author(lines)
    degree = extract_degree(lines)
    university = extract_university(lines)
    department = extract_department(lines)
    year = extract_year(lines)
    supervisors = extract_supervisors(lines)
    examiner, opponent = extract_examiner_opponent(lines)
    location = extract_location(lines)
    publisher = extract_publisher(lines)
    isbn, issn = extract_isbn_issn(text)

    abstract = extract_abstract(lines)
    keywords = extract_keywords(lines)
    language = detect_language(text)
    word_count, character_count = counts(text)

    toc, chapter_count, section_count = parse_toc(lines)

    references_present, reference_count_estimate = estimate_reference_count(lines)

    ai_info: dict[str, Any] = {"enabled": use_ai}
    if use_ai:
        ai_raw, ai_usage = extract_main_fields_with_ai(lines, model=ai_model, max_input_chars=ai_max_input_chars)
        ai_info.update(ai_usage)

        if ai_raw.get("title"):
            title = FieldResult(compact_whitespace(str(ai_raw["title"])), 0.9, [f"ai_api:{ai_model}"])
        if ai_raw.get("author"):
            author = FieldResult(compact_whitespace(str(ai_raw["author"])), 0.9, [f"ai_api:{ai_model}"])
        year_val = ai_raw.get("year")
        if isinstance(year_val, str) and year_val.isdigit():
            year_val = int(year_val)
        if isinstance(year_val, int) and 1800 <= year_val <= 2100:
            year = FieldResult(year_val, 0.9, [f"ai_api:{ai_model}"])

        sup = ai_raw.get("supervisor")
        if isinstance(sup, str) and compact_whitespace(sup):
            supervisors = FieldResult([compact_whitespace(sup)], 0.88, [f"ai_api:{ai_model}"])
        elif isinstance(sup, list):
            cleaned = [compact_whitespace(str(x)) for x in sup if compact_whitespace(str(x))]
            if cleaned:
                supervisors = FieldResult(cleaned, 0.88, [f"ai_api:{ai_model}"])

        if ai_raw.get("abstract"):
            abs_text = compact_whitespace(str(ai_raw["abstract"]))
            if abs_text:
                abstract = FieldResult(abs_text, 0.88, [f"ai_api:{ai_model}"])

    metadata = {
        "title": title.as_dict(),
        "author": author.as_dict(),
        "degree": degree.as_dict(),
        "university": university.as_dict(),
        "department": department.as_dict(),
        "year": year.as_dict(),
        "examiner": examiner.as_dict(),
        "opponent": opponent.as_dict(),
        "location": location.as_dict(),
        "publisher": publisher.as_dict(),
        "isbn": isbn.as_dict(),
        "issn": issn.as_dict(),
        "abstract": abstract.as_dict(),
        "keywords": keywords.as_dict(),
        "language": language.as_dict(),
        "word_count": word_count.as_dict(),
        "character_count": character_count.as_dict(),
        "table_of_contents": toc.as_dict(),
        "chapter_count": chapter_count.as_dict(),
        "section_count": section_count.as_dict(),
        "references_section_present": references_present.as_dict(),
        "reference_count_estimate": reference_count_estimate.as_dict(),
    }

    supervisor_value = supervisors.value
    if isinstance(supervisor_value, list):
        cleaned = [compact_whitespace(str(x)) for x in supervisor_value if compact_whitespace(str(x))]
        if len(cleaned) > 1:
            metadata["supervisors"] = FieldResult(cleaned, supervisors.confidence, supervisors.evidence).as_dict()
        elif len(cleaned) == 1:
            metadata["supervisor"] = FieldResult(cleaned[0], supervisors.confidence, supervisors.evidence).as_dict()
        else:
            metadata["supervisor"] = set_missing().as_dict()
    elif isinstance(supervisor_value, str) and compact_whitespace(supervisor_value):
        metadata["supervisor"] = FieldResult(compact_whitespace(supervisor_value), supervisors.confidence, supervisors.evidence).as_dict()
    else:
        metadata["supervisor"] = set_missing().as_dict()

    if use_ai:
        metadata["ai_extraction"] = ai_info

    return {
        "schema_version": "1.0",
        "source_file": str(path),
        "extracted_at_utc": datetime.now(timezone.utc).isoformat(),
        "metadata": metadata,
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract thesis metadata from .txt files")
    parser.add_argument("inputs", nargs="+", help="Input .txt thesis files")
    parser.add_argument("--output-dir", default="metadata_output", help="Directory for output JSON files")
    parser.add_argument("--use-ai", action="store_true", help="Use OpenAI API to extract title/author/year/supervisor/abstract")
    parser.add_argument("--ai-model", default="gpt-5-nano", help="Model used for API extraction (default: gpt-5-nano)")
    parser.add_argument(
        "--ai-max-input-chars",
        type=int,
        default=12000,
        help="Max characters sent to API per file to reduce tokens (default: 12000)",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for input_path in args.inputs:
        path = Path(input_path)
        result = extract_metadata(
            path,
            use_ai=args.use_ai,
            ai_model=args.ai_model,
            ai_max_input_chars=max(1000, args.ai_max_input_chars),
        )
        out_path = out_dir / f"{path.stem}.metadata.json"
        out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
