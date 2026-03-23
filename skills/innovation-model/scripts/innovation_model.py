#!/usr/bin/env python3
"""
Innovation Model — Patent→Market Forecasting with Autoresearch Validation

This is the EDITABLE FILE in the autoresearch loop. The agent modifies the
EDITABLE SECTION to improve forecasting accuracy (minimize MAPE).

Usage:
    python3 skills/innovation-model/scripts/innovation_model.py              # Full run
    python3 skills/innovation-model/scripts/innovation_model.py --backtest   # Backtest only (for autoresearch)
    python3 skills/innovation-model/scripts/innovation_model.py --show-results  # View experiment history

Evaluation metric: MAPE (Mean Absolute Percentage Error) against real market data.
"""

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# --- Project paths ---
PROJECT_ROOT = Path(__file__).resolve().parents[3]
PATENT_CSV = PROJECT_ROOT / "patent_data" / "enrichment" / "enriched_all_patents.csv"
MARKET_JSON = PROJECT_ROOT / "patent_data" / "market_data.json"
SCURVE_JSON = PROJECT_ROOT / "patent_data" / "trends" / "scurve_results.json"
OUTPUT_DIR = PROJECT_ROOT / "patent_data" / "trends"
RESULTS_TSV = Path(__file__).resolve().parent.parent / "results.tsv"


# =====================================================================
# FIXED SECTION — DO NOT MODIFY (data loading & evaluation)
# =====================================================================

def load_market_data():
    """Load real market data for backtesting. DO NOT MODIFY."""
    with open(MARKET_JSON) as f:
        raw = json.load(f)
    market = {}
    for key, series in raw.items():
        if isinstance(series, dict) and "description" in series:
            years = {int(k): float(v) for k, v in series.items() if k.isdigit()}
            if years:
                market[key] = years
    return market


def load_patent_features():
    """Load and aggregate patent features by year. DO NOT MODIFY the loading logic."""
    df = pd.read_csv(PATENT_CSV, low_memory=False)

    # Parse filing year
    for col in ["filing_date", "publication_date", "grant_date"]:
        if col in df.columns:
            df["_yr"] = pd.to_datetime(df[col], errors="coerce").dt.year
            if df["_yr"].notna().sum() > len(df) * 0.3:
                df["filing_year"] = df["_yr"]
                break

    df = df.dropna(subset=["filing_year", "chemistry"])
    df["filing_year"] = df["filing_year"].astype(int)
    df = df[(df["filing_year"] >= 1990) & (df["filing_year"] <= 2025)]

    # --- Aggregate features by year ---
    features = {}
    for year in range(1990, 2026):
        yr_data = df[df["filing_year"] == year]
        yr_features = {
            "year": year,
            "total_filings": len(yr_data),
        }
        # Per-chemistry counts
        for chem in df["chemistry"].unique():
            if chem != "other":
                yr_features[f"filings_{chem}"] = len(yr_data[yr_data["chemistry"] == chem])

        # Assignee concentration (Herfindahl index)
        if "assignees" in yr_data.columns and len(yr_data) > 0:
            assignee_counts = yr_data["assignees"].dropna().value_counts()
            if len(assignee_counts) > 0:
                shares = assignee_counts / assignee_counts.sum()
                yr_features["herfindahl"] = float((shares ** 2).sum())
            else:
                yr_features["herfindahl"] = 1.0
        else:
            yr_features["herfindahl"] = 1.0

        # CPC diversity
        if "cpc_classifications" in yr_data.columns:
            unique_cpcs = yr_data["cpc_classifications"].dropna().str.split(";").explode().str.strip().nunique()
            yr_features["cpc_diversity"] = unique_cpcs
        else:
            yr_features["cpc_diversity"] = 0

        # Claims complexity (mean claims count)
        if "claims_count" in yr_data.columns:
            claims = pd.to_numeric(yr_data["claims_count"], errors="coerce").dropna()
            yr_features["avg_claims"] = float(claims.mean()) if len(claims) > 0 else 0
        else:
            yr_features["avg_claims"] = 0

        features[year] = yr_features

    # Load S-curve results if available
    scurve_data = {}
    if SCURVE_JSON.exists():
        with open(SCURVE_JSON) as f:
            scurve_data = json.load(f).get("chemistries", {})

    return features, scurve_data


def mape(actual, predicted):
    """Mean Absolute Percentage Error. DO NOT MODIFY."""
    actual = np.array(actual, dtype=float)
    predicted = np.array(predicted, dtype=float)
    mask = actual != 0
    if mask.sum() == 0:
        return float("inf")
    return float(np.mean(np.abs((actual[mask] - predicted[mask]) / actual[mask])) * 100)


def backtest(predict_func, features, market_data, train_start=2015, train_end=2023):
    """
    Walk-forward backtest. DO NOT MODIFY.

    For each year Y from train_start+1 to train_end:
      - Give the model features up to year Y-1
      - Ask it to predict market metrics for year Y
      - Compare to actual market data

    Returns overall MAPE across all metrics and years.
    """
    all_actual = []
    all_predicted = []
    per_year = {}

    for target_year in range(train_start + 1, train_end + 1):
        # Features available to the model (up to target_year - 1)
        available_features = {y: f for y, f in features.items() if y < target_year}
        predictions = predict_func(available_features, target_year)

        year_actual = []
        year_pred = []

        for metric, year_values in market_data.items():
            if target_year in year_values and metric in predictions:
                actual_val = year_values[target_year]
                pred_val = predictions[metric]
                all_actual.append(actual_val)
                all_predicted.append(pred_val)
                year_actual.append(actual_val)
                year_pred.append(pred_val)

        if year_actual:
            per_year[target_year] = {
                "mape": mape(year_actual, year_pred),
                "n_metrics": len(year_actual),
            }

    overall_mape = mape(all_actual, all_predicted)
    return overall_mape, per_year


# =====================================================================
# === EDITABLE SECTION === (modify this to improve MAPE)
# =====================================================================

# --- Configuration (tune these) ---
CONFIG = {
    "lag_years": 3,                    # Years between patent signal and market response
    "chemistry_weights": {             # How much each chemistry contributes
        "li-ion": 1.0,
        "solid-state": 0.3,
        "sodium-ion": 0.2,
        "lithium-sulfur": 0.15,
        "flow-battery": 0.05,
        "lithium-air": 0.05,
        "lead-acid": 0.02,
        "zinc-ion": 0.01,
    },
    "use_log_transform": True,         # Log-transform patent counts
    "smoothing_window": 3,             # Rolling average window (years)
    "use_acceleration": False,         # Include year-over-year change
    "use_herfindahl": False,           # Include assignee concentration
    "use_cpc_diversity": False,        # Include CPC diversity
    "default_growth_rate": 1.34,       # Default YoY growth rate for 1-point case
}


def compute_patent_signal(features, target_year):
    """
    Compute a composite patent signal for a target year.
    Uses patent data from (target_year - lag) with configured weights.

    EDITABLE: Modify this to improve forecasting accuracy.
    """
    lag = CONFIG["lag_years"]
    signal_year = target_year - lag

    # Get features for the signal year and surrounding window
    window = CONFIG["smoothing_window"]
    signal_values = []

    for y in range(signal_year - window + 1, signal_year + 1):
        if y in features:
            yr_f = features[y]
            # Weighted sum of chemistry filings
            weighted_sum = 0
            for chem, weight in CONFIG["chemistry_weights"].items():
                col = f"filings_{chem}"
                if col in yr_f:
                    weighted_sum += yr_f[col] * weight
            signal_values.append(weighted_sum)

    if not signal_values:
        return None

    signal = np.mean(signal_values)

    if CONFIG["use_log_transform"] and signal > 0:
        signal = np.log1p(signal)

    return float(signal)


def predict_market(available_features, target_year):
    """
    Predict market metrics for target_year using patent features.
    Strategy: weighted exponential fit on log(market) vs year,
    blended with growth-rate extrapolation and patent signal adjustment.

    EDITABLE: Modify this to improve MAPE.
    """
    # Load actual market data
    market_actuals = load_market_data()

    # Compute patent signal adjustment factor
    signal = compute_patent_signal(available_features, target_year)
    prev_signal = compute_patent_signal(available_features, target_year - 1)
    patent_adj = 1.0
    if signal is not None and prev_signal is not None and prev_signal > 0:
        signal_growth = (signal - prev_signal) / prev_signal
        patent_adj = 1.0 + 0.10 * signal_growth  # small adjustment

    predictions = {}
    for metric, year_values in market_actuals.items():
        past_years = sorted([y for y in year_values.keys() if y < target_year])

        if len(past_years) >= 2:
            # Fit exponential: log(market) = a + b * (year - 2015)
            xs = np.array([y - 2015 for y in past_years])
            ys = np.log(np.array([year_values[y] for y in past_years]))

            # Weighted least squares - exponential recency weighting
            weights = np.array([np.exp(0.5 * (y - past_years[0])) for y in past_years])
            W = np.diag(weights)
            A = np.vstack([xs, np.ones(len(xs))]).T
            AW = A.T @ W
            coeffs = np.linalg.solve(AW @ A, AW @ ys)
            b, a = coeffs

            x_target = target_year - 2015
            pred_exp = np.exp(a + b * x_target)

            # Also compute growth-rate extrapolation from last value
            last_val = year_values[past_years[-1]]
            if len(past_years) >= 2:
                second_last = year_values[past_years[-2]]
                recent_growth = last_val / second_last if second_last > 0 else CONFIG["default_growth_rate"]
            else:
                recent_growth = CONFIG["default_growth_rate"]
            pred_growth = last_val * recent_growth

            # Blend: weight exp fit more as we get more data points
            n = len(past_years)
            exp_weight = min(n / 5.0, 0.75)  # cap at 0.75
            pred = (exp_weight * pred_exp + (1 - exp_weight) * pred_growth) * patent_adj
            predictions[metric] = float(max(pred, 0))
        elif len(past_years) == 1:
            # Use default growth rate for 1-point case
            last_val = year_values[past_years[0]]
            predictions[metric] = float(last_val * CONFIG["default_growth_rate"])

    return predictions


# === END EDITABLE SECTION ===


# =====================================================================
# CLI & Experiment Runner
# =====================================================================

def show_results():
    """Display experiment history."""
    if not RESULTS_TSV.exists():
        print("No experiments yet. Run --backtest to establish a baseline.")
        return
    print("\n=== Experiment History ===\n")
    df = pd.read_csv(RESULTS_TSV, sep="\t")
    print(df.to_string(index=False))
    print(f"\nTotal experiments: {len(df)}")
    kept = df[df["status"] == "keep"]
    if len(kept) > 0:
        print(f"Best MAPE: {kept['mape'].min():.2f}%")
        print(f"Current MAPE: {kept.iloc[-1]['mape']:.2f}%")


def run_autoresearch(features, market_data, iterations=20, focus=None):
    """
    Run the autoresearch loop. This is called by the agent following program.md.
    For now, runs a single backtest and reports the baseline.
    The AI agent handles the edit→test→keep/discard loop via program.md instructions.
    """
    print("=" * 60)
    print("AUTORESEARCH MODE")
    print("=" * 60)
    print(f"\nIterations requested: {iterations}")
    if focus:
        print(f"Focus area: {focus}")
    print("\nEstablishing baseline...")

    overall_mape, per_year = backtest(predict_market, features, market_data)
    print(f"\nMAPE: {overall_mape:.2f}")
    print("\nPer-year breakdown:")
    for year, info in sorted(per_year.items()):
        print(f"  {year}: MAPE={info['mape']:.1f}% ({info['n_metrics']} metrics)")

    print(f"\nBaseline established: MAPE = {overall_mape:.2f}%")
    print("\nThe AI agent should now follow program.md to iterate:")
    print("  1. Modify the EDITABLE SECTION above")
    print("  2. Git commit the change")
    print("  3. Run: python3 skills/innovation-model/scripts/innovation_model.py --backtest")
    print("  4. Keep if MAPE improved, revert if not")
    print(f"  5. Repeat up to {iterations} times")

    # Initialize results.tsv if it doesn't exist
    if not RESULTS_TSV.exists():
        RESULTS_TSV.write_text("commit\tmape\tstatus\tdescription\n")
        print(f"\nCreated: {RESULTS_TSV}")

    return overall_mape


def main():
    parser = argparse.ArgumentParser(description="Innovation Model — Patent→Market Forecasting")
    parser.add_argument("--backtest", action="store_true", help="Run backtest only (for autoresearch loop)")
    parser.add_argument("--autoresearch", action="store_true", help="Start autoresearch loop")
    parser.add_argument("--iterations", type=int, default=20, help="Number of autoresearch iterations")
    parser.add_argument("--focus", type=str, choices=["lag-optimization", "chemistry-weights", "feature-engineering"],
                        help="Focus area for autoresearch")
    parser.add_argument("--show-results", action="store_true", help="Show experiment history")
    parser.add_argument("--output-dir", type=str, default=str(OUTPUT_DIR))
    args = parser.parse_args()

    if args.show_results:
        show_results()
        return

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading data...")
    features, scurve_data = load_patent_features()
    market_data = load_market_data()
    print(f"  Patent features: {len(features)} years")
    print(f"  Market metrics: {list(market_data.keys())}")

    if args.autoresearch:
        run_autoresearch(features, market_data, args.iterations, args.focus)
        return

    # Run backtest
    overall_mape, per_year = backtest(predict_market, features, market_data)

    # Print in format that autoresearch loop can parse
    print(f"\nMAPE: {overall_mape:.2f}")

    if not args.backtest:
        # Full run: also show details and save results
        print(f"\nOverall MAPE: {overall_mape:.2f}%\n")
        print("Per-year breakdown:")
        for year, info in sorted(per_year.items()):
            print(f"  {year}: MAPE={info['mape']:.1f}% ({info['n_metrics']} metrics)")

        # Show predictions for the latest year
        print("\n2024 Predictions vs Actual:")
        predictions = predict_market(features, 2024)
        for metric, year_values in market_data.items():
            if 2024 in year_values and metric in predictions:
                actual = year_values[2024]
                pred = predictions[metric]
                err = abs(actual - pred) / actual * 100
                name = metric.replace("_", " ").title()
                print(f"  {name}: predicted={pred:.1f}, actual={actual:.1f}, error={err:.1f}%")

        # Save model output
        model_output = {
            "overall_mape": overall_mape,
            "per_year": per_year,
            "config": CONFIG,
            "predictions_2024": predictions,
        }
        output_path = output_dir / "model_output.json"
        with open(output_path, "w") as f:
            json.dump(model_output, f, indent=2, default=str)
        print(f"\nSaved: {output_path}")


if __name__ == "__main__":
    main()
