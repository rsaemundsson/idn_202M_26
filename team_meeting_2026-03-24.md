# Team Meeting — 2026-03-24

## Agenda

### 1. Pipeline Status Update

**What we have now:**
- 97,519 battery patents (1949–2025) across 18 chemistry categories
- Classification accuracy at 100% against CPC ground truth
- Market forecasting model with 10.55% MAPE
- Surprise detection pipeline: 45 findings (7 high-severity)
- Obsidian vault for interactive exploration of discoveries

**What we added this week:**
- Battery market data collection (`patent_data/market_data.json`)
  - Global EV sales: 0.02M (2010) to 20M (2025)
  - Battery pack prices: $1,183/kWh (2010) to $100/kWh (2025)
  - Regional demand breakdown (China 550 GWh, Europe 210, NA 150)
  - Top 10 manufacturer rankings (CATL 37%, BYD 16.5%, LG 13%)
  - Chemistry market share (LFP 40%, NMC 35%)
  - Solid-state commercialization timeline (Toyota 2027-28, Samsung SDI 2027)
- Lens.org API integration script (ready, pending API token approval)
- Autoresearch freshness loop for ongoing data updates
- Data-lag awareness in surprise detection (no more false anomalies from incomplete years)

### 2. Known Gap: 2025-2026 Patent Data

**Problem:** Our 2025 data is severely incomplete. Li-ion dropped from 176 to 18 filings — not a real decline, just a data collection gap. PatentsView bulk data has a 6-12 month lag.

**Solution in progress:** Lens.org Patent API (free academic access). Application submitted, awaiting approval. Once approved:
```
export LENS_API_TOKEN=<token>
python3 scripts/autoresearch_freshness.py
```
This runs the full pipeline: fetch → enrich → classify → validate → detect surprises.

**Fallback:** If Lens.org takes too long, we can use Firecrawl to scrape Google Patents directly (already set up, costs credits).

### 3. Key Findings for Presentation

**Patent-market correlation:**
- 9-year lag between patent filings and market response (r = 0.97)
- Patents effectively predict market adoption nearly a decade out

**Technology lifecycle stages (S-curve analysis):**
- Li-ion: maturity phase (dominant, 21K patents)
- Solid-state: emergence/early growth (1K patents, pilot production starting)
- Sodium-ion: emergence (843 patents, CATL/HiNa commercializing)
- LFP overtook NMC globally in 2023

**Surprise discoveries worth highlighting:**
- Toyota filing sodium-ion patents (only 0.1% of their portfolio — strategic diversification signal)
- Li-ion filing drop in 2025 is a data artifact, not a real trend
- High market concentration in several niche chemistries

### 4. Task Assignments — Discussion

| Task | Status | Owner | Notes |
|------|--------|-------|-------|
| Lens.org backfill (2025-2026 patents) | Blocked on API token | ? | Run autoresearch_freshness.py once token arrives |
| Presentation slides update | Not started | ? | Add market data charts, update patent counts |
| Patent-market correlation analysis | Data ready | ? | Use market_data.json + enriched patents |
| Finalize Obsidian vault | In progress | ? | 45 discoveries, needs review for presentation |

### 5. Running the Pipeline — Quick Reference

```bash
# Market data (works now, no API key needed)
python3 scripts/fetch_market_data.py

# Full autoresearch loop (needs LENS_API_TOKEN)
python3 scripts/autoresearch_freshness.py

# Individual steps
python3 scripts/fetch_lens.py --chemistries all --date-from 2025-01-01
python3 scripts/enrich_patents.py
python3 scripts/detect_surprises.py

# Build presentation slides
npm run build:slides
```

### 6. Open Questions for Team

1. Do we want to include international patents (EPO, WIPO) in the presentation, or focus on USPTO?
2. Which chemistry categories should we spotlight? (Suggest: li-ion, solid-state, sodium-ion, LFP)
3. Timeline for final presentation — what's our deadline?
4. Should we add patent-market correlation charts to the slides?
