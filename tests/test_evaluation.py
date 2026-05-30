"""Self-test for the scoring engine using SYNTHETIC data (no network).

Validates that the grid: (1) computes sane IC/Sharpe, (2) detects a factor that
truly predicts returns, (3) rewards a factor with marginal alpha that is
orthogonal to the base, and (4) ranks a pure-noise factor near the bottom.

Run:  python -m tests.test_evaluation
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from factor_research import run_grid, evaluate_factor


def make_panel(seed=0, n_stocks=200, n_months=72):
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2017-01-31", periods=n_months, freq="ME")
    rows = []
    for dt in dates:
        # base factors you already trade
        beta = rng.normal(1, 0.3, n_stocks)
        mktcap = rng.lognormal(10, 1, n_stocks)
        pbr = rng.lognormal(0.3, 0.5, n_stocks)
        # a GOOD orthogonal candidate (true predictor, uncorrelated w/ base)
        good = rng.normal(0, 1, n_stocks)
        # a REDUNDANT candidate (mostly a copy of beta -> high base corr)
        redundant = -beta + rng.normal(0, 0.1, n_stocks)
        # a NOISE candidate
        noise = rng.normal(0, 1, n_stocks)

        # forward return driven by base + the good factor + idiosyncratic noise
        z = lambda x: (x - x.mean()) / x.std()
        fwd = (0.010 * z(good)            # the real edge
               - 0.004 * z(beta)          # low-beta premium
               - 0.003 * z(np.log(mktcap))
               - 0.003 * z(np.log(pbr))
               + rng.normal(0, 0.05, n_stocks))
        for i in range(n_stocks):
            rows.append((dt, f"S{i:03d}", fwd[i], beta[i], mktcap[i], pbr[i],
                         good[i], redundant[i], noise[i]))
    return pd.DataFrame(rows, columns=[
        "date", "stock_id", "fwd_ret", "beta", "mktcap", "pbr",
        "good", "redundant", "noise"])


def main():
    panel = make_panel()
    base = {"beta": -1, "mktcap": -1, "pbr": -1}
    cands = {"good": +1, "redundant": -1, "noise": +1}

    grid = run_grid(panel, cands, base_factors=base, n_quantiles=5, freq="M")
    pd.set_option("display.width", 160, "display.max_columns", 30)
    print(grid.round(3).to_string(index=False))

    by = grid.set_index("factor")
    # 1. the true predictor wins the composite ranking
    assert grid.iloc[0]["factor"] == "good", "true factor should rank #1"
    # 2. IC ordering is sensible
    assert by.loc["good", "mean_IC"] > by.loc["noise", "mean_IC"]
    # 3. good factor has significant marginal alpha; noise does not
    assert by.loc["good", "alpha_t"] > 3, by.loc["good", "alpha_t"]
    assert abs(by.loc["noise", "alpha_t"]) < 2.5
    # 4. redundant factor is highly correlated with the base
    assert by.loc["redundant", "max|corr_base|"] > 0.7
    # 5. single-factor scorecard returns finite Sharpe
    s = evaluate_factor(panel, "good", +1)
    assert np.isfinite(s.sharpe) and s.n_periods > 50

    print("\nALL CHECKS PASSED  ->  engine math is sound.")


if __name__ == "__main__":
    main()
