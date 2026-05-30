#!/usr/bin/env python3
"""Grid research: find the best 4th factor to add to a 3-factor base.

Base (already traded): low beta, small market cap, low P/B.
Candidates tested:     momentum, low-vol, ROE, gross-profit/assets,
                       asset-growth (investment), institutional flow (chips).

Usage:
    export FINMIND_TOKEN=...        # optional but recommended
    python run_grid_research.py --start 2017-01-01 --end 2024-12-31

Requires network access to api.finmindtrade.com. In a sandbox that blocks it,
run `python -m tests.test_evaluation` instead to validate the scoring engine.
"""
from __future__ import annotations

import argparse

import pandas as pd

from factor_research import FinMind, run_grid
from factor_research.factors import build_panel

# direction: +1 = higher is better, -1 = lower is better
BASE = {"beta": -1, "mktcap": -1, "pbr": -1}
CANDIDATES = {
    "mom_12_1": +1,        # momentum (Jegadeesh-Titman; Asness et al.)
    "vol_60": -1,          # low volatility (Ang et al.; Frazzini-Pedersen)
    "roe": +1,             # profitability/quality (Fama-French 5F RMW; QMJ)
    "gp_to_assets": +1,    # gross profitability (Novy-Marx 2013)
    "asset_growth": -1,    # investment (Fama-French CMA; Cooper et al.)
    "inst_net_ratio": +1,  # chips / institutional flow
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2017-01-01")
    ap.add_argument("--end", default="2024-12-31")
    ap.add_argument("--quantiles", type=int, default=5)
    ap.add_argument("--universe", default=None,
                    help="comma-separated stock_ids; default = all liquid names")
    ap.add_argument("--out", default="grid_results.csv")
    args = ap.parse_args()

    fm = FinMind()
    ids = args.universe.split(",") if args.universe else None
    print(f"Building panel {args.start}..{args.end} ...")
    panel = build_panel(fm, args.start, args.end, stock_ids=ids)
    print(f"panel rows={len(panel):,}  dates={panel['date'].nunique()}  "
          f"names={panel['stock_id'].nunique()}")

    result = run_grid(panel, CANDIDATES, base_factors=BASE,
                      n_quantiles=args.quantiles, freq="M")
    pd.set_option("display.width", 160, "display.max_columns", 30)
    print("\n=== Grid scorecard (ranked by composite usefulness) ===")
    print(result.round(3).to_string(index=False))
    result.to_csv(args.out, index=False)
    print(f"\nsaved -> {args.out}")
    if not result.empty:
        top = result.iloc[0]
        print(f"\nRecommended 4th factor: {top['factor']}  "
              f"(alpha_t={top['alpha_ann']:.2%}/yr, t={top['alpha_t']:.2f}, "
              f"corr_to_base={top['max|corr_base|']:.2f})")


if __name__ == "__main__":
    main()
