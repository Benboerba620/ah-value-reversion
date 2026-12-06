import copy

import numpy as np
import pandas as pd
import pytest

from avr.config import load
from avr.strategy import combined_percentile_series, plan, replay


@pytest.fixture
def rules():
    r = copy.deepcopy(load().rules)
    r["grid"].update({"replay_years": 1, "step_pct": 10, "max_lots": 3, "exit_percentile": 50,
                      "stop_loss_pct": None, "halt_on_fundamental_break": True, "cooldown_days": 0})
    return r


def make_price(closes, start="2025-01-01", lows=None, opens=None):
    d = pd.bdate_range(start, periods=len(closes))
    closes = np.asarray(closes, float)
    opens = np.asarray(opens if opens is not None else closes, float)
    lows = np.asarray(lows if lows is not None else np.minimum(opens, closes), float)
    return pd.DataFrame({"date": d, "open": opens, "high": np.maximum(opens, closes), "low": lows, "close": closes})


def pct_frame(price, values):
    return pd.DataFrame({"date": price["date"], "percentile": values})


def test_entry_next_open_then_exit(rules):
    px = make_price([10] * 30 + [11] * 10 + [12] * 30, opens=[10] * 30 + [10.5] + [11] * 9 + [12] * 30)
    pcts = [80.0] * 29 + [5.0] + [20.0] * 20 + [60.0] * 20   # 第 30 天收盘出信号，第 51 天回到 60
    rp = replay(px, pct_frame(px, pcts), None, rules, require_cashflow=False)
    buys = [t for t in rp["trades"] if t["side"] == "buy"]
    sells = [t for t in rp["trades"] if t["side"] == "sell"]
    assert buys[0]["date"] == px["date"].iloc[30].strftime("%Y-%m-%d") and buys[0]["price"] == 10.5
    assert sells[0]["date"] == px["date"].iloc[51].strftime("%Y-%m-%d")
    assert rp["summary"]["campaigns"] == 1 and rp["open_position"] is None


def test_grid_adds_on_intraday_low_and_gap(rules):
    closes = [10] * 20 + [9.5, 9.2, 8.0, 7.0, 7.0]
    lows = [10] * 20 + [9.4, 8.95, 7.9, 6.9, 6.9]
    opens = [10] * 20 + [9.8, 9.3, 7.5, 7.2, 7.0]
    px = make_price(closes, lows=lows, opens=opens)
    pcts = [5.0] * len(px)
    rp = replay(px, pct_frame(px, pcts), None, rules, require_cashflow=False)
    buys = [t for t in rp["trades"] if t["side"] == "buy"]
    assert buys[0]["price"] == 10.0                    # 第 2 天开盘首格
    assert buys[1]["price"] == pytest.approx(9.0)      # 盘中碰到 9.0
    assert buys[2]["price"] == pytest.approx(7.5)      # 跳空低开在 8.1 以下，按开盘价
    assert len(buys) == 3                              # 最多 3 格


def test_stop_loss_and_cooldown(rules):
    rules["grid"]["stop_loss_pct"] = 20
    rules["grid"]["max_lots"] = 1
    rules["grid"]["cooldown_days"] = 30
    closes = [10] * 3 + [7.9] + [8.0] * 40
    px = make_price(closes)
    rp = replay(px, pct_frame(px, [5.0] * len(px)), None, rules, require_cashflow=False)
    sells = [t for t in rp["trades"] if t["side"] == "sell"]
    assert sells and sells[0]["reason"] == "触发止损"
    buys = [t for t in rp["trades"] if t["side"] == "buy"]
    gap = (pd.Timestamp(buys[1]["date"]) - pd.Timestamp(sells[0]["date"])).days
    assert gap >= 30


def test_no_entry_without_cashflow_and_halt(rules):
    px = make_price([10] * 10 + [8.9] * 10, start="2025-03-01")
    fin_years = list(range(2019, 2024))
    good = pd.DataFrame({"fiscal_year": fin_years, "available_date": pd.NaT, "statement_type": "general",
                         "ocf": [10.0] * 5, "capex": [1.0] * 5, "net_profit": [8.0] * 5, "debt": 0.0, "cash": 1.0})
    rp = replay(px, pct_frame(px, [5.0] * len(px)), good, rules, require_cashflow=True)
    assert any(t["side"] == "buy" for t in rp["trades"])
    rp2 = replay(px, pct_frame(px, [5.0] * len(px)), None, rules, require_cashflow=True)
    assert rp2["trades"] == []


def test_no_signal_when_percentile_missing(rules):
    px = make_price([10] * 30)
    rp = replay(px, pct_frame(px, [np.nan] * 30), None, rules, require_cashflow=False)
    assert not rp["ok"] or rp["trades"] == []


def test_combined_any_all():
    d = pd.date_range("2010-01-01", periods=600, freq="7D")
    pb = pd.DataFrame({"date": d, "value": np.r_[np.linspace(2, 3, 599), 1.0]})
    pe = pd.DataFrame({"date": d, "value": np.r_[np.linspace(10, 20, 599), 30.0]})
    start = d[-1] - pd.Timedelta(days=30)
    a = combined_percentile_series({"pb": pb, "pe_ttm": pe}, ["pb", "pe_ttm"], "any", 10, 5, start)
    b = combined_percentile_series({"pb": pb, "pe_ttm": pe}, ["pb", "pe_ttm"], "all", 10, 5, start)
    assert a["percentile"].iloc[-1] < 1 and b["percentile"].iloc[-1] == 100


def test_plan_levels(rules):
    rules["grid"]["stop_loss_pct"] = 30
    p = plan(100.0, 2.0, 3.0, rules)
    assert p["levels"] == [100.0, 90.0, 81.0]
    assert p["target_price_at_median"] == 150.0
    assert p["stop_line_if_full"] < p["avg_cost_if_full"]
