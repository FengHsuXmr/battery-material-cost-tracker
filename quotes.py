"""報價檢核：依原物料行情算出每個料件的「合理價」，與供應商實際報價比對。

合理價公式（以第一次議定價格為基準）：
    合理價_t = 基準價 × ( 固定比例 + Σ 曝險比例_i × 原料價_i,t / 原料價_i,基準日 )
原料價一律換算為「未稅美元」，與美元報價同一基礎。

輸入：data/parts.csv（料件主檔）、data/quotes.csv（報價紀錄）
輸出：reports/quote_check.md
用法：python quotes.py
"""
from pathlib import Path

import pandas as pd

from config import CHINA_VAT, COMMODITIES, QUOTE_TOLERANCE
from model import DATA_DIR, load_prices

OUT = Path(__file__).parent / "reports" / "quote_check.md"


def commodity_usd() -> pd.DataFrame:
    """各原物料每日價格：人民幣含稅 → 美元未稅。"""
    prices = load_prices()
    fx = pd.read_csv(DATA_DIR / "fx.csv", parse_dates=["date"]).set_index("date")["CNY"]
    fx = fx.reindex(prices.index).ffill().bfill()
    return prices.div(1 + CHINA_VAT).div(fx, axis=0)


def should_cost_series(usd: pd.DataFrame, exposure: dict, base_date, base_price: float) -> pd.Series:
    """自基準日起，每日的合理價。"""
    p = usd[usd.index >= pd.Timestamp(base_date)]
    rel = p / p.iloc[0]
    factor = pd.Series(1 - sum(exposure.values()), index=p.index)
    for c, w in exposure.items():
        factor = factor + w * rel[c]
    return base_price * factor


def judge(dev: float, tol: float = QUOTE_TOLERANCE) -> str:
    if dev > tol:
        return "偏高"
    if dev < -tol:
        return "偏低"
    return "合理"


def load_inputs():
    parts = pd.read_csv(DATA_DIR / "parts.csv")
    quotes = pd.read_csv(DATA_DIR / "quotes.csv", parse_dates=["quote_date"]).sort_values("quote_date")
    return parts, quotes


def analyse():
    """回傳 (逐筆檢核表, 各料件每日合理價與有效報價)。"""
    parts, quotes = load_inputs()
    usd = commodity_usd()
    commodity_cols = [c for c in COMMODITIES if c in parts.columns]
    checks, series = [], {}
    for part in parts.itertuples(index=False):
        q = quotes[quotes.part_no == part.part_no]
        if q.empty:
            continue
        exposure = {c: getattr(part, c) for c in commodity_cols if getattr(part, c) > 0}
        base = q.iloc[0]
        should = should_cost_series(usd, exposure, base.quote_date, base.unit_price)
        quote_daily = q.set_index("quote_date")["unit_price"].reindex(should.index, method="ffill")
        series[part.part_no] = {"part": part, "exposure": exposure, "should": should, "quote": quote_daily, "quotes": q}
        prev = None
        for r in q.itertuples(index=False):
            fair = float(should.asof(r.quote_date))
            dev = r.unit_price / fair - 1
            mat_chg = fair / prev[1] - 1 if prev else None       # 原料推動的合理價變化
            price_chg = r.unit_price / prev[0] - 1 if prev else None  # 供應商實際調價
            checks.append({
                "日期": r.quote_date, "料號": part.part_no, "料件": part.name, "供應商": part.supplier,
                "單位": part.unit, "報價": r.unit_price, "合理價": fair, "偏離": dev, "判定": judge(dev),
                "合理價變動": mat_chg, "報價變動": price_chg,
                "年化差額": (r.unit_price - fair) * part.annual_qty,
            })
            prev = (r.unit_price, fair)
    return pd.DataFrame(checks), series


def latest(checks: pd.DataFrame) -> pd.DataFrame:
    return checks.sort_values("日期").groupby("料號").tail(1).sort_values("偏離", ascending=False)


def today_view(checks: pd.DataFrame, series: dict) -> pd.DataFrame:
    """現行有效報價 vs. 最新資料日的合理價：原料在報價後才變動，也能即時發現。"""
    rows = []
    for no, s in series.items():
        part, should, q = s["part"], s["should"], s["quotes"]
        last_q = q.iloc[-1]
        fair_then = float(should.asof(last_q.quote_date))
        fair_now = float(should.iloc[-1])
        dev = last_q.unit_price / fair_now - 1
        rows.append({
            "料號": no, "料件": part.name, "供應商": part.supplier, "單位": part.unit,
            "報價日": last_q.quote_date, "現行報價": last_q.unit_price, "報價日合理價": fair_then,
            "今日合理價": fair_now, "報價後原料推動": fair_now / fair_then - 1,
            "偏離": dev, "判定": judge(dev), "年化差額": (last_q.unit_price - fair_now) * part.annual_qty,
            "資料日": should.index[-1],
        })
    return pd.DataFrame(rows).sort_values("偏離", ascending=False)


def advice(row) -> str:
    if row["判定"] == "偏高":
        if row["報價後原料推動"] < -QUOTE_TOLERANCE / 2:
            return f"報價後原料已使合理價下降 {-row['報價後原料推動']:.1%}，要求依原料降價"
        return "長期高於合理價，要求拆解報價或導入第二供應商"
    if row["判定"] == "偏低":
        return "明顯低於合理價，確認規格、品質或是否報錯"
    return "—"


def write_report(checks: pd.DataFrame, today: pd.DataFrame) -> Path:
    high = today[today["判定"] == "偏高"]
    lines = [
        "# 供應商報價檢核（模擬資料）", "",
        f"資料日 {today['資料日'].iloc[0]:%Y-%m-%d}；容許偏離 ±{QUOTE_TOLERANCE:.0%}；"
        "合理價＝基準報價依原物料（未稅美元）變動調整。", "",
        f"**現行報價偏高 {len(high)} 項，依年用量估算潛在年節省約 USD {high['年化差額'].sum():,.0f}。**", "",
        "## 現行報價 vs. 今日合理價", "",
        "| 料件 | 供應商 | 報價日 | 現行報價 | 今日合理價 | 報價後原料推動 | 偏離 | 判定 | 年化差額 (USD) | 建議 |",
        "|---|---|---|---:|---:|---:|---:|---|---:|---|",
    ]
    for _, r in today.iterrows():
        lines.append(f"| {r['料件']}（{r['料號']}） | {r['供應商']} | {r['報價日']:%Y-%m-%d} | {r['現行報價']:.4f} | "
                     f"{r['今日合理價']:.4f} | {r['報價後原料推動']:+.1%} | {r['偏離']:+.1%} | {r['判定']} | "
                     f"{r['年化差額']:,.0f} | {advice(r)} |")
    lines += ["", "## 歷次報價紀錄（報價當日檢核）", "",
              "| 日期 | 料件 | 報價 | 合理價 | 偏離 | 判定 |", "|---|---|---:|---:|---:|---|"]
    for _, r in checks.sort_values(["料號", "日期"]).iterrows():
        lines.append(f"| {r['日期']:%Y-%m-%d} | {r['料件']} | {r['報價']:.4f} | {r['合理價']:.4f} | {r['偏離']:+.1%} | {r['判定']} |")
    lines += ["", "> 料件、供應商與報價皆為模擬資料；替換 data/parts.csv、data/quotes.csv 即可套用實際報價。"]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    return OUT


def main() -> None:
    checks, series = analyse()
    today = today_view(checks, series)
    for _, r in today.iterrows():
        print(f"{r['料件']:<6} 現行 {r['現行報價']:>8.4f}  今日合理 {r['今日合理價']:>8.4f}  {r['偏離']:+6.1%}  {r['判定']}  {advice(r)}")
    print(f"✔ {write_report(checks, today).name}")


if __name__ == "__main__":
    main()
