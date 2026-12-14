import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from europe import cbam_scenario, china_ex_vat_usd, parse_lme


def test_china_ex_vat_usd():
    idx = pd.to_datetime(["2026-12-14"])
    out = china_ex_vat_usd(pd.Series([113_000.0], index=idx), pd.Series([7.0], index=idx))
    assert out.iloc[0] == pytest.approx(100_000 / 7)


def test_cbam_full_phase_in():
    df = cbam_scenario(price_eur=100, intensity=2.0)
    assert df.loc[df["年份"] == 2034, "CBAM 成本 €/t"].iloc[0] == pytest.approx(200)
    assert df["CBAM 成本 €/t"].is_monotonic_increasing


def test_parse_lme():
    html = ("<table><tr><th>date</th><th>cash</th><th>3m</th><th>stock</th></tr>"
            "<tr><td>11. December 2026</td><td>2975.00</td><td>2757.00</td><td>209425</td></tr>"
            "<tr><td>10. December 2026</td><td>3080.00</td><td>2812.00</td><td>210000</td></tr></table>")
    df = parse_lme(html)
    assert df.date.iloc[0] == pd.Timestamp("2026-12-10")
    assert df.cash.iloc[-1] == 2975.0
