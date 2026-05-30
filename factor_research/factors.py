"""Build a monthly factor panel from FinMind data.

Produces the tidy panel consumed by ``evaluation.run_grid``::

    date | stock_id | fwd_ret | beta | mktcap | pbr | mom_12_1 | vol_60 |
        roe | gp_to_assets | asset_growth | inst_net_ratio

* Rebalance dates = last trading day of each month.
* ``fwd_ret`` = next-month close-to-close return.
* Base factors (what you already trade): beta(-1), mktcap(-1), pbr(-1).
* Candidates: mom_12_1(+1), vol_60(-1), roe(+1), gp_to_assets(+1),
  asset_growth(-1), inst_net_ratio(+1).

Taiwan par-value convention: shares outstanding ~= CommonStock / 10, used to
build market cap. Verify against FinMind field names before trusting live runs.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .finmind_client import FinMind

# field-name constants -> change here if FinMind renames anything
FS_GROSS_PROFIT = "GrossProfit"
FS_NET_INCOME = "IncomeAfterTaxes"
BS_TOTAL_ASSETS = "TotalAssets"
BS_EQUITY = "TotalEquity"
BS_COMMON_STOCK = "CommonStocks"


def _month_ends(close: pd.DataFrame) -> pd.DatetimeIndex:
    days = pd.to_datetime(close["date"].unique())
    s = pd.Series(days, index=days).sort_index()
    return pd.DatetimeIndex(s.groupby(s.index.to_period("M")).max().values)


def _pivot_fundamental(df: pd.DataFrame, type_name: str) -> pd.DataFrame:
    """FinMind long format (date, stock_id, type, value) -> wide single series."""
    if df.empty:
        return pd.DataFrame(columns=["date", "stock_id", "val"])
    sub = df[df["type"] == type_name][["date", "stock_id", "value"]].copy()
    sub = sub.rename(columns={"value": "val"})
    sub["date"] = pd.to_datetime(sub["date"])
    return sub


def _asof_merge(panel: pd.DataFrame, feat: pd.DataFrame, col: str) -> pd.DataFrame:
    """As-of join a slow-moving fundamental onto monthly rebalance dates."""
    if feat.empty:
        panel[col] = np.nan
        return panel
    feat = feat.sort_values("date")
    out = []
    for sid, g in panel.groupby("stock_id"):
        f = feat[feat["stock_id"] == sid].sort_values("date")
        if f.empty:
            g[col] = np.nan
        else:
            g = pd.merge_asof(g.sort_values("date"), f[["date", "val"]],
                              on="date", direction="backward")
            g = g.rename(columns={"val": col})
        out.append(g)
    return pd.concat(out, ignore_index=True)


def build_panel(fm: FinMind, start: str, end: str,
                stock_ids: list[str] | None = None,
                min_dollar_vol: float = 5e6) -> pd.DataFrame:
    """Assemble the monthly factor panel. ``stock_ids`` limits the universe."""
    price = fm.price(start, end)
    if stock_ids:
        price = price[price["stock_id"].isin(stock_ids)]
    price["date"] = pd.to_datetime(price["date"])
    price = price.sort_values(["stock_id", "date"])

    # liquidity screen on dollar volume (retail-tradeable names)
    price["dollar_vol"] = price["close"] * price["Trading_Volume"]

    # --- daily return matrix for momentum / vol / beta ---
    wide = price.pivot(index="date", columns="stock_id", values="close").sort_index()
    rets = wide.pct_change()
    mkt = rets.mean(axis=1)  # equal-weight market proxy (self-contained)

    mends = _month_ends(price)
    fwd = wide.reindex(mends).pct_change().shift(-1)  # next-month fwd return

    mom = wide.pct_change(252 - 21).shift(21).reindex(mends)      # 12-1 momentum
    vol = rets.rolling(63).std().reindex(mends) * np.sqrt(252)    # 60d annualised vol
    beta = (rets.rolling(252).cov(mkt)
            .div(mkt.rolling(252).var(), axis=0)).reindex(mends)

    def melt(df, name):
        return (df.reset_index().melt("date", var_name="stock_id", value_name=name))

    panel = melt(fwd, "fwd_ret")
    for d, n in [(mom, "mom_12_1"), (vol, "vol_60"), (beta, "beta")]:
        panel = panel.merge(melt(d, n), on=["date", "stock_id"], how="left")

    # liquidity filter at each rebalance
    liq = (price.set_index("date").groupby("stock_id")["dollar_vol"]
           .rolling(21).mean().reset_index())
    liq = liq[liq["date"].isin(mends)]
    panel = panel.merge(liq, on=["date", "stock_id"], how="left")
    panel = panel[panel["dollar_vol"] >= min_dollar_vol].drop(columns="dollar_vol")

    # --- valuation: PBR ---
    pb = fm.per_pbr(start, end)
    if not pb.empty:
        pb["date"] = pd.to_datetime(pb["date"])
        pb = pb[pb["date"].isin(mends)][["date", "stock_id", "PBR"]]
        panel = panel.merge(pb.rename(columns={"PBR": "pbr"}),
                            on=["date", "stock_id"], how="left")

    # --- fundamentals: roe, gross-profit-to-assets, asset growth, mktcap ---
    fs = fm.financials(start, end)
    bs = fm.balance(start, end)
    gp = _pivot_fundamental(fs, FS_GROSS_PROFIT)
    ni = _pivot_fundamental(fs, FS_NET_INCOME)
    ta = _pivot_fundamental(bs, BS_TOTAL_ASSETS)
    eq = _pivot_fundamental(bs, BS_EQUITY)
    cs = _pivot_fundamental(bs, BS_COMMON_STOCK)

    # ROE = TTM net income / equity ; GP/Assets ; asset growth YoY
    for feat, col in [(ni, "_ni"), (gp, "_gp"), (ta, "_ta"),
                      (eq, "_eq"), (cs, "_cs")]:
        panel = _asof_merge(panel, feat, col)

    panel["roe"] = panel["_ni"] / panel["_eq"].replace(0, np.nan)
    panel["gp_to_assets"] = panel["_gp"] / panel["_ta"].replace(0, np.nan)
    # asset growth (investment factor): YoY change in total assets, as-of
    ta_g = ta.sort_values("date").copy()
    ta_g["val"] = ta_g.groupby("stock_id")["val"].pct_change(4)  # 4 quarters
    panel = _asof_merge(panel, ta_g, "asset_growth")
    # market cap proxy = close * (common stock / 10)
    close_m = melt(wide.reindex(mends), "close")
    panel = panel.merge(close_m, on=["date", "stock_id"], how="left")
    panel["mktcap"] = panel["close"] * (panel["_cs"] / 10.0)

    # --- chips: net institutional buy over last 20d / 20d volume ---
    inst = fm.institutional(start, end)
    if not inst.empty:
        inst["date"] = pd.to_datetime(inst["date"])
        inst["net"] = inst["buy"] - inst["sell"]
        net = inst.groupby(["date", "stock_id"])["net"].sum().reset_index()
        net = net.sort_values("date")
        net["net20"] = (net.groupby("stock_id")["net"]
                        .rolling(20).sum().reset_index(drop=True))
        net = net[net["date"].isin(mends)][["date", "stock_id", "net20"]]
        panel = panel.merge(net, on=["date", "stock_id"], how="left")
        vol20 = (price.set_index("date").groupby("stock_id")["Trading_Volume"]
                 .rolling(20).sum().reset_index())
        vol20 = vol20[vol20["date"].isin(mends)]
        panel = panel.merge(vol20.rename(columns={"Trading_Volume": "vol20"}),
                            on=["date", "stock_id"], how="left")
        panel["inst_net_ratio"] = panel["net20"] / panel["vol20"].replace(0, np.nan)

    drop = [c for c in panel.columns if c.startswith("_")] + \
           ["close", "net20", "vol20"]
    panel = panel.drop(columns=[c for c in drop if c in panel.columns])
    return panel.dropna(subset=["fwd_ret"]).reset_index(drop=True)
