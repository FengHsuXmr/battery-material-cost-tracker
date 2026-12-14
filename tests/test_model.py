import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import COMMODITIES
from fetch import parse_sina
from model import cost_index, sensitivity, validate_model


def make_prices(mult: dict) -> pd.DataFrame:
    """基期全部 100，第二天依 mult 調整。"""
    idx = pd.to_datetime(["2025-01-02", "2025-01-03"])
    return pd.DataFrame({k: [100.0, 100.0 * mult.get(k, 1)] for k in COMMODITIES}, index=idx)


def test_index_starts_at_100():
    cell, _ = cost_index(make_prices({}), base_date="2025-01-02")
    assert cell.iloc[0] == pytest.approx(100)
    assert cell.iloc[1] == pytest.approx(100)


def test_lithium_shock_matches_hand_calc():
    # 碳酸鋰 +50%：正極 0.40×0.30 + 電解質 0.15×0.20 = 0.15 → 電芯 +7.5%
    cell, _ = cost_index(make_prices({"lithium_carbonate": 1.5}), base_date="2025-01-02")
    assert cell.iloc[1] == pytest.approx(107.5)


def test_sensitivity_consistent_with_index():
    sens = sensitivity(shock=0.10)
    cell, _ = cost_index(make_prices({"nickel": 1.1}), base_date="2025-01-02")
    assert sens["鎳"] == pytest.approx(cell.iloc[1] - 100)


def test_invalid_model_rejected():
    with pytest.raises(ValueError):
        validate_model({"a": {"share": 0.5, "exposure": {}}})


def test_parse_sina():
    text = ('/*<script>*/\nvar _LC0=([{"d":"2026-12-11","o":"1","h":"1","l":"1","c":"95000.000"},'
            '{"d":"2026-12-14","o":"1","h":"1","l":"1","c":"96000.000"}]);')
    df = parse_sina(text)
    assert list(df.close) == [95000.0, 96000.0]
    assert df.date.iloc[-1] == pd.Timestamp("2026-12-14")
