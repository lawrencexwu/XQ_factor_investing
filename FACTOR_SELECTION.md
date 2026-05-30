# 第四因子選擇備忘錄（Decision Memo）

> 狀態：以**學術理論 + 文獻 + 因子交互作用**為依據的決策；尚未跑 FinMind 即時回測。
> `run_grid_research.py` 將在資料可用時用真實 TWSE 資料**數值驗證**此結論。

## 既有三因子
**低 Beta + 小市值 + 低股價淨值比** —— 本質是「防禦型 / 深度價值 / 小型股」組合。

## 結論：加入「品質 / 獲利能力」因子，代理變數用 **毛利 / 總資產（Gross Profit-to-Assets）**

選因子的判準不是「單獨最強」（那是動能），而是
**「扣掉既有三因子後邊際貢獻最大、且符合低風險 + 低成本 + 散戶屬性」**。

### 候選因子評分卡

| 候選因子 | 單獨溢酬 | 與既有三因子正交性 | 換手 / 證交稅適配 | 與低 Beta 的尾部風險適配 | 結論 |
|---|---|---|---|---|---|
| **品質 / 獲利能力**（GP/Assets, ROE） | 強 | **對價值互補、對規模互補（高）** | **低（基本面、約季頻）** ✅ | **防禦** ✅ | **★ 採用** |
| 動能（12-1） | 很強 | 很高（最佳純分散） | **高（0.3% 賣出稅吃掉報酬）** ❌ | **崩盤風險、拉高 Beta** ❌ | 次選 |
| 投資 / 資產成長（CMA） | 中 | **低（與價值重疊）** | 低 | 中性 | 冗餘 |
| 低波動 | 強 | **≈0（與你的低 Beta 重複）** | 低 | 防禦 | 跳過（已有） |
| 籌碼 / 法人買超 | 中、短週期 | 高 | 高、雜訊多 | 雜訊 | 戰術疊加，非核心 |

### 三個關鍵交互作用

1. **修補低 PBR 的「價值陷阱」**：價值（HML）與獲利（RMW）負相關，便宜股偏向體質差。
   「便宜**且**獲利好」歷史上遠勝「只便宜」。*(Novy-Marx 2013; Piotroski 2000; Asness QMJ 2019)*
2. **拯救小市值溢酬**：規模溢酬主要集中在「非垃圾」小型股；小型 + 低品質是市場最差角落。
   以品質過濾小型股，才讓規模溢酬可靠。*(Asness et al. 2018, "Size Matters, If You Control Your Junk")*
3. **強化低 Beta 防禦定位**：高品質公司結構性低風險，與既有防禦思路一致；
   動能反而會在錯誤時點拉高 Beta 並引入崩盤風險。

### 唯一的注意點
高品質公司也偏低波動 → 若用「波動型」品質定義會與低 Beta 重複。
**解法**：採**獲利型**定義而非波動型：
- **主指標**：毛利 / 總資產（Gross Profit-to-Assets, Novy-Marx）—— 最穩健、與價值最互補。
- **價值股加強**：Piotroski **F-score**（9 分基本面體質）與 / 或 ROE。

如此第四因子相對低 Beta 為**加分**而非重疊——正是引擎要量測的
`max|corr_base|` 與跨期回歸 alpha。

## 驗證用文獻
- Novy-Marx (2013), *The Other Side of Value: The Gross Profitability Premium*
- Fama & French (2015), *A Five-Factor Asset Pricing Model*（RMW）
- Asness, Frazzini & Pedersen (2019), *Quality Minus Junk*
- Asness, Frazzini, Israel, Moskowitz & Pedersen (2018), *Size Matters, If You Control Your Junk*
- Piotroski (2000), *Value Investing: Using Historical Financial Statement Information to Separate Winners from Losers*

## 下一步
1. （資料可用後）`python run_grid_research.py` 用 TWSE 真實資料確認：
   `gp_to_assets` / `roe` 的 ICIR、多空 Sharpe、扣三因子後的 alpha_t、與既有因子相關性。
2. 已備妥 `xscript/four_factor_quality.xs`，可直接在 XQ 全球贏家四因子選股。
