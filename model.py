"""成本指數模型：把原物料價格變化換算成電芯材料成本的變化。

指數公式（基期 = 100）：
    項目指數_t = 固定比例 + Σ 曝險比例_i × (價格_i,t / 價格_i,基期)
    電芯指數_t = 100 × Σ 項目占比 × 項目指數_t
"""
from pathlib import Path

import pandas as pd

from config import ALERT_THRESHOLD, ALERT_WINDOW, BASE_DATE, CELL_COST_MODEL, COMMODITIES

DATA_DIR = Path(__file__).parent / "data"


def load_prices(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """讀入各商品收盤價，合併成一張表（index=日期，欄=商品）。"""
    frames = []
    for key in COMMODITIES:
        df = pd.read_csv(data_dir / f"{key}.csv", parse_dates=["date"])
        frames.append(df.set_index("date")["close"].rename(key))
    prices = pd.concat(frames, axis=1).sort_index()
    return prices.ffill().dropna()


def validate_model(model: dict = CELL_COST_MODEL) -> None:
    total = sum(v["share"] for v in model.values())
    if abs(total - 1) > 1e-9:
        raise ValueError(f"成本占比合計應為 1，目前為 {total:.3f}")
    for name, v in model.items():
        if sum(v["exposure"].values()) > 1:
            raise ValueError(f"{name} 的原物料曝險合計超過 100%")


def cost_index(prices: pd.DataFrame, model: dict = CELL_COST_MODEL, base_date: str = BASE_DATE):
    """回傳 (電芯成本指數 Series, 各項目指數 DataFrame)。"""
    validate_model(model)
    p = prices[prices.index >= pd.Timestamp(base_date)]
    rel = p / p.iloc[0]  # 相對基期的價格倍數
    items = {}
    for name, v in model.items():
        fixed = 1 - sum(v["exposure"].values())
        idx = pd.Series(fixed, index=rel.index)
        for commodity, w in v["exposure"].items():
            idx = idx + w * rel[commodity]
        items[name] = idx
    items = pd.DataFrame(items)
    shares = pd.Series({k: v["share"] for k, v in model.items()})
    cell = (items * shares).sum(axis=1) * 100
    return cell.rename("電芯材料成本指數"), items * 100


def sensitivity(model: dict = CELL_COST_MODEL, shock: float = 0.10) -> pd.Series:
    """各原物料單獨上漲 shock 時，電芯成本變動幾 %。"""
    out = {}
    for commodity in COMMODITIES:
        out[COMMODITIES[commodity]["name"]] = sum(
            v["share"] * v["exposure"].get(commodity, 0) * shock for v in model.values()
        ) * 100
    s = pd.Series(out)
    return s[s > 0].sort_values(ascending=False)


def alerts(prices: pd.DataFrame, window: int = ALERT_WINDOW, threshold: float = ALERT_THRESHOLD):
    """近 window 個交易日漲跌超過門檻的商品。"""
    chg = prices.iloc[-1] / prices.iloc[-1 - window] - 1
    hits = chg[chg.abs() >= threshold]
    return [(COMMODITIES[k]["name"], c) for k, c in hits.sort_values().items()]
