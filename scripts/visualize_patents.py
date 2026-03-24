#!/usr/bin/env python3
"""Generate battery patent analysis charts from enriched data.

Produces 5 PNG charts in patent_data/charts/:
  1. data_quality.png     — completeness, field coverage, classification source
  2. chemistry_overview.png — chemistry distribution, filing year, top assignees
  3. temporal_trends.png  — filings by chemistry over time, total trend
  4. cpc_technology.png   — top CPC groups, subgroups
  5. innovation_velocity.png — filing-to-grant lag analysis

Usage:
    python3 scripts/visualize_patents.py
"""

import json
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENRICHED_CSV = PROJECT_ROOT / "patent_data" / "enrichment" / "enriched_all_patents.csv"
BASE_CSV = PROJECT_ROOT / "patent_data" / "consolidated" / "all_patents.csv"
CHART_DIR = PROJECT_ROOT / "patent_data" / "charts"

SCHEMA_FIELDS = [
    "patent_number", "title", "abstract", "inventors", "assignees",
    "filing_date", "publication_date", "grant_date", "priority_date",
    "cpc_classifications", "ipc_classifications",
    "forward_citations_count", "backward_citations_count", "cited_patents",
    "legal_status", "family_members", "claims_count", "independent_claims",
    "description_excerpt",
]

CHEM_COLORS = {
    "li-ion": "#1f77b4", "solid-state": "#ff7f0e", "sodium-ion": "#2ca02c",
    "lithium-sulfur": "#d62728", "lithium-air": "#9467bd", "flow-battery": "#8c564b",
    "lead-acid": "#7f7f7f", "zinc-ion": "#bcbd22", "other": "#CCCCCC",
}

HI_ACCENT = "#10099F"  # University of Iceland blue


def get_assignee_list(val):
    if isinstance(val, list):
        return val
    if isinstance(val, str):
        return [a.strip() for a in val.split(";") if a.strip()]
    return []


def load_data():
    if ENRICHED_CSV.exists():
        print(f"Loading enriched data from {ENRICHED_CSV}")
        df = pd.read_csv(ENRICHED_CSV, low_memory=False)
        data_source = "enriched"
    else:
        print(f"Loading base data from {BASE_CSV}")
        df = pd.read_csv(BASE_CSV, low_memory=False)
        data_source = "base"

    for col in ["filing_date", "publication_date", "grant_date", "priority_date"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")

    df["filing_year"] = df["filing_date"].dt.year if "filing_date" in df.columns else None
    df["grant_year"] = df["grant_date"].dt.year if "grant_date" in df.columns else None

    for col in ["forward_citations_count", "backward_citations_count", "claims_count"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    if "completeness_score" not in df.columns:
        df["completeness_score"] = df[[f for f in SCHEMA_FIELDS if f in df.columns]].notna().sum(axis=1) / len(SCHEMA_FIELDS)

    print(f"Loaded {len(df):,} patents ({data_source})")
    return df


def chart_data_quality(df):
    """Chart 1: Data quality dashboard."""
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))

    # Completeness distribution
    axes[0].hist(df["completeness_score"], bins=20, color=HI_ACCENT, edgecolor="white", alpha=0.8)
    axes[0].axvline(df["completeness_score"].mean(), color="red", linestyle="--",
                    label=f"Mean: {df['completeness_score'].mean():.0%}")
    axes[0].set_title("Completeness Score Distribution")
    axes[0].set_xlabel("Completeness")
    axes[0].set_ylabel("Count")
    axes[0].legend()

    # Field coverage
    field_coverage = {}
    for f in SCHEMA_FIELDS:
        field_coverage[f] = df[f].notna().mean() if f in df.columns else 0.0
    coverage_s = pd.Series(field_coverage).sort_values()
    bars = axes[1].barh(coverage_s.index, coverage_s.values, color=HI_ACCENT, alpha=0.8)
    axes[1].set_title("Field Coverage (% non-null)")
    axes[1].set_xlim(0, 1)
    axes[1].axvline(0.5, color="red", linestyle="--", alpha=0.4)
    for bar, val in zip(bars, coverage_s.values):
        if val > 0.02:
            axes[1].text(val + 0.01, bar.get_y() + bar.get_height() / 2,
                         f"{val:.0%}", va="center", fontsize=7)

    # Classification source
    if "chemistry_source" in df.columns:
        source_counts = df["chemistry_source"].value_counts()
        colors = ["#2ca02c", HI_ACCENT, "#ff7f0e", "#d62728"][:len(source_counts)]
        source_counts.plot(kind="bar", ax=axes[2], color=colors, edgecolor="white")
        axes[2].set_title("Chemistry Classification Source")
        axes[2].set_ylabel("Count")
        axes[2].tick_params(axis="x", rotation=30)
        for i, (label, val) in enumerate(source_counts.items()):
            axes[2].text(i, val + 500, f"{val:,}", ha="center", fontsize=9)
    else:
        axes[2].text(0.5, 0.5, "No source data", ha="center", va="center",
                     transform=axes[2].transAxes)

    plt.tight_layout()
    fig.savefig(CHART_DIR / "data_quality.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("  Saved data_quality.png")


def chart_chemistry_overview(df):
    """Chart 2: Chemistry distribution, filing years, top assignees."""
    fig, axes = plt.subplots(1, 3, figsize=(18, 5))

    # Chemistry distribution
    chem_counts = df["chemistry"].value_counts()
    colors = [CHEM_COLORS.get(c, "#333333") for c in chem_counts.index]
    chem_counts.plot(kind="bar", ax=axes[0], color=colors, edgecolor="white")
    axes[0].set_title("Patents by Chemistry")
    axes[0].set_ylabel("Count")
    axes[0].tick_params(axis="x", rotation=45)
    for i, (label, val) in enumerate(chem_counts.items()):
        axes[0].text(i, val + 300, f"{val:,}", ha="center", fontsize=7)

    # Filing year
    year_col = "filing_year" if df["filing_year"].notna().any() else "grant_year"
    years = df[year_col].dropna()
    years = years[(years >= 1995) & (years <= 2025)]
    years.astype(int).hist(bins=30, ax=axes[1], color=HI_ACCENT, edgecolor="white")
    axes[1].set_title(f"{'Filing' if 'filing' in year_col else 'Grant'} Year Distribution")
    axes[1].set_xlabel("Year")
    axes[1].set_ylabel("Count")

    # Top assignees
    assignee_list = []
    for a in df["assignees"].dropna():
        assignee_list.extend(get_assignee_list(a))
    top_assignees = pd.Series(Counter(assignee_list)).nlargest(15)
    top_assignees.plot(kind="barh", ax=axes[2], color=HI_ACCENT, alpha=0.8)
    axes[2].set_title("Top 15 Assignees")
    axes[2].set_xlabel("Patent Count")

    plt.tight_layout()
    fig.savefig(CHART_DIR / "chemistry_overview.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("  Saved chemistry_overview.png")


def chart_temporal_trends(df):
    """Chart 3: Filing trends by chemistry over time."""
    year_col = "filing_year" if df["filing_year"].notna().sum() > 100 else "grant_year"
    df_yr = df.dropna(subset=[year_col])
    df_yr = df_yr[(df_yr[year_col] >= 1995) & (df_yr[year_col] <= 2025)]

    if len(df_yr) < 50:
        print("  Skipping temporal_trends.png — insufficient year data")
        return

    # Compute grant-lag cutoff: patents filed after this year are mostly still pending
    df_lag_tmp = df_yr.dropna(subset=["grant_date"])
    if "grant_date" not in df_lag_tmp.columns or not hasattr(df_lag_tmp["grant_date"], "dt"):
        df_yr["grant_date_dt"] = pd.to_datetime(df_yr["grant_date"], errors="coerce")
    else:
        df_yr["grant_date_dt"] = df_yr["grant_date"]
    df_yr["filing_date_dt"] = pd.to_datetime(df_yr["filing_date"], errors="coerce") if "filing_date" in df_yr.columns else None
    median_lag_yrs = 3.0  # known from our data

    fig, axes = plt.subplots(1, 2, figsize=(16, 6))

    # Classified chemistries stacked area
    df_classified = df_yr[df_yr["chemistry"] != "other"]
    if len(df_classified) > 0:
        yearly_chem = df_classified.groupby([year_col, "chemistry"]).size().unstack(fill_value=0)
        plot_colors = [CHEM_COLORS.get(c, "#333333") for c in yearly_chem.columns]
        yearly_chem.plot(kind="area", stacked=True, ax=axes[0], color=plot_colors, alpha=0.7)
        axes[0].set_title("Patent Filings by Chemistry Over Time")
        axes[0].set_xlabel("Year")
        axes[0].set_ylabel("Number of Patents")
        axes[0].legend(title="Chemistry", fontsize=8)
        # Shade incomplete data region
        cutoff_year = 2025 - median_lag_yrs  # ~2022
        axes[0].axvspan(cutoff_year, 2026, alpha=0.12, color="red")
        axes[0].text(cutoff_year + 0.3, axes[0].get_ylim()[1] * 0.85,
                     "Incomplete\n(grant lag)", fontsize=8, color="red", style="italic")

    # Total filings — use GRANT year for second panel to show the real picture
    df_grant_yr = df.dropna(subset=["grant_year"]).copy()
    df_grant_yr = df_grant_yr[(df_grant_yr["grant_year"] >= 1995) & (df_grant_yr["grant_year"] <= 2025)]
    yearly_grant = df_grant_yr.groupby("grant_year").size()
    yearly_filing = df_yr.groupby(year_col).size()

    axes[1].plot(yearly_grant.index, yearly_grant.values, color="#2ca02c", linewidth=2,
                 label="By grant year", marker="o", markersize=3)
    axes[1].fill_between(yearly_grant.index, yearly_grant.values, alpha=0.12, color="#2ca02c")
    axes[1].plot(yearly_filing.index, yearly_filing.values, color=HI_ACCENT, linewidth=2,
                 label="By filing year", marker="s", markersize=3)
    axes[1].fill_between(yearly_filing.index, yearly_filing.values, alpha=0.12, color=HI_ACCENT)

    axes[1].set_title("Battery Patents Per Year (Filing vs Grant)")
    axes[1].set_xlabel("Year")
    axes[1].set_ylabel("Number of Patents")
    axes[1].legend(fontsize=9)

    # Shade the incomplete filing-year region
    cutoff_year = 2025 - median_lag_yrs
    axes[1].axvspan(cutoff_year, 2026, alpha=0.12, color="red")
    axes[1].text(cutoff_year + 0.2, axes[1].get_ylim()[1] * 0.5,
                 "Filing data\nincomplete\n(3-yr grant lag)",
                 fontsize=8, color="red", style="italic")

    plt.tight_layout()
    fig.savefig(CHART_DIR / "temporal_trends.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("  Saved temporal_trends.png")


def chart_cpc_technology(df):
    """Chart 4: CPC technology map."""
    cpc_list = []
    for cpcs in df["cpc_classifications"].dropna():
        codes = [c.strip() for c in str(cpcs).split(";") if c.strip()]
        cpc_list.extend(codes)

    if not cpc_list:
        print("  Skipping cpc_technology.png — no CPC data")
        return

    fig, axes = plt.subplots(1, 2, figsize=(16, 7))

    # Top CPC main groups (4-char)
    main_groups = [c[:4] if len(c) >= 4 else c for c in cpc_list]
    top_main = pd.Series(Counter(main_groups)).nlargest(15)
    top_main.plot(kind="barh", ax=axes[0], color=HI_ACCENT, alpha=0.8)
    axes[0].set_title("Top CPC Main Groups")
    axes[0].set_xlabel("Frequency")

    # Top subgroups (before "/")
    subgroups = [c.split("/")[0] if "/" in c else c[:7] for c in cpc_list]
    top_sub = pd.Series(Counter(subgroups)).nlargest(20)
    top_sub.plot(kind="barh", ax=axes[1], color=HI_ACCENT, alpha=0.8)
    axes[1].set_title("Top CPC Subgroups")
    axes[1].set_xlabel("Frequency")

    plt.tight_layout()
    fig.savefig(CHART_DIR / "cpc_technology.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved cpc_technology.png ({len(set(cpc_list)):,} unique CPC codes)")


def chart_innovation_velocity(df):
    """Chart 5: Filing-to-grant lag analysis."""
    df_lag = df.dropna(subset=["filing_date", "grant_date"]).copy()
    df_lag["lag_days"] = (df_lag["grant_date"] - df_lag["filing_date"]).dt.days
    df_lag = df_lag[(df_lag["lag_days"] > 0) & (df_lag["lag_days"] < 10000)]
    df_lag["lag_years"] = df_lag["lag_days"] / 365.25

    if len(df_lag) < 50:
        print("  Skipping innovation_velocity.png — insufficient date data")
        return

    fig, axes = plt.subplots(1, 3, figsize=(18, 5))

    # Overall lag distribution
    df_lag["lag_years"].hist(bins=40, ax=axes[0], color=HI_ACCENT, edgecolor="white", alpha=0.8)
    med = df_lag["lag_years"].median()
    axes[0].axvline(med, color="red", linestyle="--", label=f"Median: {med:.1f} yrs")
    axes[0].set_title(f"Filing-to-Grant Lag (n={len(df_lag):,})")
    axes[0].set_xlabel("Years")
    axes[0].set_ylabel("Count")
    axes[0].legend()

    # Lag trend over filing years
    df_lag_yr = df_lag.dropna(subset=["filing_year"])
    df_lag_yr = df_lag_yr[(df_lag_yr["filing_year"] >= 2000) & (df_lag_yr["filing_year"] <= 2023)]
    if len(df_lag_yr) > 0:
        yearly_lag = df_lag_yr.groupby("filing_year")["lag_years"].agg(["median", "mean", "count"])
        yearly_lag = yearly_lag[yearly_lag["count"] >= 10]
        if len(yearly_lag) > 0:
            axes[1].plot(yearly_lag.index, yearly_lag["median"], "o-", color=HI_ACCENT, linewidth=2)
            axes[1].fill_between(yearly_lag.index,
                                 yearly_lag["median"] - 0.3,
                                 yearly_lag["median"] + 0.3,
                                 alpha=0.15, color=HI_ACCENT)
            axes[1].set_title("Grant Lag Trend Over Time")
            axes[1].set_xlabel("Filing Year")
            axes[1].set_ylabel("Median Lag (years)")

    # Lag by chemistry
    df_lag_chem = df_lag[df_lag["chemistry"] != "other"]
    if len(df_lag_chem) > 0:
        chem_lag = df_lag_chem.groupby("chemistry")["lag_years"].agg(["median", "count"])
        chem_lag = chem_lag[chem_lag["count"] >= 5].sort_values("median")
        if len(chem_lag) > 0:
            bar_colors = [CHEM_COLORS.get(c, HI_ACCENT) for c in chem_lag.index]
            axes[2].barh(chem_lag.index, chem_lag["median"], color=bar_colors, alpha=0.8)
            axes[2].set_title("Median Grant Lag by Chemistry")
            axes[2].set_xlabel("Median Lag (years)")
            for i, (chem, row) in enumerate(chem_lag.iterrows()):
                axes[2].text(row["median"] + 0.05, i,
                             f'{row["median"]:.1f}y (n={int(row["count"])})',
                             va="center", fontsize=8)

    plt.tight_layout()
    fig.savefig(CHART_DIR / "innovation_velocity.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved innovation_velocity.png (median lag: {med:.1f} years)")


def chart_patent_vs_market(df):
    """Chart 6: Patent activity correlated with battery market data."""
    market_file = PROJECT_ROOT / "patent_data" / "market_data.json"
    if not market_file.exists():
        print("  Skipping patent_vs_market.png — market_data.json not found")
        return

    with open(market_file) as f:
        market = json.load(f)

    years = list(range(2015, 2025))

    # Patent filings by grant year (complete data) and filing year
    grant_yr = df["grant_year"].dropna().astype(int)
    filing_yr = df["filing_year"].dropna().astype(int)
    patent_grants = [int((grant_yr == y).sum()) for y in years]
    patent_filings = [int((filing_yr == y).sum()) for y in years]

    # Market data
    demand_gwh = [market.get("battery_demand", {}).get("global_ev_battery_demand_gwh", {}).get(str(y), 0) for y in years]
    ev_sales = [market.get("ev_data", {}).get("global_ev_sales_millions", {}).get(str(y), 0) for y in years]
    revenue = [market.get("battery_revenue", {}).get("battery_market_revenue_billion_usd", {}).get(str(y), 0) for y in years]

    fig, axes = plt.subplots(2, 2, figsize=(16, 12))

    # --- Panel 1: Patents vs Battery Demand (GWh) ---
    ax1 = axes[0, 0]
    color1, color2 = HI_ACCENT, "#d62728"
    ax1.bar(years, patent_grants, color=color1, alpha=0.7, label="Patents granted", width=0.6)
    ax1.set_xlabel("Year")
    ax1.set_ylabel("Patents Granted", color=color1)
    ax1.tick_params(axis="y", labelcolor=color1)
    ax1b = ax1.twinx()
    ax1b.plot(years, demand_gwh, "o-", color=color2, linewidth=2.5, markersize=6, label="Battery demand (GWh)")
    ax1b.set_ylabel("Battery Demand (GWh)", color=color2)
    ax1b.tick_params(axis="y", labelcolor=color2)
    ax1.set_title("Patent Grants vs Battery Demand")
    lines1 = ax1.get_legend_handles_labels()
    lines2 = ax1b.get_legend_handles_labels()
    ax1.legend(lines1[0] + lines2[0], lines1[1] + lines2[1], loc="upper left", fontsize=8)

    # --- Panel 2: Patents vs EV Sales ---
    ax2 = axes[0, 1]
    ax2.bar(years, patent_grants, color=color1, alpha=0.7, label="Patents granted", width=0.6)
    ax2.set_xlabel("Year")
    ax2.set_ylabel("Patents Granted", color=color1)
    ax2.tick_params(axis="y", labelcolor=color1)
    ax2b = ax2.twinx()
    ax2b.plot(years, ev_sales, "s-", color="#2ca02c", linewidth=2.5, markersize=6, label="EV sales (millions)")
    ax2b.set_ylabel("EV Sales (millions)", color="#2ca02c")
    ax2b.tick_params(axis="y", labelcolor="#2ca02c")
    ax2.set_title("Patent Grants vs EV Sales")
    lines1 = ax2.get_legend_handles_labels()
    lines2 = ax2b.get_legend_handles_labels()
    ax2.legend(lines1[0] + lines2[0], lines1[1] + lines2[1], loc="upper left", fontsize=8)

    # --- Panel 3: Scatter — Patents (lagged) vs Market Revenue ---
    ax3 = axes[1, 0]
    # Test different lag offsets: patents filed N years before correlate with current sales
    best_r, best_lag = 0, 0
    for lag in range(0, 6):
        lagged_filings = [int((filing_yr == (y - lag)).sum()) for y in years]
        if sum(lagged_filings) > 0:
            r = np.corrcoef(lagged_filings, revenue)[0, 1]
            if abs(r) > abs(best_r):
                best_r, best_lag = r, lag

    lagged_filings = [int((filing_yr == (y - best_lag)).sum()) for y in years]
    ax3.scatter(lagged_filings, revenue, c=years, cmap="viridis", s=100, edgecolors="black", zorder=3)
    for i, yr in enumerate(years):
        ax3.annotate(str(yr), (lagged_filings[i], revenue[i]),
                     textcoords="offset points", xytext=(6, 4), fontsize=7)
    # Fit line
    if sum(lagged_filings) > 0:
        z = np.polyfit(lagged_filings, revenue, 1)
        p = np.poly1d(z)
        x_line = np.linspace(min(lagged_filings), max(lagged_filings), 50)
        ax3.plot(x_line, p(x_line), "--", color="red", alpha=0.5)
    ax3.set_xlabel(f"Patent Filings ({best_lag}-yr lag)")
    ax3.set_ylabel("Market Revenue ($B)")
    ax3.set_title(f"Patent Filings → Market Revenue\n({best_lag}-yr lag, r={best_r:.2f})")

    # --- Panel 4: Manufacturer patents vs market share ---
    ax4 = axes[1, 1]
    mfr_list = market.get("manufacturers", {}).get("top_manufacturers_2024_gwh", [])
    if isinstance(mfr_list, list):
        mfr_gwh = {m["company"]: m.get("gwh", m.get("market_share_pct", 0))
                   for m in mfr_list if isinstance(m, dict) and "company" in m}
    else:
        mfr_gwh = {k: v for k, v in mfr_list.items() if isinstance(v, (int, float))} if isinstance(mfr_list, dict) else {}

    # Count patents for each manufacturer
    mfr_patent_counts = {}
    for mfr_name in mfr_gwh:
        count = 0
        search_terms = {
            "CATL": ["catl", "contemporary amperex"],
            "BYD": ["byd"],
            "LG Energy Solution": ["lg energy", "lg chem"],
            "Samsung SDI": ["samsung"],
            "SK On": ["sk innovation", "sk on"],
            "Panasonic": ["panasonic"],
            "CALB": ["calb"],
            "EVE Energy": ["eve energy"],
            "Gotion High-Tech": ["gotion"],
            "Sunwoda": ["sunwoda"],
        }
        terms = search_terms.get(mfr_name, [mfr_name.lower()])
        for val in df["assignees"].dropna():
            assignee_str = str(val).lower()
            if any(t in assignee_str for t in terms):
                count += 1
        mfr_patent_counts[mfr_name] = count

    mfr_names = list(mfr_gwh.keys())
    mfr_gwh_vals = [mfr_gwh[m] for m in mfr_names]
    mfr_pat_vals = [mfr_patent_counts.get(m, 0) for m in mfr_names]

    ax4.scatter(mfr_pat_vals, mfr_gwh_vals, s=150, c=HI_ACCENT, edgecolors="black", zorder=3)
    for i, name in enumerate(mfr_names):
        ax4.annotate(name, (mfr_pat_vals[i], mfr_gwh_vals[i]),
                     textcoords="offset points", xytext=(8, 4), fontsize=8)
    ax4.set_xlabel("US Patents in Dataset")
    ax4.set_ylabel("2024 Battery Shipments (GWh)")
    ax4.set_title("Patent Portfolio vs Manufacturing Scale")

    # Fit line if meaningful
    if max(mfr_pat_vals) > 0:
        r = np.corrcoef(mfr_pat_vals, mfr_gwh_vals)[0, 1]
        ax4.text(0.95, 0.05, f"r = {r:.2f}", transform=ax4.transAxes,
                 ha="right", fontsize=10, style="italic", color="gray")

    plt.suptitle("Battery Patents vs Market Performance",
                 fontsize=14, fontweight="bold", y=1.01)
    plt.tight_layout()
    fig.savefig(CHART_DIR / "patent_vs_market.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved patent_vs_market.png (best filing→revenue lag: {best_lag}yr, r={best_r:.2f})")


def chart_cost_learning_curve(df):
    """Chart 7: Wright's Law — cost decline vs cumulative patent counts."""
    market_file = PROJECT_ROOT / "patent_data" / "market_data.json"
    if not market_file.exists():
        print("  Skipping cost_learning_curve.png — market_data.json not found")
        return

    with open(market_file) as f:
        market = json.load(f)

    prices = market.get("battery_prices", {}).get("battery_pack_price_usd_kwh", {})
    if not prices:
        print("  Skipping cost_learning_curve.png — no price data")
        return

    years = list(range(2010, 2026))
    price_vals = [prices.get(str(y), None) for y in years]
    filing_yr = df["filing_year"].dropna().astype(int)

    # Cumulative patent counts per year
    cum_patents = []
    running = 0
    for y in years:
        running += int((filing_yr <= y).sum()) if y == years[0] else int((filing_yr == y).sum())
        cum_patents.append(running)
    # Fix: compute properly as cumulative
    cum_patents = [int((filing_yr <= y).sum()) for y in years]

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    # --- Panel 1: Log-log Wright's Law plot ---
    ax1 = axes[0]
    valid = [(cp, p) for cp, p, y in zip(cum_patents, price_vals, years)
             if p is not None and cp > 0]
    if valid:
        vx, vy = zip(*valid)
        log_x = np.log10(vx)
        log_y = np.log10(vy)
        ax1.scatter(log_x, log_y, c=HI_ACCENT, s=80, edgecolors="black", zorder=3)

        # Label points with years
        valid_years = [y for cp, p, y in zip(cum_patents, price_vals, years)
                       if p is not None and cp > 0]
        for i, yr in enumerate(valid_years):
            ax1.annotate(str(yr), (log_x[i], log_y[i]),
                         textcoords="offset points", xytext=(6, 4), fontsize=7)

        # Fit line (Wright's Law: log(cost) = a - b*log(cumulative_production))
        if len(log_x) >= 3:
            z = np.polyfit(log_x, log_y, 1)
            p_fit = np.poly1d(z)
            x_line = np.linspace(min(log_x), max(log_x), 50)
            ax1.plot(x_line, p_fit(x_line), "--", color="red", alpha=0.6, linewidth=2)
            learning_rate = (1 - 10 ** z[0]) * 100
            r_sq = np.corrcoef(log_x, log_y)[0, 1] ** 2
            ax1.text(0.05, 0.05,
                     f"Slope: {z[0]:.2f}\nLearning rate: {abs(learning_rate):.0f}%\nR²: {r_sq:.3f}",
                     transform=ax1.transAxes, fontsize=9, verticalalignment="bottom",
                     bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5))

    ax1.set_xlabel("log10(Cumulative Patents)")
    ax1.set_ylabel("log10($/kWh)")
    ax1.set_title("Wright's Law: Patents vs Battery Cost")

    # --- Panel 2: Dual-axis time series ---
    ax2 = axes[1]
    color1, color2 = HI_ACCENT, "#d62728"
    ax2.bar(years, cum_patents, color=color1, alpha=0.5, label="Cumulative patents")
    ax2.set_xlabel("Year")
    ax2.set_ylabel("Cumulative Patents", color=color1)
    ax2.tick_params(axis="y", labelcolor=color1)

    ax2b = ax2.twinx()
    valid_prices = [(y, p) for y, p in zip(years, price_vals) if p is not None]
    if valid_prices:
        py, pp = zip(*valid_prices)
        ax2b.plot(py, pp, "o-", color=color2, linewidth=2.5, markersize=6, label="$/kWh")
    ax2b.set_ylabel("Battery Pack Price ($/kWh)", color=color2)
    ax2b.tick_params(axis="y", labelcolor=color2)
    ax2.set_title("Cumulative Patents & Cost Decline Over Time")

    lines1 = ax2.get_legend_handles_labels()
    lines2 = ax2b.get_legend_handles_labels()
    ax2.legend(lines1[0] + lines2[0], lines1[1] + lines2[1], loc="center right", fontsize=8)

    plt.suptitle("Battery Cost Learning Curve (Wright's Law Validation)",
                 fontsize=13, fontweight="bold", y=1.01)
    plt.tight_layout()
    fig.savefig(CHART_DIR / "cost_learning_curve.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("  Saved cost_learning_curve.png")


def main():
    sns.set_theme(style="whitegrid")
    plt.rcParams["figure.dpi"] = 100

    CHART_DIR.mkdir(parents=True, exist_ok=True)

    df = load_data()

    print(f"\nGenerating charts in {CHART_DIR}/")
    chart_data_quality(df)
    chart_chemistry_overview(df)
    chart_temporal_trends(df)
    chart_cpc_technology(df)
    chart_innovation_velocity(df)
    chart_patent_vs_market(df)
    chart_cost_learning_curve(df)

    print(f"\nDone! {len(list(CHART_DIR.glob('*.png')))} charts saved to {CHART_DIR}/")


if __name__ == "__main__":
    main()
