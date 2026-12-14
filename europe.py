"""歐洲視角：LME 國際價 vs. 中國國內價、歐元計價、鋁的 CBAM 碳成本情境。

用法：python europe.py   （需先執行 fetch.py 取得中國價格與匯率）
資料來源：Westmetall 公開的 LME 現貨結算價表格（僅供個人研究）
"""
import time
from io import StringIO
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests

import report  # 沿用字型與樣式設定
from config import (ALU_DIRECT_EMISSION, CBAM_PHASE_IN, CBAM_PRICE_EUR, CHINA_VAT,
                    LME_METALS, LME_YEARS)
from fetch import HEADERS, save
from model import DATA_DIR

OUT = Path(__file__).parent / "reports"
LME_URL = "https://www.westmetall.com/en/markdaten.php?action=table&field={field}&year={year}"


def parse_lme(html: str) -> pd.DataFrame:
    t = pd.read_html(StringIO(html), flavor="bs4")[0]  # 純 Python 解析器，任何 Python 版本都能裝
    t.columns = ["date", "cash", "three_month", "stock"]
    t = t[pd.to_numeric(t["cash"], errors="coerce").notna()].copy()  # 去掉表格內重複表頭
    t["date"] = pd.to_datetime(t["date"], format="%d. %B %Y")
    for c in ["cash", "three_month", "stock"]:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    return t.sort_values("date").reset_index(drop=True)


def fetch_lme() -> None:
    for key, info in LME_METALS.items():
        frames = []
        for year in LME_YEARS:
            r = requests.get(LME_URL.format(field=info["field"], year=year), headers=HEADERS, timeout=30)
            r.raise_for_status()
            frames.append(parse_lme(r.text))
            time.sleep(1)
        df = pd.concat(frames).drop_duplicates("date").sort_values("date")
        save(df, f"lme_{key}")
        print(f"✔ LME {info['name']}  {len(df)} 筆  最新 {df.date.iloc[-1]:%Y-%m-%d}  {df.cash.iloc[-1]:,.0f} USD/噸")


def china_ex_vat_usd(price_cny: pd.Series, usdcny: pd.Series) -> pd.Series:
    """中國含稅人民幣價 → 未稅美元價。"""
    fx = usdcny.reindex(price_cny.index).ffill()
    return price_cny / (1 + CHINA_VAT) / fx


def compare() -> pd.DataFrame:
    fx = pd.read_csv(DATA_DIR / "fx.csv", parse_dates=["date"]).set_index("date")
    rows, series = [], {}
    for key, info in LME_METALS.items():
        lme = pd.read_csv(DATA_DIR / f"lme_{key}.csv", parse_dates=["date"]).set_index("date")["cash"]
        cn = pd.read_csv(DATA_DIR / f"{key}.csv", parse_dates=["date"]).set_index("date")["close"]
        cn_usd = china_ex_vat_usd(cn, fx["CNY"]).reindex(lme.index).ffill()
        series[key] = (lme, cn_usd)
        eur = fx["EUR"].reindex(lme.index).ffill()
        rows.append({
            "金屬": info["name"],
            "LME 現貨 USD/t": lme.iloc[-1],
            "LME 現貨 EUR/t": lme.iloc[-1] * eur.iloc[-1],
            "中國未稅 USD/t": cn_usd.iloc[-1],
            "LME 比中國貴": lme.iloc[-1] / cn_usd.iloc[-1] - 1,
            "LME 今年以來": lme.iloc[-1] / lme[lme.index >= "2026-01-01"].iloc[0] - 1,
        })
    chart_compare(series)
    return pd.DataFrame(rows)


def chart_compare(series: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.2))
    for ax, (key, (lme, cn)) in zip(axes, series.items()):
        ax.plot(lme.index, lme, label="LME 現貨", color="#2563eb", lw=1.6)
        ax.plot(cn.index, cn, label="中國期貨（未稅換算）", color="#dc2626", lw=1.6)
        ax.set_title(f"{LME_METALS[key]['name']}（USD/噸）", fontsize=12)
        ax.grid(axis="y", alpha=0.25)
        ax.tick_params(axis="x", labelrotation=30)
    axes[0].legend(frameon=False, fontsize=9)
    fig.suptitle("國際價（LME）vs. 中國國內價", fontsize=14)
    fig.tight_layout()
    fig.savefig(OUT / "lme_vs_china.png", dpi=150)
    plt.close(fig)


def cbam_scenario(price_eur: float = CBAM_PRICE_EUR, intensity: float = ALU_DIRECT_EMISSION,
                  lme_eur: float | None = None) -> pd.DataFrame:
    """進口原鋁到歐盟，每噸要多付的 CBAM 成本（簡化：碳價固定）。"""
    rows = []
    for year, share in CBAM_PHASE_IN.items():
        cost = intensity * share * price_eur
        row = {"年份": year, "付費比例": share, "CBAM 成本 €/t": cost}
        if lme_eur:
            row["佔鋁價"] = cost / lme_eur
        rows.append(row)
    return pd.DataFrame(rows)


def write_section(cmp: pd.DataFrame, cbam: pd.DataFrame) -> Path:
    lines = [
        "# 歐洲視角：法國敦克爾克廠的原物料成本",
        "",
        "## 國際價 vs. 中國國內價（最新）",
        "",
        "| 金屬 | LME 現貨 USD/t | LME 現貨 EUR/t | 中國未稅 USD/t | LME 比中國貴 | LME 今年以來 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for _, r in cmp.iterrows():
        lines.append(f"| {r['金屬']} | {r['LME 現貨 USD/t']:,.0f} | {r['LME 現貨 EUR/t']:,.0f} | "
                     f"{r['中國未稅 USD/t']:,.0f} | {r['LME 比中國貴']:+.1%} | {r['LME 今年以來']:+.1%} |")
    lines += [
        "",
        f"## 鋁進口歐盟的 CBAM 碳成本情境（碳價 €{CBAM_PRICE_EUR}/t、直接排放 {ALU_DIRECT_EMISSION} tCO2/t 為假設）",
        "",
        "| 年份 | 須付費比例 | CBAM 成本 €/t | 佔目前鋁價 |",
        "|---|---:|---:|---:|",
    ]
    for _, r in cbam.iterrows():
        lines.append(f"| {r['年份']:.0f} | {r['付費比例']:.1%} | {r['CBAM 成本 €/t']:,.1f} | {r.get('佔鋁價', float('nan')):.1%} |")
    lines += ["", "![LME vs 中國](lme_vs_china.png)", "",
              "> 簡化估算：未計入免費配額基準值、進口關稅、歐洲區域升水與運費；鋰在歐洲沒有免費公開報價，以中國價換算為參考。"]
    path = OUT / "europe.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main() -> None:
    OUT.mkdir(exist_ok=True)
    fetch_lme()
    cmp = compare()
    alu_eur = cmp.loc[cmp["金屬"] == "鋁", "LME 現貨 EUR/t"].iloc[0]
    cbam = cbam_scenario(lme_eur=alu_eur)
    print(cmp.round(3).to_string(index=False))
    print(cbam.round(3).to_string(index=False))
    print(f"✔ {write_section(cmp, cbam).name}  ✔ lme_vs_china.png")


if __name__ == "__main__":
    main()
