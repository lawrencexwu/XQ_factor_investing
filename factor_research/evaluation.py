"""Factor evaluation engine (the "grid").

Pure-pandas/numpy implementation so it can run anywhere with no heavy deps.
The engine is data-source agnostic: it consumes a tidy panel and scores any
number of candidate factors against a base of factors you already trade.

Panel schema (long format)::

    date | stock_id | fwd_ret | <factor_1> | <factor_2> | ...

* ``date``      rebalance date (period start)
* ``stock_id``  security identifier
* ``fwd_ret``   forward return over the next rebalance period (decimal, e.g. 0.03)
* factor cols   cross-sectional factor exposures at ``date``

A factor's ``direction`` is +1 if "higher exposure should earn higher return"
(e.g. momentum, ROE) and -1 if "lower is better" (e.g. P/B, beta, market cap).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable

import numpy as np
import pandas as pd

PERIODS_PER_YEAR = {"D": 252, "W": 52, "M": 12, "Q": 4}


# --------------------------------------------------------------------------- #
# small numpy helpers (no scipy / statsmodels dependency)
# --------------------------------------------------------------------------- #
def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    """Spearman rank correlation; returns nan when undefined."""
    mask = np.isfinite(a) & np.isfinite(b)
    if mask.sum() < 5:
        return np.nan
    ar = pd.Series(a[mask]).rank().to_numpy()
    br = pd.Series(b[mask]).rank().to_numpy()
    if ar.std() == 0 or br.std() == 0:
        return np.nan
    return float(np.corrcoef(ar, br)[0, 1])


def _ols(y: np.ndarray, X: np.ndarray) -> Dict[str, np.ndarray]:
    """OLS with intercept already included in X. Returns betas, t-stats, r2."""
    mask = np.isfinite(y) & np.isfinite(X).all(axis=1)
    y, X = y[mask], X[mask]
    n, k = X.shape
    if n <= k:
        return {"beta": np.full(k, np.nan), "t": np.full(k, np.nan), "r2": np.nan}
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = n - k
    sigma2 = resid @ resid / dof
    xtx_inv = np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(sigma2 * xtx_inv))
    tot = ((y - y.mean()) ** 2).sum()
    r2 = 1.0 - (resid @ resid) / tot if tot > 0 else np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        t = beta / se
    return {"beta": beta, "t": t, "r2": r2}


def _max_drawdown(returns: pd.Series) -> float:
    curve = (1 + returns.fillna(0)).cumprod()
    peak = curve.cummax()
    return float((curve / peak - 1).min())


# --------------------------------------------------------------------------- #
# core: turn one factor into a long-short portfolio return series
# --------------------------------------------------------------------------- #
def quantile_spread(
    panel: pd.DataFrame,
    factor: str,
    direction: int = 1,
    n_quantiles: int = 5,
) -> pd.DataFrame:
    """Per-date quantile mean forward returns + the long-short (top-bottom) leg.

    Returns a frame indexed by date with columns q1..qN, ``ls`` (long-short),
    and ``long_names`` (set of names in the long leg, for turnover).
    """
    rows = []
    for dt, g in panel.groupby("date"):
        s = g[[factor, "fwd_ret", "stock_id"]].dropna(subset=[factor, "fwd_ret"])
        if len(s) < n_quantiles * 2:
            continue
        # rank so that quantile N is always the "preferred" basket
        signed = s[factor] * direction
        try:
            q = pd.qcut(signed.rank(method="first"), n_quantiles, labels=False)
        except ValueError:
            continue
        s = s.assign(q=q)
        means = s.groupby("q")["fwd_ret"].mean()
        row = {f"q{i + 1}": means.get(i, np.nan) for i in range(n_quantiles)}
        row["date"] = dt
        row["ls"] = row[f"q{n_quantiles}"] - row["q1"]
        row["long_names"] = frozenset(s.loc[s["q"] == n_quantiles - 1, "stock_id"])
        rows.append(row)
    out = pd.DataFrame(rows).set_index("date").sort_index()
    return out


def _turnover(spread: pd.DataFrame) -> float:
    names = spread["long_names"].tolist()
    if len(names) < 2:
        return np.nan
    tos = []
    for prev, cur in zip(names[:-1], names[1:]):
        if not cur:
            continue
        tos.append(1 - len(prev & cur) / len(cur))
    return float(np.mean(tos)) if tos else np.nan


# --------------------------------------------------------------------------- #
# scorecard for a single candidate factor
# --------------------------------------------------------------------------- #
@dataclass
class FactorScore:
    name: str
    direction: int
    mean_ic: float
    ic_ir: float            # IC information ratio (mean/std) -> "ICIR"
    ic_t: float
    ann_return: float       # long-short annualised return
    ann_vol: float
    sharpe: float
    max_drawdown: float
    hit_rate: float
    turnover: float
    # marginal value vs the base factors you already hold
    alpha_ann: float = np.nan
    alpha_t: float = np.nan
    max_base_corr: float = np.nan
    base_corr: Dict[str, float] = field(default_factory=dict)
    n_periods: int = 0

    def as_row(self) -> Dict[str, float]:
        return {
            "factor": self.name,
            "dir": self.direction,
            "mean_IC": self.mean_ic,
            "ICIR": self.ic_ir,
            "IC_t": self.ic_t,
            "ann_ret_LS": self.ann_return,
            "sharpe_LS": self.sharpe,
            "maxDD_LS": self.max_drawdown,
            "hit_rate": self.hit_rate,
            "turnover": self.turnover,
            "alpha_ann": self.alpha_ann,
            "alpha_t": self.alpha_t,
            "max|corr_base|": self.max_base_corr,
            "n": self.n_periods,
        }


def evaluate_factor(
    panel: pd.DataFrame,
    factor: str,
    direction: int = 1,
    n_quantiles: int = 5,
    freq: str = "M",
    base_ls_returns: pd.DataFrame | None = None,
) -> FactorScore:
    """Full scorecard for one candidate factor.

    ``base_ls_returns`` is a date-indexed frame of the long-short return series
    of the factors you ALREADY trade (e.g. low-beta, small-cap, low-P/B). It is
    used to (a) measure correlation and (b) run a spanning regression so you see
    the candidate's *marginal* alpha after controlling for what you already own.
    """
    ppy = PERIODS_PER_YEAR.get(freq, 12)

    # --- IC time series ---
    ics = []
    for _, g in panel.groupby("date"):
        ic = _spearman(g[factor].to_numpy(), g["fwd_ret"].to_numpy())
        if np.isfinite(ic):
            ics.append(ic * direction)
    ics = np.array(ics)
    mean_ic = float(np.nanmean(ics)) if len(ics) else np.nan
    ic_std = float(np.nanstd(ics, ddof=1)) if len(ics) > 1 else np.nan
    ic_ir = mean_ic / ic_std if ic_std and ic_std > 0 else np.nan
    ic_t = ic_ir * np.sqrt(len(ics)) if np.isfinite(ic_ir) else np.nan

    # --- long-short portfolio ---
    spread = quantile_spread(panel, factor, direction, n_quantiles)
    ls = spread["ls"].dropna()
    ann_ret = float(ls.mean() * ppy)
    ann_vol = float(ls.std(ddof=1) * np.sqrt(ppy)) if len(ls) > 1 else np.nan
    sharpe = ann_ret / ann_vol if ann_vol and ann_vol > 0 else np.nan
    mdd = _max_drawdown(ls)
    hit = float((ls > 0).mean())
    turn = _turnover(spread)

    score = FactorScore(
        name=factor, direction=direction, mean_ic=mean_ic, ic_ir=ic_ir, ic_t=ic_t,
        ann_return=ann_ret, ann_vol=ann_vol, sharpe=sharpe, max_drawdown=mdd,
        hit_rate=hit, turnover=turn, n_periods=len(ls),
    )

    # --- marginal value vs the base ---
    if base_ls_returns is not None and not base_ls_returns.empty:
        joined = pd.concat([ls.rename("cand"), base_ls_returns], axis=1).dropna()
        if len(joined) > base_ls_returns.shape[1] + 2:
            base_cols = list(base_ls_returns.columns)
            corrs = {c: float(joined["cand"].corr(joined[c])) for c in base_cols}
            score.base_corr = corrs
            score.max_base_corr = float(np.nanmax(np.abs(list(corrs.values()))))
            X = np.column_stack([np.ones(len(joined))] + [joined[c].to_numpy() for c in base_cols])
            res = _ols(joined["cand"].to_numpy(), X)
            score.alpha_ann = float(res["beta"][0] * ppy)
            score.alpha_t = float(res["t"][0])
    return score


# --------------------------------------------------------------------------- #
# the grid: many factors x (optionally) many parameter settings
# --------------------------------------------------------------------------- #
def run_grid(
    panel: pd.DataFrame,
    candidates: Dict[str, int],
    base_factors: Dict[str, int] | None = None,
    n_quantiles: int = 5,
    freq: str = "M",
) -> pd.DataFrame:
    """Score every candidate factor and rank them.

    ``candidates`` / ``base_factors`` map column name -> direction (+1/-1).
    Returns a scorecard DataFrame sorted by a composite usefulness rank.
    """
    base_ls = None
    if base_factors:
        base_ls = pd.DataFrame(
            {name: quantile_spread(panel, name, d, n_quantiles)["ls"]
             for name, d in base_factors.items() if name in panel.columns}
        )

    rows = [
        evaluate_factor(panel, f, d, n_quantiles, freq, base_ls).as_row()
        for f, d in candidates.items() if f in panel.columns
    ]
    df = pd.DataFrame(rows)
    if df.empty:
        return df

    # composite: reward standalone strength + marginal (orthogonal) value.
    # rank-normalise each component to [0,1] so they're comparable.
    def rn(col, ascending=True):
        return df[col].rank(ascending=ascending, pct=True)

    df["score"] = (
        0.30 * rn("ICIR")
        + 0.25 * rn("sharpe_LS")
        + 0.25 * rn("alpha_t")                       # marginal alpha vs base
        + 0.10 * rn("max|corr_base|", ascending=False)  # lower corr is better
        + 0.10 * rn("turnover", ascending=False)         # lower turnover is better
    )
    return df.sort_values("score", ascending=False).reset_index(drop=True)
