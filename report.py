"""產出圖表與每日摘要報告（reports/）。

用法：python report.py
"""
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager

from config import ALERT_THRESHOLD, ALERT_WINDOW, BASE_DATE, COMMODITIES
from model import DATA_DIR, alerts, cost_index, load_prices, sensitivity

OUT = Path(__file__).parent / "reports"

# 中文字型：依序嘗試常見字型
for f in ["Microsoft JhengHei", "PingFang TC", "Noto Sans CJK TC", "Noto Sans CJK JP", "Heiti TC"]:
    if any(f == x.name for x in font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = f
        break
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["axes.spines.top"] = False
plt.rcParams["axes.spines.right"] = False

COLORS = ["#2563eb", "#16a34a", "#d97706", "#9333ea", "#dc2626"]


def pct_change(s: pd.Series, days: int) -> float:
    return s.iloc[-1] / s.iloc[-1 - days] - 1 if len(s) > days else float("nan")


def chart_prices(prices: pd.DataFrame) -> Path:
    p = prices[prices.index >= pd.Timestamp(BASE_DATE)]
    rebased = p / p.iloc[0] * 100
    fig, ax = plt.subplots(figsize=(10, 5))
    for (key, s), c in zip(rebased.items(), COLORS):
        ax.plot(s.index, s, label=COMMODITIES[key]["name"], color=c, lw=1.8)
    ax.axhline(100, color="#999", lw=0.8, ls="--")
    ax.set_title(f"電池原物料價格走勢（{p.index[0]:%Y-%m-%d} = 100）", fontsize=14)
    ax.set_ylabel("指數")
    ax.legend(frameon=False, ncol=5, loc="upper left")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    path = OUT / "commodity_trend.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def chart_index(cell: pd.Series) -> Path:
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(cell.index, cell, color="#0f172a", lw=2)
    ax.fill_between(cell.index, 100, cell, where=cell >= 100, color="#dc2626", alpha=0.12)
    ax.fill_between(cell.index, 100, cell, where=cell < 100, color="#16a34a", alpha=0.12)
    ax.axhline(100, color="#999", lw=0.8, ls="--")
    ax.annotate(f"{cell.iloc[-1]:.1f}", (cell.index[-1], cell.iloc[-1]),
                xytext=(6, 0), textcoords="offset points", va="center", fontsize=11)
    ax.set_title("示意氧化物固態電池芯｜材料成本指數（基期 = 100）", fontsize=14)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    path = OUT / "cell_cost_index.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def chart_sensitivity(sens: pd.Series) -> Path:
    fig, ax = plt.subplots(figsize=(8, 3.8))
    s = sens.sort_values()
    ax.barh(s.index, s.values, color="#2563eb")
    for y, v in enumerate(s.values):
        ax.text(v + 0.02, y, f"+{v:.2f}%", va="center")
    ax.set_title("原物料單獨上漲 10%，電芯成本增加幾 %", fontsize=13)
    ax.set_xlim(0, s.max() * 1.3)
    fig.tight_layout()
    path = OUT / "sensitivity.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def write_summary(prices: pd.DataFrame, cell: pd.Series, sens: pd.Series) -> Path:
    fx = pd.read_csv(DATA_DIR / "fx.csv", parse_dates=["date"]).set_index("date")
    cny = fx["CNY"].iloc[-1]
    lines = [
        f"# 電池原物料追蹤日報（{date.today():%Y-%m-%d}）",
        "",
        f"資料日期：{prices.index[-1]:%Y-%m-%d}　匯率 USD/CNY = {cny:.4f}，USD/EUR = {fx['EUR'].iloc[-1]:.4f}",
        "",
        "| 原物料 | 收盤（元/噸） | 約合 USD/噸 | 近 1 月 | 近 3 月 | 近 1 年 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key, s in prices.items():
        lines.append(
            f"| {COMMODITIES[key]['name']} | {s.iloc[-1]:,.0f} | {s.iloc[-1] / cny:,.0f} | "
            f"{pct_change(s, 20):+.1%} | {pct_change(s, 60):+.1%} | {pct_change(s, 245):+.1%} |"
        )
    lines += [
        "",
        f"**電芯材料成本指數：{cell.iloc[-1]:.1f}**（基期 {cell.index[0]:%Y-%m-%d} = 100；"
        f"近 1 月 {pct_change(cell, 20):+.1%}）",
        "",
        f"## 警示（近 {ALERT_WINDOW} 個交易日漲跌 ≥ {ALERT_THRESHOLD:.0%}）",
    ]
    hits = alerts(prices)
    lines += [f"- {'⬆' if c > 0 else '⬇'} {n}：{c:+.1%}" for n, c in hits] or ["- 無"]
    lines += [
        "",
        "## 敏感度（單一原物料 +10%）",
        *[f"- {n}：電芯成本 +{v:.2f}%" for n, v in sens.items()],
        "",
        "![原物料走勢](commodity_trend.png)",
        "![成本指數](cell_cost_index.png)",
        "![敏感度](sensitivity.png)",
        "",
        "> 成本結構為依公開資料推估的示意值，非任何公司實際數據。",
    ]
    path = OUT / "summary.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main() -> None:
    OUT.mkdir(exist_ok=True)
    prices = load_prices()
    cell, _ = cost_index(prices)
    sens = sensitivity()
    for p in [chart_prices(prices), chart_index(cell), chart_sensitivity(sens),
              write_summary(prices, cell, sens)]:
        print(f"✔ {p.relative_to(Path(__file__).parent)}")


if __name__ == "__main__":
    main()
