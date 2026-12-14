import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quotes import judge, should_cost_series


def usd_prices(al_mult: float) -> pd.DataFrame:
    idx = pd.to_datetime(["2026-01-02", "2026-01-05"])
    return pd.DataFrame({"aluminium": [2500.0, 2500.0 * al_mult], "copper": [12000.0, 12000.0]}, index=idx)


def test_should_cost_follows_material_share():
    # 鋁殼 70% 隨鋁價：鋁 -20% → 合理價 -14%
    s = should_cost_series(usd_prices(0.8), {"aluminium": 0.7}, "2026-01-02", 1.00)
    assert s.iloc[0] == pytest.approx(1.00)
    assert s.iloc[1] == pytest.approx(0.86)


def test_unrelated_commodity_has_no_effect():
    s = should_cost_series(usd_prices(1.5), {"copper": 0.8}, "2026-01-02", 10.0)
    assert s.iloc[1] == pytest.approx(10.0)


@pytest.mark.parametrize("dev,expected", [(0.08, "偏高"), (-0.07, "偏低"), (0.03, "合理"), (0.05, "合理")])
def test_judge(dev, expected):
    assert judge(dev, tol=0.05) == expected
