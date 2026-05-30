//==========================================================================
// XQ 全球贏家  選股 XScript  ——  四因子策略
// 既有三因子：低 Beta(低波動風險) + 小市值(規模) + 低股價淨值比(價值)
// 新增第四因子：品質 / 獲利能力 (Quality / Profitability)
//   代理變數：ROE、毛利率/總資產 (Gross Profitability, Novy-Marx 2013)
//
// 說明：本檔為 XQ 選股腳本範本。XQ 內建欄位中文名稱可能與下方略有差異，
//       請在「選股精靈 → 自訂指標 / XS 語法」中以實際欄位名稱對應調整。
//==========================================================================

input:
    BetaDays(60),            // Beta 計算天數
    ROE_Min(12),             // 品質門檻：ROE 下限 (%)
    Beta_Max(0.9),           // 風險門檻：個股 Beta 上限 (低 Beta)
    PBR_Pctile(40),          // 價值門檻：股價淨值比取全市場最低 40%
    MktCap_Pctile(50),       // 規模門檻：市值取全市場最小 50%
    MinDollarVol(50000000);  // 流動性門檻：20日均額 > 5000萬 (散戶可成交)

variable:
    beta(0), roe(0), gpta(0), pbr(0), mktcap(0), dvol(0);

//--- 因子取值 (請以 XQ 實際欄位/函數對應) -------------------------------
beta   = Beta(BetaDays);                       // 個股相對大盤 Beta
roe    = GetField("ROE", "Q");                 // 最近一季 ROE(%)
gpta   = GetField("營業毛利", "Q") / GetField("資產總額", "Q") * 100;  // 毛利/總資產
pbr    = GetField("股價淨值比");                // 股價淨值比 PBR
mktcap = GetField("市值");                      // 總市值(億元)
dvol   = Average(Close * Volume, 20);          // 20 日成交金額均值

//--- 四因子聯合篩選 ----------------------------------------------------
// 1) 規模：市值落在全市場最小 50% (小市值)
condition1 = mktcap <= GetPercentile("市值", MktCap_Pctile);
// 2) 價值：PBR 落在全市場最低 40% (低股價淨值比)
condition2 = pbr  <= GetPercentile("股價淨值比", PBR_Pctile);
// 3) 風險：Beta 低於門檻 (低 Beta / 低波動)
condition3 = beta <= Beta_Max;
// 4) 品質：ROE 高於門檻 且 毛利/總資產為正且偏高 (新增第四因子)
condition4 = (roe >= ROE_Min) and (gpta > 0);
// 5) 流動性
condition5 = dvol >= MinDollarVol;

if condition1 and condition2 and condition3 and condition4 and condition5 then
    ret = 1;

//--- 排序：以「品質」當主排序，兼顧價值 --------------------------------
// 綜合分數 = ROE 標準分 + 毛利/總資產標準分 - PBR 標準分 (越高越優先)
outputfield(1, roe,    "ROE%");
outputfield(2, gpta,   "毛利/總資產%");
outputfield(3, pbr,    "PBR");
outputfield(4, beta,   "Beta");
outputfield(5, mktcap, "市值");

//==========================================================================
// 為何選「品質 / 獲利能力」作為第四因子（給回測前的假設）：
//   • 與既有三因子「正交」：低 PBR 易掉入「價值陷阱」(便宜但體質差)，
//     疊加品質因子可剔除地雷股，直接補強價值因子最大的弱點。
//   • 與低 Beta 相輔相成：QMJ(品質減垃圾) 與 BAB(押注 Beta) 為近親策略，
//     高品質股天生波動較低，強化既有的防禦性傾向。
//   • 低周轉、月頻換股，符合散戶交易成本與證交稅限制 (不像動能高換手)。
//   • 不增加尾部風險：不像動能因子會發生「動能崩盤」。
// 學術依據：
//   - Novy-Marx (2013) "The Other Side of Value: The Gross Profitability Premium"
//   - Fama & French (2015) "A Five-Factor Asset Pricing Model" (RMW 獲利因子)
//   - Asness, Frazzini & Pedersen (2019) "Quality Minus Junk"
//==========================================================================
