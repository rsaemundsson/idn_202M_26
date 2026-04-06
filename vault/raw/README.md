---
type: index
tags:
  - MOC
  - raw-sources
---

# Raw Sources

This directory holds raw source material from all three project groups. Files here are *inputs* to the wiki — concept articles in `vault/concepts/` and analyses in `vault/discoveries/` are *compiled* from this material by an LLM (or by hand).

## Structure

| Directory | Owner | Contents |
|-----------|-------|----------|
| `papers/` | Group 2 (research papers) | PDFs, markdown extracts, notes from journal articles, conference papers, review articles |
| `theory/` | Group 3 (innovation theory) | Readings, lecture notes, framework summaries, textbook excerpts on technological innovation theory |
| `patents/` | Group 1 (this group) | Already lives in `patent_data/` at the repo root — not duplicated here |

## How to add material (groups 2 and 3)

1. Drop the source file into the relevant subdirectory. Any format works — `.md`, `.pdf`, `.txt`, `.html`. If it's a web article, the [Obsidian Web Clipper](https://obsidian.md/clipper) extension converts to markdown nicely.
2. If it's a PDF, also drop a short markdown stub next to it summarizing the paper's claim and method (1–3 paragraphs is enough). LLMs read these for compile passes.
3. Filename convention: `lastname-year-shorttitle.md` (e.g. `christensen-1997-disruptive.md`).
4. Don't worry about cross-linking — the compile pass handles that.

## How material flows to slides

```
raw/{papers,theory}/*.md
        │
        ▼  (LLM compile pass)
vault/concepts/*.md  ← bridges theory → discoveries → chemistries
        │
        ▼  (Marp render or pptxgenjs)
slides
```

Each concept article in `vault/concepts/` should:
- Cite the raw papers/theory files it draws from
- Backlink to specific `[[discoveries/...]]` and `[[chemistries/...]]` that exemplify it
- Note open questions for the theory group

## Compile passes

Currently the "LLM compile" is a Claude Code session: ask Claude to read `raw/`, update or create concept articles, and check for broken links. A future automated `scripts/compile_wiki.py` could do this on a cron.

See [[Dashboard]] for the live state of the vault.
