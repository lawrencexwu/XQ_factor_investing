"""Thin FinMind REST client.

FinMind docs: https://finmind.github.io/  (REST: /api/v4/data)
A token raises rate limits substantially; set it via the FINMIND_TOKEN env var
or pass token=... A small on-disk cache avoids re-downloading the same query.

NOTE: dataset/field names below follow the FinMind v4 API as of 2024-2025.
If FinMind renames a field, adjust the constants here in one place.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Optional

import pandas as pd
import requests

API = "https://api.finmindtrade.com/api/v4/data"


class FinMind:
    def __init__(self, token: Optional[str] = None, cache_dir: str = ".fm_cache",
                 sleep: float = 0.4, timeout: int = 60):
        self.token = token or os.environ.get("FINMIND_TOKEN", "")
        self.cache = Path(cache_dir)
        self.cache.mkdir(exist_ok=True)
        self.sleep = sleep
        self.timeout = timeout

    def _get(self, dataset: str, start: str, end: str,
             data_id: Optional[str] = None) -> pd.DataFrame:
        key = f"{dataset}_{data_id or 'ALL'}_{start}_{end}.parquet"
        fp = self.cache / key
        if fp.exists():
            return pd.read_parquet(fp)

        params = {"dataset": dataset, "start_date": start, "end_date": end}
        if data_id:
            params["data_id"] = data_id
        if self.token:
            params["token"] = self.token

        for attempt in range(5):
            r = requests.get(API, params=params, timeout=self.timeout)
            if r.status_code == 402:  # rate limited
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            payload = r.json()
            df = pd.DataFrame(payload.get("data", []))
            if not df.empty:
                df.to_parquet(fp)
            time.sleep(self.sleep)
            return df
        raise RuntimeError(f"FinMind rate-limited on {dataset}")

    # --- typed convenience wrappers -------------------------------------- #
    def price(self, start, end, stock_id=None) -> pd.DataFrame:
        """Daily OHLCV. cols: date, stock_id, open, max, min, close, Trading_Volume."""
        return self._get("TaiwanStockPrice", start, end, stock_id)

    def per_pbr(self, start, end, stock_id=None) -> pd.DataFrame:
        """Daily valuation. cols: date, stock_id, PER, PBR, dividend_yield."""
        return self._get("TaiwanStockPER", start, end, stock_id)

    def financials(self, start, end, stock_id=None) -> pd.DataFrame:
        """Quarterly income statement (long format: type/value)."""
        return self._get("TaiwanStockFinancialStatements", start, end, stock_id)

    def balance(self, start, end, stock_id=None) -> pd.DataFrame:
        """Quarterly balance sheet (long format: type/value)."""
        return self._get("TaiwanStockBalanceSheet", start, end, stock_id)

    def institutional(self, start, end, stock_id=None) -> pd.DataFrame:
        """Daily institutional buy/sell. cols: date, stock_id, name, buy, sell."""
        return self._get("TaiwanStockInstitutionalInvestorsBuySell", start, end, stock_id)

    def stock_info(self) -> pd.DataFrame:
        """Universe master. cols: industry_category, stock_id, stock_name, type."""
        return self._get("TaiwanStockInfo", "2000-01-01", "2100-01-01")
