"""專案設定：追蹤的原物料，以及示意電芯成本結構。

成本結構為依公開資料推估的「示意值」，並非任何公司的實際數據。
"""

# ── 追蹤的期貨商品（新浪財經 國內期貨主力連續合約日線，單位：人民幣/噸）──
COMMODITIES = {
    "lithium_carbonate": {"symbol": "LC0", "name": "碳酸鋰", "exchange": "廣期所"},
    "nickel": {"symbol": "NI0", "name": "鎳", "exchange": "上期所"},
    "copper": {"symbol": "CU0", "name": "銅", "exchange": "上期所"},
    "aluminium": {"symbol": "AL0", "name": "鋁", "exchange": "上期所"},
    "silicon": {"symbol": "SI0", "name": "工業矽", "exchange": "廣期所"},
    "polypropylene": {"symbol": "PP0", "name": "聚丙烯", "exchange": "大商所"},
}

# ── 匯率（Frankfurter API，歐洲央行參考匯率）──
FX_BASE = "USD"
FX_SYMBOLS = ["CNY", "EUR"]

# 成本指數基期（以該日或之後第一個交易日為 100）
BASE_DATE = "2025-01-02"

# 警示門檻：近 N 個交易日漲跌超過此比例即提醒
ALERT_WINDOW = 20
ALERT_THRESHOLD = 0.05

# ── 示意電芯成本結構 ──
# share：佔電芯成本比例（合計 1.0）
# exposure：此項目成本中，隨各原物料價格浮動的比例；其餘視為固定（加工費、人工等）
# 例：正極 40%，其中 30% 隨碳酸鋰、25% 隨鎳浮動，45% 為加工及其他固定成本
CELL_COST_MODEL = {
    "正極材料": {"share": 0.40, "exposure": {"lithium_carbonate": 0.30, "nickel": 0.25}},
    "固態電解質": {"share": 0.15, "exposure": {"lithium_carbonate": 0.20}},  # 鋯等無免費日價，視為固定
    "負極(矽)": {"share": 0.10, "exposure": {"silicon": 0.15}},
    "銅鋁箔": {"share": 0.05, "exposure": {"copper": 0.50, "aluminium": 0.20}},
    "封裝外殼": {"share": 0.05, "exposure": {"aluminium": 0.40}},
    "其他材料": {"share": 0.03, "exposure": {}},
    "製造費用": {"share": 0.22, "exposure": {}},
}

# ── 歐洲視角（法國敦克爾克廠）──
# LME 現貨結算價（Westmetall 公開表格，USD/噸）
LME_METALS = {
    "copper": {"field": "LME_Cu_cash", "name": "銅"},
    "aluminium": {"field": "LME_Al_cash", "name": "鋁"},
    "nickel": {"field": "LME_Ni_cash", "name": "鎳"},
}
LME_YEARS = [2025, 2026]

# 中國期貨價格含 13% 增值稅；與國際價比較前須先扣除
CHINA_VAT = 0.13

# CBAM（歐盟碳邊境調整機制）鋁情境，簡化估算，數值為假設，使用前請核對最新法規
CBAM_PRICE_EUR = 75.36          # 2026 Q1 歐盟公布的 CBAM 憑證價格（€/tCO2）
ALU_DIRECT_EMISSION = 1.8       # 假設：原鋁每噸直接排放（tCO2/t），依供應商實際數據替換
# 依年份須付費的比例（= 1 − CBAM 免費配額係數），簡化為對全部直接排放計費
CBAM_PHASE_IN = {2026: 0.025, 2027: 0.05, 2028: 0.10, 2029: 0.225, 2030: 0.485,
                 2031: 0.61, 2032: 0.735, 2033: 0.86, 2034: 1.0}

# ── 報價檢核 ──
# 報價偏離合理價超過此比例即標示（偏高＝可議價，偏低＝留意品質或報價錯誤）
QUOTE_TOLERANCE = 0.05
