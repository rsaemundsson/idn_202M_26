# Autoresearch Program — Innovation Model

You are an AI agent running an autonomous experiment loop to improve a patent→market
forecasting model. Follow these rules exactly.

## The Game

You are optimizing `skills/innovation-model/scripts/innovation_model.py` to minimize
MAPE (Mean Absolute Percentage Error) when backtesting against real EV battery market data.

## Rules

1. **Only edit the EDITABLE SECTION** of `innovation_model.py` (between the marker comments).
   Never modify the evaluation function, data loading, or market data.

2. **Every experiment follows this exact sequence:**
   ```
   a. Modify the EDITABLE SECTION of innovation_model.py
   b. Git commit: git commit -am "autoresearch: <short description of change>"
   c. Run: python3 skills/innovation-model/scripts/innovation_model.py --backtest
   d. Extract MAPE from stdout (line starting with "MAPE:")
   e. If MAPE improved (lower than baseline): KEEP the commit
   f. If MAPE worsened or crashed: git reset --hard HEAD~1
   g. Log result to skills/innovation-model/results.tsv
   ```

3. **Logging format** (tab-separated, append to results.tsv):
   ```
   commit_hash	mape	status	description
   abc1234	0.142	keep	added citation velocity feature
   def5678	0.189	discard	tried quadratic lag — overfit
   ```

4. **What you can change** in the editable section:
   - Feature engineering (which patent signals to use)
   - Lag parameters (years between patent signal and market response)
   - Chemistry weighting (how much each chemistry contributes to prediction)
   - Model type (linear, polynomial, custom formula)
   - Normalization and scaling approaches
   - Feature combinations and interactions
   - Temporal windowing (rolling averages, exponential smoothing)

5. **What you must NOT change:**
   - The `backtest()` function
   - The `load_market_data()` function
   - The `load_patent_features()` function (data loading part)
   - The MAPE calculation
   - The market data JSON file

6. **Simplicity preference**: If two approaches have similar MAPE (within 0.5%),
   prefer the simpler one. Removing unnecessary complexity for equal performance
   is a valid improvement.

7. **Experiment ideas to try** (in rough priority order):
   - Optimize the patent-to-market lag (try 2–8 years, per-chemistry lags)
   - Weight chemistries by market relevance (li-ion >> lithium-sulfur for current market)
   - Add filing acceleration (year-over-year change) as a feature
   - Try log-transforms on patent counts
   - Use assignee concentration as a maturity signal
   - Combine S-curve lifecycle stage with raw counts
   - Exponential smoothing on filing rates
   - Cross-chemistry interaction terms
   - Remove features that don't improve MAPE

8. **Run indefinitely** until interrupted or until N iterations complete.
   Each iteration should be independent — don't build complex multi-step plans.
   Make one clear change per iteration.

## Starting a Session

```bash
# 1. Check current baseline
python3 skills/innovation-model/scripts/innovation_model.py --backtest

# 2. Start the loop
# (The agent reads this file and follows the rules above)
```

## Evaluating Progress

After a session, review:
- `results.tsv` — full experiment history
- `patent_data/trends/model_history.json` — detailed per-experiment metrics
- Compare first baseline MAPE to final MAPE to measure total improvement
