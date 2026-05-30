# XQ Factor Investing — 第四因子網格研究

為既有三因子策略（**低 Beta + 小市值 + 低股價淨值比**）尋找最有效的
**第四個學術因子**，並轉化為 XQ 全球贏家可用的 XScript 選股邏輯。

## 🚀 在 VS Code 本機快速開始（Quickstart）

需求：Python 3.10+、VS Code（裝 Python 擴充）。

```bash
# 1. 取得程式（clone 此分支）
git clone <repo-url>
cd XQ_factor_investing
git checkout claude/xq-fourth-factor-selection-vXT5H

# 2. 一鍵安裝（建立 venv、裝套件、跑離線自我測試）
bash setup.sh

# 3. VS Code：開啟資料夾 -> 右下角選 venv 直譯器 -> 按 F5
#    - "Run: offline engine self-test"   不需網路，驗證引擎
#    - "Run: grid research"              需要 FinMind 網路
```

不想用 `setup.sh` 也可手動：
```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python -m tests.test_evaluation                                   # 離線驗證
python run_grid_research.py --start 2017-01-01 --end 2024-12-31   # 需 FinMind
```

> FinMind token 選填但建議：複製 `.env.example` 成 `.env` 填入 `FINMIND_TOKEN`。
> 第四因子的**選擇結論**見 `FACTOR_SELECTION.md`（不需跑資料即可閱讀）。

## 結論（待回測驗證的假設）

在你既有的三因子之上，**品質 / 獲利能力因子（Quality / Profitability）**
是邊際價值最高的補強：它與三因子近乎正交、能直接修補低 PBR 的「價值陷阱」、
與低 Beta 防禦傾向相輔相成，且低周轉、無動能崩盤的尾部風險。

**驗證用學術文獻（可貼進 Perplexity / Google Scholar）：**
- Novy-Marx (2013), *The Other Side of Value: The Gross Profitability Premium*
- Fama & French (2015), *A Five-Factor Asset Pricing Model*（RMW 獲利因子）
- Asness, Frazzini & Pedersen (2019), *Quality Minus Junk*

> 動能（Momentum）是次選：與價值因子負相關、分散效果佳，但高換手 + 證交稅
> 對散戶不利，且有「動能崩盤」尾部風險，與你低 Beta 的防禦定位衝突。

## 網格研究（grid research）做了什麼

`run_grid_research.py` 對 6 個候選因子（動能、低波動、ROE、毛利/總資產、
資產成長、法人籌碼）逐一打分，評分卡包含：

| 指標 | 意義 |
|------|------|
| `mean_IC` / `ICIR` / `IC_t` | 因子值與次月報酬的秩相關（預測力與穩定度） |
| `ann_ret_LS` / `sharpe_LS` / `maxDD_LS` | 多空組合（最優分位 − 最差分位）的年化報酬、夏普、最大回撤 |
| `alpha_ann` / `alpha_t` | **跨期回歸**：扣掉既有三因子後，候選因子的「邊際 alpha」 |
| `max\|corr_base\|` | 與既有三因子多空報酬的最大相關（越低越能分散） |
| `turnover` | 換手率（交易成本代理） |
| `score` | 綜合排名（獎勵高 ICIR/Sharpe/邊際 alpha、低相關、低換手） |

## 執行

```bash
pip install -r requirements.txt
export FINMIND_TOKEN=...          # 選填，提高 FinMind 速率上限
python run_grid_research.py --start 2017-01-01 --end 2024-12-31
```

> ⚠️ **沙箱網路限制**：本雲端環境的網路政策封鎖 `api.finmindtrade.com`，
> 因此無法在此直接抓 FinMind 即時資料跑網格。請在本機（或將 FinMind
> 加入白名單的環境）執行上面的指令。評分引擎本身的數學已用合成資料驗證：
>
> ```bash
> python -m tests.test_evaluation     # 不需網路，驗證引擎邏輯
> ```

## 檔案

| 檔案 | 用途 |
|------|------|
| `factor_research/finmind_client.py` | FinMind v4 REST 客戶端（含快取、速率重試） |
| `factor_research/factors.py` | 從 FinMind 組裝月頻因子面板（含既有三因子與候選因子） |
| `factor_research/evaluation.py` | 評分引擎（IC、多空組合、跨期回歸、綜合排名） |
| `run_grid_research.py` | 主程式：跑網格、輸出排名 |
| `tests/test_evaluation.py` | 合成資料自我測試（驗證引擎數學） |
| `xscript/four_factor_quality.xs` | 推薦四因子策略的 XQ XScript 範本 |

## 回測建議（在 XQ 中）

1. 區間至少 3 年且**含空頭**（建議涵蓋 2018、2022 回檔）。
2. 評估順序：年化報酬 → 最大回撤 → 勝率 → 獲利因子。
3. 防過度擬合：樣本內/外切分、參數高原（非單一最佳點）、控制換手與成本。
