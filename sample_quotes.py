"""產生「模擬」料件主檔與供應商報價，用來示範報價檢核功能。

所有料件、供應商、價格都是虛構的；換成實際資料時，直接編輯 data/parts.csv 與 data/quotes.csv 即可，
不需要執行本檔。

用法：python sample_quotes.py   （需先執行 fetch.py）
"""
import pandas as pd

from model import DATA_DIR
from quotes import commodity_usd, should_cost_series

# 料件主檔：各原物料欄位＝該料件成本中隨此原物料浮動的比例
PARTS = [
    # part_no, 名稱, 規格, 單位, 供應商, 年用量, 基準價(USD), 原物料曝險
    ("AL-CASE-01", "鋁殼", "方形電芯外殼 3003 鋁合金", "pcs", "甲精密", 400_000, 1.20, {"aluminium": 0.70}),
    ("CU-FOIL-06", "銅箔", "6μm 電解銅箔", "kg", "乙銅箔", 60_000, 13.50, {"copper": 0.80}),
    ("AL-FOIL-12", "鋁箔", "12μm 電池級鋁箔", "kg", "丙鋁業", 40_000, 4.20, {"aluminium": 0.60}),
    ("NI-TAB-01", "鎳極耳", "鍍鎳銅極耳 0.2mm", "pcs", "丁金屬", 800_000, 0.085, {"copper": 0.40, "nickel": 0.15}),
    ("AL-LAM-153", "鋁塑膜", "153μm 軟包鋁塑膜", "m²", "戊新材", 150_000, 2.80, {"aluminium": 0.25, "polypropylene": 0.15}),
    ("PP-TRAY-01", "PP 托盤", "電芯周轉托盤", "pcs", "己塑膠", 20_000, 3.60, {"polypropylene": 0.50}),
]
QUOTE_DATES = ["2025-01-02", "2025-04-01", "2025-07-01", "2025-10-09", "2026-01-05",
               "2026-04-01", "2026-07-01", "2026-10-09", "2026-12-01"]

# 每個料件的「報價行為」：報價 = 合理價 × 係數；None ＝ 沿用上一次報價（原料跌了卻不降價）
BEHAVIOUR = {
    "AL-CASE-01": [1.00, 1.01, 0.99, 1.00, 1.01, 1.00, 1.00, None, None],   # 鋁價下跌後不跟降
    "CU-FOIL-06": [1.00, 0.99, 1.01, 1.00, 0.99, 1.01, 1.00, 1.01, 0.99],   # 一直跟著銅價走
    "AL-FOIL-12": [1.00, 1.00, 1.02, 1.00, 0.99, 1.01, 1.02, 1.00, 1.01],
    "NI-TAB-01":  [1.00, 1.04, 1.06, 1.07, 1.08, 1.08, 1.09, 1.08, 1.09],   # 加價幅度逐步擴大
    "AL-LAM-153": [1.00, 1.00, 1.01, 1.02, 1.03, 1.09, 1.03, 1.02, 1.01],   # 原料大漲時趁機多漲
    "PP-TRAY-01": [1.00, 1.00, 0.99, 1.00, 1.01, 1.00, 0.91, 1.00, 1.00],   # 一次異常低價
}


def main() -> None:
    commodities = sorted({c for p in PARTS for c in p[7]})
    parts = pd.DataFrame([{
        "part_no": no, "name": nm, "spec": spec, "unit": unit, "supplier": sup,
        "annual_qty": qty, "currency": "USD", **{c: expo.get(c, 0.0) for c in commodities},
    } for no, nm, spec, unit, sup, qty, _, expo in PARTS])
    parts.to_csv(DATA_DIR / "parts.csv", index=False)

    usd = commodity_usd()
    rows = []
    for no, _, _, _, sup, _, base, expo in PARTS:
        should = should_cost_series(usd, expo, QUOTE_DATES[0], base)
        last = None
        for d, f in zip(QUOTE_DATES, BEHAVIOUR[no]):
            price = last if f is None else round(float(should.asof(pd.Timestamp(d))) * f, 4)
            rows.append({"quote_date": d, "part_no": no, "supplier": sup, "unit_price": price, "currency": "USD"})
            last = price
    pd.DataFrame(rows).to_csv(DATA_DIR / "quotes.csv", index=False)
    print(f"✔ data/parts.csv（{len(parts)} 個料件）  ✔ data/quotes.csv（{len(rows)} 筆報價，模擬資料）")


if __name__ == "__main__":
    main()
