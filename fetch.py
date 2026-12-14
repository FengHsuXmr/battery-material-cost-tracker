"""每日抓取原物料期貨價格與匯率，存成 data/ 底下的 CSV。

用法：python fetch.py
資料來源：
- 新浪財經國內期貨日線（主力連續合約），非官方公開介面，僅供個人研究
- Frankfurter API（歐洲央行參考匯率）
"""
import json
import re
import time
from pathlib import Path

import pandas as pd
import requests

from config import COMMODITIES, FX_BASE, FX_SYMBOLS

DATA_DIR = Path(__file__).parent / "data"
HEADERS = {"User-Agent": "Mozilla/5.0 (ssb-cost-tracker; personal research)"}
SINA_URL = (
    "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/"
    "var%20_{s}=/InnerFuturesNewService.getDailyKLine?symbol={s}"
)
FX_URL = "https://api.frankfurter.dev/v1/{start}..?base={base}&symbols={symbols}"


def parse_sina(text: str) -> pd.DataFrame:
    """把新浪 JSONP 回應轉成 DataFrame（date, open, high, low, close, volume）。"""
    m = re.search(r"\((\[.*\])\)", text, re.S)
    if not m:
        raise ValueError("無法解析回應，格式可能已變更")
    rows = json.loads(m.group(1))
    df = pd.DataFrame(rows).rename(
        columns={"d": "date", "o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
    df["date"] = pd.to_datetime(df["date"])
    cols = [c for c in ["open", "high", "low", "close", "volume"] if c in df]
    df[cols] = df[cols].astype(float)
    return df[["date", *cols]].sort_values("date").reset_index(drop=True)


def fetch_commodity(symbol: str) -> pd.DataFrame:
    r = requests.get(SINA_URL.format(s=symbol), headers=HEADERS, timeout=20)
    r.raise_for_status()
    return parse_sina(r.text)


def parse_fx(payload: dict) -> pd.DataFrame:
    df = pd.DataFrame.from_dict(payload["rates"], orient="index")
    df.index = pd.to_datetime(df.index)
    df.index.name = "date"
    return df.sort_index().reset_index()


def fetch_fx(start: str = "2024-01-01") -> pd.DataFrame:
    url = FX_URL.format(start=start, base=FX_BASE, symbols=",".join(FX_SYMBOLS))
    r = requests.get(url, headers=HEADERS, timeout=20)
    r.raise_for_status()
    return parse_fx(r.json())


def save(df: pd.DataFrame, name: str) -> Path:
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / f"{name}.csv"
    df.to_csv(path, index=False, date_format="%Y-%m-%d")
    return path


def main() -> None:
    for key, info in COMMODITIES.items():
        try:
            df = fetch_commodity(info["symbol"])
            save(df, key)
            last = df.iloc[-1]
            print(f"✔ {info['name']:<5} {len(df):>5} 筆  最新 {last.date:%Y-%m-%d}  {last.close:,.0f} 元/噸")
        except Exception as e:  # 單一商品失敗不影響其他
            print(f"✘ {info['name']} 抓取失敗：{e}")
        time.sleep(1)  # 禮貌性間隔，避免對來源造成負擔
    fx = fetch_fx()
    save(fx, "fx")
    print(f"✔ 匯率   {len(fx):>5} 筆  最新 {fx.iloc[-1].date:%Y-%m-%d}")


if __name__ == "__main__":
    main()
