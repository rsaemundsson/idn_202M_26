#!/usr/bin/env python3
"""
Patent S-Curve Fitting & Technology Lifecycle Detection

Fits logistic, Gompertz, and Bass diffusion models to battery patent filing
data by chemistry type. Detects innovation lifecycle stages and correlates
patent trends with market data.

Usage:
    python3 skills/patent-trends/scripts/fit_scurves.py
    python3 skills/patent-trends/scripts/fit_scurves.py --chemistry solid-state
    python3 skills/patent-trends/scripts/fit_scurves.py --compare-all
    python3 skills/patent-trends/scripts/fit_scurves.py --market-correlation
"""

import argparse
import json
import os
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

warnings.filterwarnings("ignore", category=RuntimeWarning)

# --- Project paths ---
PROJECT_ROOT = Path(__file__).resolve().parents[3]
PATENT_CSV = PROJECT_ROOT / "patent_data" / "enrichment" / "enriched_all_patents.csv"
MARKET_JSON = PROJECT_ROOT / "patent_data" / "market_data.json"
OUTPUT_DIR = PROJECT_ROOT / "patent_data" / "trends"


# =====================================================================
# S-Curve Model Definitions
# =====================================================================

def logistic(t, K, b, t_m):
    """Logistic S-curve: symmetric inflection at K/2."""
    return K / (1.0 + np.exp(-b * (t - t_m)))


def gompertz(t, K, a, b):
    """Gompertz S-curve: asymmetric, inflection at K/e (~36.8% of K)."""
    return K * np.exp(-a * np.exp(-b * t))


def bass_cumulative(t, m, p, q):
    """Bass diffusion model (cumulative adoption)."""
    exp_term = np.exp(-(p + q) * t)
    denom = 1.0 + (q / max(p, 1e-10)) * exp_term
    return m * (1.0 - exp_term) / denom


# =====================================================================
# Bayesian S-Curve Estimation
# =====================================================================

# Domain-informed priors for K, calibrated from:
# - Completed paradigms: NiMH (~600), NiCd (~375), lead-acid (~1,050)
# - Active paradigms: fuel-cell (~40K), li-ion (~39K), battery-system (~27K)
# - Lens.org total battery patent universe: ~245K+
# - Market analyst estimates for technology adoption ceilings
#
# Prior format: {"K_mu_log": log(median K), "K_sigma_log": spread,
#                "b_mu": growth rate center, "b_sigma": growth rate spread}
BAYESIAN_PRIORS = {
    # Li-ion: dominant paradigm. Analogous to fuel-cell in scale.
    # Currently ~39K patents. Prior median ~80K, allowing 30K-250K (2 sigma).
    "li-ion": {"K_mu_log": np.log(80_000), "K_sigma_log": 0.6,
               "b_mu": 0.18, "b_sigma": 0.08},
    # Solid-state: sub-paradigm within li-ion. Currently ~2K.
    # Prior median ~8K, allowing 2K-30K. Wider uncertainty — emergence phase.
    "solid-state": {"K_mu_log": np.log(8_000), "K_sigma_log": 0.7,
                    "b_mu": 0.15, "b_sigma": 0.10},
    # Sodium-ion: niche competing paradigm. Currently ~500.
    # Analogy: NiMH plateaued at ~600. But Na-ion has industrial backing (CATL).
    # Prior median ~3K, allowing 500-15K.
    "sodium-ion": {"K_mu_log": np.log(3_000), "K_sigma_log": 0.8,
                   "b_mu": 0.12, "b_sigma": 0.08},
    # Li-Sulfur: beyond-li-ion conversion chemistry. Currently ~3.6K.
    # Niche with major technical barriers. Prior median ~6K, allowing 3K-15K.
    "lithium-sulfur": {"K_mu_log": np.log(6_000), "K_sigma_log": 0.5,
                       "b_mu": 0.15, "b_sigma": 0.06},
    # Default prior for other chemistries
    "_default": {"K_mu_log": np.log(5_000), "K_sigma_log": 0.8,
                 "b_mu": 0.15, "b_sigma": 0.10},
}


def fit_bayesian_logistic(t, y_cumulative, chemistry_name, n_walkers=32, n_steps=4000,
                          n_burn=1500):
    """Bayesian logistic S-curve fit using MCMC (emcee).

    Uses domain-informed priors on K to regularise the carrying capacity estimate.
    Returns posterior summaries and forecast samples.

    Parameters
    ----------
    t : array — filing years (absolute)
    y_cumulative : array — cumulative patent counts
    chemistry_name : str — used to select prior
    n_walkers : int — MCMC ensemble size
    n_steps : int — total MCMC steps
    n_burn : int — burn-in steps to discard

    Returns
    -------
    dict with posterior summaries, or None if sampling fails.
    """
    try:
        import emcee
    except ImportError:
        print("  emcee not installed — skipping Bayesian fit")
        return None

    priors = BAYESIAN_PRIORS.get(chemistry_name, BAYESIAN_PRIORS["_default"])
    t_centered = t - t[0]
    n_data = len(y_cumulative)
    current_max = y_cumulative[-1]

    # --- Log-prior ---
    def log_prior(theta):
        K, b, t_m, sigma = theta
        if K <= 0 or b <= 0 or sigma <= 0:
            return -np.inf
        # K: log-normal prior
        lp_K = -0.5 * ((np.log(K) - priors["K_mu_log"]) / priors["K_sigma_log"]) ** 2
        # b: truncated normal (positive)
        lp_b = -0.5 * ((b - priors["b_mu"]) / priors["b_sigma"]) ** 2
        # t_m: broad uniform — inflection can be past or future, but not absurd
        if t_m < -10 or t_m > t_centered[-1] + 50:
            return -np.inf
        lp_tm = 0.0  # uniform within bounds
        # sigma (noise): broad half-cauchy
        lp_sigma = -np.log(1 + (sigma / (current_max * 0.1)) ** 2)
        return lp_K + lp_b + lp_tm + lp_sigma

    # --- Log-likelihood (Gaussian errors on cumulative counts) ---
    def log_likelihood(theta):
        K, b, t_m, sigma = theta
        try:
            y_pred = logistic(t_centered, K, b, t_m)
        except (OverflowError, FloatingPointError):
            return -np.inf
        if np.any(~np.isfinite(y_pred)):
            return -np.inf
        return -0.5 * np.sum(((y_cumulative - y_pred) / sigma) ** 2) - n_data * np.log(sigma)

    def log_posterior(theta):
        lp = log_prior(theta)
        if not np.isfinite(lp):
            return -np.inf
        ll = log_likelihood(theta)
        if not np.isfinite(ll):
            return -np.inf
        return lp + ll

    # --- Initialise walkers near MLE ---
    # First get a rough MLE to seed the walkers
    try:
        from scipy.optimize import curve_fit
        t_m_guess = t_centered[len(t_centered) // 2]
        popt, _ = curve_fit(
            logistic, t_centered, y_cumulative,
            p0=[current_max * 1.5, 0.2, t_m_guess],
            bounds=([current_max * 0.3, 0.01, 0], [current_max * 10, 3.0, t_centered[-1] * 2]),
            maxfev=10000,
        )
        K0, b0, tm0 = popt
    except Exception:
        K0 = np.exp(priors["K_mu_log"])
        b0 = priors["b_mu"]
        tm0 = t_centered[-1] * 0.6

    sigma0 = np.std(y_cumulative - logistic(t_centered, K0, b0, tm0))
    sigma0 = max(sigma0, 1.0)

    ndim = 4
    rng = np.random.default_rng(42)
    p0 = np.array([
        K0 * (1 + 0.1 * rng.standard_normal(n_walkers)),
        b0 * (1 + 0.1 * np.abs(rng.standard_normal(n_walkers))),
        tm0 * (1 + 0.05 * rng.standard_normal(n_walkers)),
        sigma0 * (1 + 0.1 * np.abs(rng.standard_normal(n_walkers))),
    ]).T

    # Ensure all initial positions have finite posterior
    for i in range(n_walkers):
        attempts = 0
        while not np.isfinite(log_posterior(p0[i])) and attempts < 100:
            p0[i] = [
                K0 * np.exp(0.2 * rng.standard_normal()),
                b0 * np.exp(0.2 * rng.standard_normal()),
                tm0 + 2 * rng.standard_normal(),
                sigma0 * np.exp(0.2 * rng.standard_normal()),
            ]
            attempts += 1

    # --- Run MCMC ---
    sampler = emcee.EnsembleSampler(n_walkers, ndim, log_posterior)
    try:
        sampler.run_mcmc(p0, n_steps, progress=False)
    except Exception as e:
        print(f"  MCMC failed for {chemistry_name}: {e}")
        return None

    # Discard burn-in, thin by autocorrelation
    try:
        tau = sampler.get_autocorr_time(quiet=True)
        thin = max(1, int(np.mean(tau) / 2))
    except Exception:
        thin = 5
    samples = sampler.get_chain(discard=n_burn, thin=thin, flat=True)

    if len(samples) < 100:
        print(f"  Too few samples for {chemistry_name} ({len(samples)})")
        return None

    K_samples = samples[:, 0]
    b_samples = samples[:, 1]
    tm_samples = samples[:, 2]

    # --- Posterior summaries ---
    def summarise(arr, name):
        return {
            "median": float(np.median(arr)),
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr)),
            "ci_5": float(np.percentile(arr, 5)),
            "ci_95": float(np.percentile(arr, 95)),
        }

    result = {
        "method": "bayesian_mcmc",
        "prior": {k: float(v) if isinstance(v, (int, float, np.floating)) else v
                  for k, v in priors.items()},
        "n_samples": len(samples),
        "K": summarise(K_samples, "K"),
        "b": summarise(b_samples, "b"),
        "t_m_offset": summarise(tm_samples, "t_m"),
        "t_m_absolute": summarise(tm_samples + t[0], "t_m_abs"),
    }

    # --- Posterior predictive forecast ---
    forecast_years = np.arange(t[-1] + 1, t[-1] + 11)  # 10 years ahead
    fc_centered = forecast_years - t[0]
    n_fc = len(forecast_years)

    # Use a subsample for forecast (max 500 draws)
    idx = rng.choice(len(samples), size=min(500, len(samples)), replace=False)
    fc_samples = np.zeros((len(idx), n_fc))
    for i, j in enumerate(idx):
        K_s, b_s, tm_s = samples[j, :3]
        fc_samples[i] = logistic(fc_centered, K_s, b_s, tm_s)

    result["forecast"] = {
        "years": forecast_years.tolist(),
        "median": np.median(fc_samples, axis=0).tolist(),
        "ci_5": np.percentile(fc_samples, 5, axis=0).tolist(),
        "ci_95": np.percentile(fc_samples, 95, axis=0).tolist(),
        "ci_25": np.percentile(fc_samples, 25, axis=0).tolist(),
        "ci_75": np.percentile(fc_samples, 75, axis=0).tolist(),
    }

    # --- Posterior predictive on historical data (for R² equivalent) ---
    hist_centered = t_centered
    hist_samples = np.zeros((len(idx), len(hist_centered)))
    for i, j in enumerate(idx):
        K_s, b_s, tm_s = samples[j, :3]
        hist_samples[i] = logistic(hist_centered, K_s, b_s, tm_s)
    y_pred_median = np.median(hist_samples, axis=0)
    ss_res = np.sum((y_cumulative - y_pred_median) ** 2)
    ss_tot = np.sum((y_cumulative - np.mean(y_cumulative)) ** 2)
    result["r_squared_posterior"] = float(1 - ss_res / max(ss_tot, 1e-10))
    result["y_pred_median"] = y_pred_median.tolist()

    return result


# =====================================================================
# Data Loading
# =====================================================================

def load_patent_data(csv_path=PATENT_CSV):
    """Load enriched patent CSV and parse filing years."""
    df = pd.read_csv(csv_path, low_memory=False)
    # Parse filing year from filing_date or publication_date
    for date_col in ["filing_date", "publication_date"]:
        if date_col in df.columns:
            df["_year"] = pd.to_datetime(df[date_col], errors="coerce").dt.year
            if df["_year"].notna().sum() > len(df) * 0.3:
                df["filing_year"] = df["_year"]
                break
    # Fallback: try extracting year from grant_date
    if "filing_year" not in df.columns or df["filing_year"].isna().all():
        df["filing_year"] = pd.to_datetime(df["grant_date"], errors="coerce").dt.year
    df = df.dropna(subset=["filing_year", "chemistry"])
    df["filing_year"] = df["filing_year"].astype(int)
    # Filter reasonable year range
    df = df[(df["filing_year"] >= 1990) & (df["filing_year"] <= 2025)]
    return df


def load_market_data(json_path=MARKET_JSON):
    """Load market data JSON."""
    with open(json_path) as f:
        return json.load(f)


def aggregate_by_chemistry(df, min_patents=20, min_years=5):
    """Group patents by chemistry and filing year, compute cumulative counts."""
    chemistries = {}
    for chem, group in df.groupby("chemistry"):
        if chem == "other":
            continue  # Skip unclassified
        yearly = group.groupby("filing_year").size().reset_index(name="count")
        yearly = yearly.sort_values("filing_year")
        if yearly["count"].sum() < min_patents or len(yearly) < min_years:
            continue
        # Fill missing years with 0
        full_range = pd.DataFrame(
            {"filing_year": range(yearly["filing_year"].min(), yearly["filing_year"].max() + 1)}
        )
        yearly = full_range.merge(yearly, on="filing_year", how="left").fillna(0)
        yearly["count"] = yearly["count"].astype(int)
        yearly["cumulative"] = yearly["count"].cumsum()
        chemistries[chem] = yearly
    return chemistries


# =====================================================================
# Industry Classification
# =====================================================================

# CPC-based industry mapping (most reliable — examiner-assigned codes)
CPC_INDUSTRY_MAP = {
    "B60L": "EV/Transport",
    "B60K": "EV/Transport",
    "B60W": "EV/Transport",
    "H04M": "Consumer Electronics",
    "H04W": "Consumer Electronics",
    "H04B": "Consumer Electronics",
    "H05K": "Consumer Electronics",
    "G06F": "Consumer Electronics",
    "A61B": "Medical",
    "A61N": "Medical",
    "A61M": "Medical",
    "B64": "Aerospace",
    "H02J": "Grid/Stationary",
    "F03D": "Grid/Stationary",
    "B25F": "Tools/Industrial",
    "B25B": "Tools/Industrial",
}

# Keyword-based industry fallback (applied to title + abstract)
INDUSTRY_KEYWORDS = {
    "EV/Transport": [
        "vehicle", "automotive", "car ", "electric vehicle", " ev ", "driving",
        "traction", "powertrain", "charging station", "onboard",
    ],
    "Consumer Electronics": [
        "phone", "mobile", "portable", "laptop", "wearable", "consumer",
        "smartphone", "tablet", "notebook", "electronic device",
    ],
    "Grid/Stationary": [
        "grid", "stationary", "power station", "energy storage system",
        "utility", "renewable", "wind farm", "solar storage", "microgrid",
        "load leveling", "peak shaving",
    ],
    "Medical": [
        "medical", "implant", "biomedical", "pacemaker", "hearing aid",
        "prosthe", "surgical",
    ],
    "Aerospace": [
        "aerospace", "aircraft", "satellite", "space", "drone", "uav",
        "unmanned aerial",
    ],
    "Tools/Industrial": [
        "power tool", "forklift", "industrial", "warehouse", "robot",
    ],
}


def classify_industry(row):
    """Classify a patent's target industry using CPC codes then keyword fallback."""
    # Try CPC codes first (highest confidence)
    cpcs = str(row.get("cpc_classifications", ""))
    if cpcs and cpcs != "nan":
        for cpc_prefix, industry in CPC_INDUSTRY_MAP.items():
            if cpc_prefix in cpcs:
                return industry

    # Keyword fallback on title + abstract
    text = (str(row.get("title", "")) + " " + str(row.get("abstract", ""))).lower()
    for industry, keywords in INDUSTRY_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            return industry

    return "General/Unspecified"


def add_industry_column(df):
    """Add industry classification column to dataframe."""
    df["industry"] = df.apply(classify_industry, axis=1)
    return df


def aggregate_by_chemistry_and_industry(df, min_patents=15, min_years=4):
    """Group patents by chemistry × industry, compute cumulative counts."""
    groups = {}
    for (chem, ind), group in df.groupby(["chemistry", "industry"]):
        if chem == "other":
            continue
        if ind == "General/Unspecified":
            continue  # Skip unclassified industry for cross-tab analysis
        yearly = group.groupby("filing_year").size().reset_index(name="count")
        yearly = yearly.sort_values("filing_year")
        if yearly["count"].sum() < min_patents or len(yearly) < min_years:
            continue
        full_range = pd.DataFrame(
            {"filing_year": range(yearly["filing_year"].min(), yearly["filing_year"].max() + 1)}
        )
        yearly = full_range.merge(yearly, on="filing_year", how="left").fillna(0)
        yearly["count"] = yearly["count"].astype(int)
        yearly["cumulative"] = yearly["count"].cumsum()
        label = f"{chem} × {ind}"
        groups[label] = yearly
    return groups


# =====================================================================
# Model Fitting
# =====================================================================

def fit_model(model_func, t, y, p0, bounds, model_name):
    """Fit a single model, return params + goodness of fit."""
    try:
        popt, pcov = curve_fit(model_func, t, y, p0=p0, bounds=bounds, maxfev=20000)
        y_pred = model_func(t, *popt)
        residuals = y - y_pred
        ss_res = np.sum(residuals ** 2)
        ss_tot = np.sum((y - np.mean(y)) ** 2)
        r_squared = 1.0 - ss_res / max(ss_tot, 1e-10)
        n = len(y)
        k = len(popt)
        aic = n * np.log(max(ss_res / n, 1e-10)) + 2 * k
        std_err = np.sqrt(np.diag(pcov)) if pcov is not None else np.zeros(k)
        return {
            "model": model_name,
            "params": popt.tolist(),
            "std_err": std_err.tolist(),
            "r_squared": float(r_squared),
            "aic": float(aic),
            "y_pred": y_pred.tolist(),
        }
    except (RuntimeError, ValueError, OverflowError) as e:
        return {"model": model_name, "error": str(e)}


def _exponential(t, a, b):
    """Pure exponential: y = a * exp(b * t). No ceiling — growth never saturates."""
    return a * np.exp(b * t)


def fit_all_models(t, y_cumulative):
    """Fit logistic, Gompertz, Bass, and exponential models; return best by AIC.

    The exponential model acts as a diagnostic baseline: if its AIC is close to
    the logistic, the data has not yet shown saturation behaviour and any
    estimated carrying capacity K is speculative.  In that case we still return
    the logistic as "best" (it nests the exponential) but attach a reliability
    warning so downstream code can flag it.

    K upper bound is capped at 5x observed (was 20x) to prevent unconstrained
    extrapolation on sparse emergence-phase data.
    """
    current_max = y_cumulative[-1]
    K_guess = current_max * 1.5
    K_upper = current_max * 5          # conservative ceiling (was 20x)
    t_centered = t - t[0]

    results = []

    # Logistic
    t_m_guess = t_centered[len(t_centered) // 2]
    res = fit_model(
        logistic, t_centered, y_cumulative,
        p0=[K_guess, 0.3, t_m_guess],
        bounds=([current_max * 0.5, 0.01, 0], [K_upper, 5.0, t_centered[-1] * 2]),
        model_name="logistic",
    )
    if "error" not in res:
        res["params_named"] = {"K": res["params"][0], "b": res["params"][1], "t_m": res["params"][2] + t[0]}
    results.append(res)

    # Gompertz
    res = fit_model(
        gompertz, t_centered, y_cumulative,
        p0=[K_guess, 5.0, 0.2],
        bounds=([current_max * 0.5, 0.1, 0.001], [K_upper, 50.0, 5.0]),
        model_name="gompertz",
    )
    if "error" not in res:
        res["params_named"] = {"K": res["params"][0], "a": res["params"][1], "b": res["params"][2]}
    results.append(res)

    # Bass
    res = fit_model(
        bass_cumulative, t_centered, y_cumulative,
        p0=[K_guess, 0.01, 0.3],
        bounds=([current_max * 0.5, 1e-6, 0.01], [K_upper, 0.5, 2.0]),
        model_name="bass",
    )
    if "error" not in res:
        res["params_named"] = {"m": res["params"][0], "p": res["params"][1], "q": res["params"][2]}
    results.append(res)

    # Exponential baseline (no saturation)
    res = fit_model(
        _exponential, t_centered, y_cumulative,
        p0=[max(y_cumulative[0], 1), 0.1],
        bounds=([0.001, 0.001], [current_max * 2, 2.0]),
        model_name="exponential",
    )
    if "error" not in res:
        res["params_named"] = {"a": res["params"][0], "b_rate": res["params"][1]}
    results.append(res)

    # Select best *saturating* model by AIC (exclude exponential from winner)
    saturating = [r for r in results if "error" not in r and r["model"] != "exponential"]
    if not saturating:
        return None, results
    best = min(saturating, key=lambda r: r["aic"])

    # Diagnostic: is the exponential competitive?
    exp_res = [r for r in results if r.get("model") == "exponential" and "error" not in r]
    if exp_res:
        delta_aic = best["aic"] - exp_res[0]["aic"]
        # Positive means exponential is actually *better* by AIC
        best["_exp_delta_aic"] = float(delta_aic)
        best["_k_identifiable"] = delta_aic < -4  # logistic must beat exp by >4 AIC

    return best, results


def rolling_origin_cv(t, y_cumulative, min_train_years=15, horizon=5):
    """Rolling-origin cross-validation for the logistic model.

    Fits on data up to year T, predicts T+1…T+horizon, measures MAPE.
    Returns average MAPE and per-origin details.
    """
    t_centered = t - t[0]
    current_max = y_cumulative[-1]
    K_upper = current_max * 5
    n = len(t)

    origins = []
    for split in range(min_train_years, n - 1):
        t_train = t_centered[:split]
        y_train = y_cumulative[:split]
        t_test = t_centered[split:min(split + horizon, n)]
        y_test = y_cumulative[split:min(split + horizon, n)]

        train_max = y_train[-1]
        t_m_guess = t_train[len(t_train) // 2]
        try:
            popt, _ = curve_fit(
                logistic, t_train, y_train,
                p0=[train_max * 1.5, 0.3, t_m_guess],
                bounds=([train_max * 0.5, 0.01, 0], [max(train_max * 5, K_upper), 5.0, t_train[-1] * 2]),
                maxfev=20000,
            )
            y_pred = logistic(t_test, *popt)
            mape = np.mean(np.abs((y_test - y_pred) / np.maximum(y_test, 1))) * 100
            origins.append({
                "train_end_year": int(t[split - 1]),
                "horizon": len(t_test),
                "mape": float(mape),
                "K_fitted": float(popt[0]),
            })
        except (RuntimeError, ValueError):
            continue

    if not origins:
        return None
    avg_mape = np.mean([o["mape"] for o in origins])
    k_values = [o["K_fitted"] for o in origins]
    return {
        "avg_mape_pct": float(avg_mape),
        "n_origins": len(origins),
        "K_range": [float(min(k_values)), float(max(k_values))],
        "K_cv": float(np.std(k_values) / np.mean(k_values)) if np.mean(k_values) > 0 else None,
        "origins": origins,
    }


# =====================================================================
# Lifecycle Stage Detection
# =====================================================================

LIFECYCLE_STAGES = [
    (0.10, "emergence"),
    (0.50, "growth"),
    (0.90, "maturity"),
    (1.00, "saturation"),
]


def detect_lifecycle_stage(current_cumulative, K):
    """Determine lifecycle stage based on cumulative patents / K ratio."""
    ratio = current_cumulative / max(K, 1)
    for threshold, stage in LIFECYCLE_STAGES:
        if ratio <= threshold:
            return stage, float(ratio)
    return "saturation", float(ratio)


def estimate_years_to_stage(best_model, t, y_cumulative, target_ratio=0.5):
    """Estimate years until a given lifecycle ratio is reached."""
    if best_model is None:
        return None
    K = best_model["params"][0]  # K or m is always first param
    target = K * target_ratio
    if y_cumulative[-1] >= target:
        return 0  # Already past this stage
    # Simple forward projection
    model_name = best_model["model"]
    t_centered = t - t[0]
    func = {"logistic": logistic, "gompertz": gompertz, "bass": bass_cumulative}[model_name]
    for future_year in range(1, 50):
        t_future = t_centered[-1] + future_year
        y_future = func(t_future, *best_model["params"])
        if y_future >= target:
            return future_year
    return None  # >50 years out


# =====================================================================
# Market Correlation
# =====================================================================

def compute_market_correlation(chemistries, market_data):
    """Cross-correlate patent filing rates with market metrics at various lags."""
    correlations = {}
    market_metrics = {}

    # Extract numeric market series
    for key, series in market_data.items():
        if isinstance(series, dict) and "description" in series:
            years = {int(k): v for k, v in series.items() if k.isdigit()}
            if years:
                market_metrics[key] = years

    # Aggregate all battery patents by year (excluding 'other')
    all_yearly = pd.DataFrame()
    for chem, yearly_df in chemistries.items():
        if all_yearly.empty:
            all_yearly = yearly_df[["filing_year", "count"]].copy()
        else:
            all_yearly = all_yearly.merge(
                yearly_df[["filing_year", "count"]], on="filing_year", how="outer", suffixes=("", f"_{chem}")
            )
    if all_yearly.empty:
        return {}
    all_yearly = all_yearly.fillna(0)
    count_cols = [c for c in all_yearly.columns if c != "filing_year"]
    all_yearly["total_patents"] = all_yearly[count_cols].sum(axis=1)

    for metric_name, year_values in market_metrics.items():
        best_lag = None
        best_corr = -1
        lag_results = []

        for lag in range(0, 11):
            # Patent filings at year Y → market at year Y + lag
            pairs = []
            for year, market_val in year_values.items():
                patent_year = year - lag
                match = all_yearly[all_yearly["filing_year"] == patent_year]
                if not match.empty:
                    pairs.append((match["total_patents"].values[0], market_val))

            if len(pairs) >= 4:
                patent_vals, market_vals = zip(*pairs)
                corr = float(np.corrcoef(patent_vals, market_vals)[0, 1])
                lag_results.append({"lag_years": lag, "correlation": corr, "n_points": len(pairs)})
                if abs(corr) > best_corr:
                    best_corr = abs(corr)
                    best_lag = lag

        correlations[metric_name] = {
            "best_lag_years": best_lag,
            "best_correlation": float(best_corr) if best_lag is not None else None,
            "all_lags": lag_results,
        }

    return correlations


# =====================================================================
# Visualization
# =====================================================================

def plot_scurve_fits(chemistries, results, output_dir):
    """Plot S-curve fits for each chemistry."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not available — skipping plots")
        return

    n_chem = len(results)
    if n_chem == 0:
        return

    cols = min(3, n_chem)
    rows = (n_chem + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(6 * cols, 5 * rows), squeeze=False)

    for idx, (chem, res) in enumerate(results.items()):
        ax = axes[idx // cols][idx % cols]
        yearly = chemistries[chem]
        t = yearly["filing_year"].values
        y = yearly["cumulative"].values

        ax.scatter(t, y, color="#10099F", s=20, zorder=3, label="Actual")

        best = res.get("best_model")
        if best and "y_pred" in best:
            ax.plot(t, best["y_pred"], "r-", linewidth=2, label=f'{best["model"]} (R²={best["r_squared"]:.3f})')

            # Annotate lifecycle stage
            stage = res.get("lifecycle_stage", "unknown")
            ratio = res.get("lifecycle_ratio", 0)
            K = best["params"][0]
            ax.axhline(y=K, color="gray", linestyle="--", alpha=0.5, label=f"K={K:.0f}")
            ax.set_title(f"{chem}\nStage: {stage} ({ratio:.0%} of K)", fontsize=11, fontweight="bold")
        else:
            ax.set_title(f"{chem}\n(fit failed)", fontsize=11)

        ax.set_xlabel("Filing Year")
        ax.set_ylabel("Cumulative Patents")
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    # Hide unused axes
    for idx in range(n_chem, rows * cols):
        axes[idx // cols][idx % cols].set_visible(False)

    plt.tight_layout()
    fig.savefig(output_dir / "scurve_fits.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved: {output_dir / 'scurve_fits.png'}")


def plot_lifecycle_comparison(results, output_dir, filename="lifecycle_comparison.png", title="Battery Technology Lifecycle Stages"):
    """Bar chart comparing lifecycle stages across chemistries."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return

    stage_colors = {"emergence": "#2ecc71", "growth": "#3498db", "maturity": "#f39c12", "saturation": "#e74c3c"}
    chems = list(results.keys())
    ratios = [results[c].get("lifecycle_ratio", 0) for c in chems]
    stages = [results[c].get("lifecycle_stage", "unknown") for c in chems]
    colors = [stage_colors.get(s, "#999") for s in stages]

    fig_height = max(5, len(chems) * 0.45)
    fig, ax = plt.subplots(figsize=(10, fig_height))
    bars = ax.barh(chems, ratios, color=colors, edgecolor="white")
    for bar, stage in zip(bars, stages):
        ax.text(bar.get_width() + 0.01, bar.get_y() + bar.get_height() / 2, stage, va="center", fontsize=9)

    # Stage boundary lines
    for threshold, name in LIFECYCLE_STAGES[:-1]:
        ax.axvline(x=threshold, color="gray", linestyle=":", alpha=0.5)
        ax.text(threshold, len(chems) - 0.5, f"  {name}", fontsize=7, color="gray")

    ax.set_xlabel("Cumulative / Carrying Capacity (K)")
    ax.set_title(title, fontweight="bold")
    ax.set_xlim(0, 1.15)
    plt.tight_layout()
    fig.savefig(output_dir / filename, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved: {output_dir / filename}")


def plot_industry_matrix(results, output_dir):
    """Heatmap of lifecycle stages: chemistry (rows) × industry (columns)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.colors import LinearSegmentedColormap
    except ImportError:
        return

    # Parse "chemistry × industry" labels
    data = {}
    for label, res in results.items():
        if " × " not in label:
            continue
        chem, ind = label.split(" × ", 1)
        if chem not in data:
            data[chem] = {}
        data[chem][ind] = res.get("lifecycle_ratio", 0)

    if not data:
        return

    chemistries = sorted(data.keys())
    industries = sorted({ind for chem_data in data.values() for ind in chem_data})

    matrix = np.full((len(chemistries), len(industries)), np.nan)
    for i, chem in enumerate(chemistries):
        for j, ind in enumerate(industries):
            if ind in data.get(chem, {}):
                matrix[i, j] = data[chem][ind]

    fig, ax = plt.subplots(figsize=(max(8, len(industries) * 1.8), max(5, len(chemistries) * 0.7)))

    cmap = LinearSegmentedColormap.from_list("lifecycle", ["#2ecc71", "#3498db", "#f39c12", "#e74c3c"])
    im = ax.imshow(matrix, cmap=cmap, vmin=0, vmax=1, aspect="auto")

    ax.set_xticks(range(len(industries)))
    ax.set_xticklabels(industries, rotation=30, ha="right", fontsize=10)
    ax.set_yticks(range(len(chemistries)))
    ax.set_yticklabels(chemistries, fontsize=10)

    # Annotate cells
    for i in range(len(chemistries)):
        for j in range(len(industries)):
            val = matrix[i, j]
            if not np.isnan(val):
                stage = "E" if val <= 0.1 else "G" if val <= 0.5 else "M" if val <= 0.9 else "S"
                ax.text(j, i, f"{val:.0%}\n({stage})", ha="center", va="center",
                        fontsize=8, color="white" if val > 0.4 else "black")
            else:
                ax.text(j, i, "—", ha="center", va="center", fontsize=9, color="gray")

    cbar = plt.colorbar(im, ax=ax, shrink=0.8)
    cbar.set_label("Lifecycle Progress (% of K)")

    ax.set_title("Battery Innovation by Chemistry × Industry", fontweight="bold", fontsize=12)
    plt.tight_layout()
    fig.savefig(output_dir / "industry_matrix.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved: {output_dir / 'industry_matrix.png'}")


def plot_market_correlation(correlations, output_dir):
    """Plot patent-market lag correlations."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return

    n_metrics = len(correlations)
    if n_metrics == 0:
        return

    fig, axes = plt.subplots(1, n_metrics, figsize=(6 * n_metrics, 4), squeeze=False)
    for idx, (metric, data) in enumerate(correlations.items()):
        ax = axes[0][idx]
        lags = [r["lag_years"] for r in data["all_lags"]]
        corrs = [r["correlation"] for r in data["all_lags"]]
        ax.bar(lags, corrs, color="#10099F", alpha=0.7)
        if data["best_lag_years"] is not None:
            ax.axvline(x=data["best_lag_years"], color="red", linestyle="--",
                       label=f'Best lag: {data["best_lag_years"]}y (r={data["best_correlation"]:.2f})')
        ax.set_xlabel("Lag (years)")
        ax.set_ylabel("Correlation")
        # Clean up metric name for title
        title = metric.replace("_", " ").replace("global ", "").title()
        ax.set_title(title, fontsize=10)
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    plt.tight_layout()
    fig.savefig(output_dir / "market_correlation.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved: {output_dir / 'market_correlation.png'}")


# =====================================================================
# Report Generation
# =====================================================================

def generate_summary(results, correlations, output_dir):
    """Write a human-readable Markdown summary."""
    lines = ["# Patent Trend Analysis — S-Curve Results\n"]
    lines.append(f"Generated: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M')}\n")

    lines.append("## Technology Lifecycle Stages\n")
    lines.append("| Chemistry | Stage | % of K | Best Model | R² | K (est.) | Inflection Year |")
    lines.append("|-----------|-------|--------|------------|-----|----------|-----------------|")

    for chem, res in sorted(results.items(), key=lambda x: x[1].get("lifecycle_ratio", 0), reverse=True):
        stage = res.get("lifecycle_stage", "—")
        ratio = res.get("lifecycle_ratio", 0)
        best = res.get("best_model")
        if best:
            model_name = best["model"]
            r2 = best["r_squared"]
            K = best["params"][0]
            t_m = best.get("params_named", {}).get("t_m", "—")
            if isinstance(t_m, (int, float)):
                t_m = f"{t_m:.0f}"
            lines.append(f"| {chem} | {stage} | {ratio:.0%} | {model_name} | {r2:.3f} | {K:.0f} | {t_m} |")
        else:
            lines.append(f"| {chem} | {stage} | {ratio:.0%} | — | — | — | — |")

    if correlations:
        lines.append("\n## Patent → Market Correlation\n")
        lines.append("| Market Metric | Best Lag (years) | Correlation |")
        lines.append("|---------------|------------------|-------------|")
        for metric, data in correlations.items():
            name = metric.replace("_", " ").title()
            lag = data.get("best_lag_years", "—")
            corr = data.get("best_correlation", 0)
            lines.append(f"| {name} | {lag} | {corr:.3f} |")

    lines.append("\n## Interpretation\n")
    lines.append("- **Emergence** (0–10% of K): Early-stage technology, few patents, high uncertainty")
    lines.append("- **Growth** (10–50% of K): Technology validated, R&D accelerating, many new entrants")
    lines.append("- **Maturity** (50–90% of K): Incremental improvement, market consolidation")
    lines.append("- **Saturation** (>90% of K): Technology commoditized or being displaced")
    lines.append("")
    lines.append("The **patent→market lag** indicates how many years after a patent filing surge")
    lines.append("the market responds. Use this to calibrate forecasting models.\n")

    report = "\n".join(lines)
    (output_dir / "trend_summary.md").write_text(report)
    print(f"  Saved: {output_dir / 'trend_summary.md'}")
    return report


# =====================================================================
# Main
# =====================================================================

def analyze_chemistry(chem_name, yearly_df, run_bayesian=True):
    """Run full S-curve analysis for one chemistry."""
    t = yearly_df["filing_year"].values.astype(float)
    y = yearly_df["cumulative"].values.astype(float)

    best, all_models = fit_all_models(t, y)
    result = {
        "total_patents": int(y[-1]),
        "year_range": [int(t[0]), int(t[-1])],
        "all_models": [m for m in all_models if "error" not in m],
        "failed_models": [m["model"] for m in all_models if "error" in m],
    }

    # Bayesian estimation with informative priors
    if run_bayesian:
        bayes = fit_bayesian_logistic(t, y, chem_name)
        if bayes:
            result["bayesian"] = bayes

    if best:
        result["best_model"] = best
        K = best["params"][0]
        stage, ratio = detect_lifecycle_stage(y[-1], K)
        result["lifecycle_stage"] = stage
        result["lifecycle_ratio"] = ratio
        result["carrying_capacity_K"] = float(K)
        result["years_to_50pct"] = estimate_years_to_stage(best, t, y, 0.5)
        result["years_to_90pct"] = estimate_years_to_stage(best, t, y, 0.9)

        # Model reliability diagnostics
        k_identifiable = best.get("_k_identifiable", True)
        delta_aic = best.get("_exp_delta_aic", None)

        # Rolling-origin cross-validation
        cv = rolling_origin_cv(t, y)
        if cv:
            result["cross_validation"] = cv

        # Reliability grade
        warnings_list = []
        se_K = None
        for m in all_models:
            if hasattr(m, "get") and m.get("model") == "logistic" and "std_err" in m:
                se_K = m["std_err"][0]
                break
        k_unc = se_K / K if se_K and K > 0 else None
        extrap = K / y[-1] if y[-1] > 0 else None

        if not k_identifiable:
            warnings_list.append(f"K not identifiable (exp delta AIC={delta_aic:+.1f})")
        if k_unc is not None and k_unc > 0.30:
            warnings_list.append(f"K uncertainty {k_unc:.0%}")
        if extrap is not None and extrap > 5:
            warnings_list.append(f"K is {extrap:.0f}x observed data")
        if y[-1] < 200:
            warnings_list.append(f"sparse data (n={int(y[-1])})")
        if cv and cv["avg_mape_pct"] > 30:
            warnings_list.append(f"high CV error (MAPE={cv['avg_mape_pct']:.0f}%)")
        if cv and cv["K_cv"] is not None and cv["K_cv"] > 0.5:
            severity = "highly" if cv["K_cv"] > 1.0 else "moderately"
            warnings_list.append(f"K {severity} unstable across CV folds (CV={cv['K_cv']:.0%})")

        # Recent acceleration check
        annual = yearly_df.set_index("filing_year")["count"]
        recent_3 = annual.iloc[-3:].sum() if len(annual) >= 3 else 0
        prior_3 = annual.iloc[-6:-3].sum() if len(annual) >= 6 else 0
        if prior_3 > 0 and ratio > 0.5 and recent_3 / prior_3 > 1.3:
            warnings_list.append("growth accelerating despite predicted maturity")

        # Grade based on severity
        has_fatal = any(
            "not identifiable" in w
            or ("uncertainty" in w and k_unc is not None and k_unc > 0.50)
            or "sparse" in w
            for w in warnings_list
        )
        has_severe_cv = cv and cv.get("K_cv") is not None and cv["K_cv"] > 1.0
        has_moderate_cv = cv and cv.get("K_cv") is not None and cv["K_cv"] > 0.5

        if not warnings_list and not has_moderate_cv:
            reliability = "reliable"
        elif has_fatal or has_severe_cv or len(warnings_list) >= 3:
            reliability = "unreliable"
        else:
            reliability = "moderate"

        result["reliability"] = {
            "grade": reliability,
            "k_identifiable": k_identifiable,
            "exp_delta_aic": delta_aic,
            "k_uncertainty_pct": float(k_unc * 100) if k_unc else None,
            "extrapolation_ratio": float(extrap) if extrap else None,
            "warnings": warnings_list,
        }
    else:
        result["lifecycle_stage"] = "unknown"
        result["lifecycle_ratio"] = 0

    return result


def main():
    parser = argparse.ArgumentParser(description="Patent S-Curve Fitting & Lifecycle Detection")
    parser.add_argument("--chemistry", type=str, help="Analyze a single chemistry (e.g., solid-state)")
    parser.add_argument("--compare-all", action="store_true", help="Compare all chemistries")
    parser.add_argument("--market-correlation", action="store_true", help="Correlate with market data")
    parser.add_argument("--by-industry", action="store_true",
                        help="Cross-tabulate chemistry × industry (EV, consumer electronics, grid, medical, etc.)")
    parser.add_argument("--industry", type=str,
                        help="Filter to a single industry (e.g., 'EV/Transport', 'Consumer Electronics')")
    parser.add_argument("--no-plots", action="store_true", help="Skip generating plots")
    parser.add_argument("--output-dir", type=str, default=str(OUTPUT_DIR), help="Output directory")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Default: do everything
    if not args.chemistry and not args.compare_all and not args.market_correlation and not args.by_industry:
        args.compare_all = True
        args.market_correlation = True

    print("Loading patent data...")
    df = load_patent_data()
    print(f"  {len(df)} patents with valid filing years")

    # --- Industry analysis mode ---
    if args.by_industry or args.industry:
        print("\nClassifying patents by industry...")
        df = add_industry_column(df)
        industry_counts = df["industry"].value_counts()
        print("  Industry distribution:")
        for ind, count in industry_counts.items():
            print(f"    {ind:25s} {count:>7,} ({count/len(df)*100:.1f}%)")

        if args.industry:
            # Filter to single industry, then do chemistry analysis within it
            df = df[df["industry"] == args.industry]
            print(f"\n  Filtered to {args.industry}: {len(df)} patents")
            chemistries = aggregate_by_chemistry(df)
            print(f"  {len(chemistries)} chemistries with sufficient data")

            print("\nFitting S-curve models...")
            results = {}
            for chem, yearly_df in chemistries.items():
                print(f"  {chem}: {yearly_df['count'].sum()} patents, {len(yearly_df)} years")
                results[chem] = analyze_chemistry(chem, yearly_df)
                best = results[chem].get("best_model")
                if best:
                    print(f"    Best: {best['model']} (R²={best['r_squared']:.3f}), "
                          f"Stage: {results[chem]['lifecycle_stage']} ({results[chem]['lifecycle_ratio']:.0%} of K)")

            if not args.no_plots and results:
                print("\nGenerating plots...")
                plot_scurve_fits(chemistries, results, output_dir)
                plot_lifecycle_comparison(results, output_dir,
                                         filename=f"lifecycle_{args.industry.replace('/', '_').lower()}.png",
                                         title=f"Lifecycle Stages — {args.industry}")
        else:
            # Full chemistry × industry cross-tabulation
            print("\nAggregating chemistry × industry groups...")
            groups = aggregate_by_chemistry_and_industry(df)
            print(f"  {len(groups)} chemistry × industry combinations with sufficient data:")
            for label in sorted(groups.keys()):
                total = groups[label]["count"].sum()
                print(f"    {label}: {total} patents")

            print("\nFitting S-curve models for each combination...")
            results = {}
            for label, yearly_df in groups.items():
                results[label] = analyze_chemistry(label, yearly_df)
                best = results[label].get("best_model")
                if best:
                    print(f"  {label}: {best['model']} (R²={best['r_squared']:.3f}), "
                          f"Stage: {results[label]['lifecycle_stage']} ({results[label]['lifecycle_ratio']:.0%} of K)")
                else:
                    print(f"  {label}: fit failed")

            if not args.no_plots and results:
                print("\nGenerating plots...")
                plot_scurve_fits(groups, results, output_dir)
                plot_lifecycle_comparison(results, output_dir,
                                         filename="lifecycle_by_industry.png",
                                         title="Lifecycle Stages by Chemistry × Industry")
                plot_industry_matrix(results, output_dir)

        # Save results
        json_results = {}
        for label, res in results.items():
            json_res = {k: v for k, v in res.items() if k != "best_model"}
            if "best_model" in res and res["best_model"]:
                bm = {k: v for k, v in res["best_model"].items() if k != "y_pred"}
                json_res["best_model"] = bm
            json_results[label] = json_res

        output = {
            "analysis_date": pd.Timestamp.now().isoformat(),
            "mode": "by_industry",
            "industry_filter": args.industry,
            "groups": json_results,
        }
        results_path = output_dir / "scurve_industry_results.json"
        with open(results_path, "w") as f:
            json.dump(output, f, indent=2, default=str)
        print(f"\n  Saved: {results_path}")

        # Summary table
        print("\n## Chemistry × Industry Lifecycle Stages\n")
        print(f"| {'Group':40s} | Stage      | % of K | Model    | R²    |")
        print(f"|{'-'*42}|{'-'*12}|{'-'*8}|{'-'*10}|{'-'*7}|")
        for label, res in sorted(results.items(), key=lambda x: x[1].get("lifecycle_ratio", 0), reverse=True):
            stage = res.get("lifecycle_stage", "—")
            ratio = res.get("lifecycle_ratio", 0)
            best = res.get("best_model")
            if best:
                print(f"| {label:40s} | {stage:10s} | {ratio:5.0%}  | {best['model']:8s} | {best['r_squared']:.3f} |")
            else:
                print(f"| {label:40s} | {stage:10s} | {ratio:5.0%}  | {'—':8s} | {'—':5s} |")

        return results, {}

    # --- Standard chemistry-only analysis ---
    chemistries = aggregate_by_chemistry(df)
    print(f"  {len(chemistries)} chemistries with sufficient data: {list(chemistries.keys())}")

    # Filter to single chemistry if requested
    if args.chemistry:
        if args.chemistry not in chemistries:
            print(f"Error: chemistry '{args.chemistry}' not found. Available: {list(chemistries.keys())}")
            sys.exit(1)
        chemistries = {args.chemistry: chemistries[args.chemistry]}

    # Fit S-curves
    print("\nFitting S-curve models...")
    results = {}
    for chem, yearly_df in chemistries.items():
        print(f"  {chem}: {yearly_df['count'].sum()} patents, {len(yearly_df)} years")
        results[chem] = analyze_chemistry(chem, yearly_df)
        best = results[chem].get("best_model")
        if best:
            print(f"    Best: {best['model']} (R²={best['r_squared']:.3f}), "
                  f"Stage: {results[chem]['lifecycle_stage']} ({results[chem]['lifecycle_ratio']:.0%} of K)")
        else:
            print(f"    All models failed to fit")

    # Market correlation
    correlations = {}
    if args.market_correlation:
        print("\nComputing patent → market correlations...")
        market_data = load_market_data()
        correlations = compute_market_correlation(chemistries, market_data)
        for metric, data in correlations.items():
            if data["best_lag_years"] is not None:
                print(f"  {metric}: best lag = {data['best_lag_years']}y (r={data['best_correlation']:.3f})")

    # Save JSON results
    # Convert for JSON serialization
    json_results = {}
    for chem, res in results.items():
        json_res = {k: v for k, v in res.items() if k != "best_model"}
        if "best_model" in res and res["best_model"]:
            bm = {k: v for k, v in res["best_model"].items() if k != "y_pred"}
            json_res["best_model"] = bm
        json_results[chem] = json_res

    output = {
        "analysis_date": pd.Timestamp.now().isoformat(),
        "total_patents_analyzed": sum(r["total_patents"] for r in results.values()),
        "chemistries": json_results,
        "market_correlations": correlations,
    }
    results_path = output_dir / "scurve_results.json"
    with open(results_path, "w") as f:
        json.dump(output, f, indent=2, default=str)
    print(f"\n  Saved: {results_path}")

    # Plots
    if not args.no_plots:
        print("\nGenerating plots...")
        plot_scurve_fits(chemistries, results, output_dir)
        if args.compare_all or len(results) > 1:
            plot_lifecycle_comparison(results, output_dir)
        if correlations:
            plot_market_correlation(correlations, output_dir)

    # Summary report
    print("\nGenerating summary report...")
    report = generate_summary(results, correlations, output_dir)
    print("\n" + report)

    return results, correlations


if __name__ == "__main__":
    main()
