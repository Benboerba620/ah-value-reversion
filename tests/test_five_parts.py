"""0.3 版：规则按五部分写、右侧买入、可选的应对、仓位建议、细筛状态、赚钱能力稳定、全股票池回测。"""
import copy

import numpy as np
import pandas as pd
import pytest
import yaml

from avr.analytics import correlation_groups
from avr.backtest import summarize
from avr.config import ROOT, ConfigError, load, normalize_rules
from avr.decisions import load as load_decisions
from avr.strategy import plan, replay
from test_config_rules import write_cfg
from test_strategy import make_price, pct_frame


@pytest.fixture
def rules():
    r = copy.deepcopy(load().rules)
    r["grid"].update({"replay_years": 1, "step_pct": 10, "max_lots": 3, "exit_percentile": 50, "stop_loss_pct": None,
                      "halt_on_fundamental_break": True, "cooldown_days": 0, "cost_pct": 0})
    return r


OLD_GRID = """grid:
  replay_years: 5
  step_pct: 8
  max_lots: 5
  exit_percentile: 50
  stop_loss_pct: 30
  halt_on_fundamental_break: true
  cooldown_days: 60
  report_lag_days: 120
"""


def old_layout(text: str) -> str:
    """把新写法改回 0.2 版写法：去掉 strategy/buy/position/respond/risk/replay 和 quality，换回 grid 一段。"""
    data = yaml.safe_load(text)
    for k in ("strategy", "buy", "position", "respond", "risk", "replay", "quality"):
        data.pop(k, None)
    data["pipeline"] = ["valuation", "sector", "cashflow"]
    return yaml.safe_dump(data, allow_unicode=True) + OLD_GRID


def test_old_layout_still_loads(tmp_path):
    cfg = load(write_cfg(tmp_path, edit_rules=old_layout))
    g = cfg.rules["grid"]
    assert g["step_pct"] == 8 and g["entry"] == "left" and g["cost_pct"] == 0
    assert g["take_profit_half_percentile"] is None and g["sell_on_fundamental_break"] is False
    assert cfg.rules["position"] is None and cfg.rules["risk"] is None


def test_new_layout_builds_grid_for_replay():
    r = load().rules
    assert r["strategy"] == "价值回归"
    assert r["pipeline"][-1] == "quality"
    for k in ("entry", "step_pct", "exit_percentile", "stop_loss_pct", "replay_years", "cost_pct"):
        assert k in r["grid"]
    assert r["risk"] is None and r["position"]["correlation_group"] is None
    assert normalize_rules(copy.deepcopy(r))["grid"] == r["grid"]


@pytest.mark.parametrize("edit,msg", [
    (lambda s: s.replace("entry: left", "entry: middle"), "只能是"),
    (lambda s: s.replace("take_profit_half_percentile: null", "take_profit_half_percentile: 60"), "之间"),
    (lambda s: s.replace("risk: null", "risk:\n  drawdown_steps: [10, 70]\n  recover_within_pct: 5\n  wait_days: 20"), "drawdown_steps"),
    (lambda s: s.replace("min_good_years: 4", "min_good_years: 9"), "不能大于"),
])
def test_new_sections_are_checked(tmp_path, edit, msg):
    with pytest.raises(ConfigError, match=msg):
        load(write_cfg(tmp_path, edit_rules=edit))


def test_risk_can_be_set(tmp_path):
    edit = lambda s: s.replace("risk: null", "risk:\n  drawdown_steps: [[10, 70], [15, 50]]\n  recover_within_pct: 5\n  wait_days: 20")  # noqa: E731
    assert load(write_cfg(tmp_path, edit_rules=edit)).rules["risk"]["drawdown_steps"] == [[10, 70], [15, 50]]


def test_right_entry_waits_for_rebound_then_adds_on_rise(rules):
    rules["grid"]["entry"] = "right"
    rules["grid"]["right_ma_days"] = 5
    closes = [10.0] * 10 + [9, 8.5, 8, 7.8] + [8.5, 9.0, 9.2] + [10.2] * 3 + [11.3] * 3
    px = make_price(closes)
    pcts = [80.0] * 9 + [5.0] * (len(px) - 9)
    rp = replay(px, pct_frame(px, pcts), None, rules, require_cashflow=False)
    buys = [t for t in rp["trades"] if t["side"] == "buy"]
    # 信号在第 10 天出现，但一路跌、收盘都在 5 日均线下；第一次收盘站上均线后的下一天开盘才买
    ma = px["close"].rolling(5).mean()
    first_above = next(i for i in range(9, len(px)) if px["close"].iloc[i] > ma.iloc[i])
    assert buys[0]["date"] == px["date"].iloc[first_above + 1].strftime("%Y-%m-%d")
    assert "上涨加格" in buys[1]["reason"] and buys[1]["price"] >= buys[0]["price"] * 1.1 - 1e-9


def test_right_entry_signal_expires_when_valuation_recovers(rules):
    rules["grid"]["entry"] = "right"
    rules["grid"]["right_ma_days"] = 5
    px = make_price([10.0] * 10 + [9, 8.5, 8] + [8.0] * 5 + [12.0] * 5)
    pcts = [80.0] * 10 + [5.0] * 3 + [60.0] * 10   # 还没企稳，估值就回到 60：信号作废
    rp = replay(px, pct_frame(px, pcts), None, rules, require_cashflow=False)
    assert rp["trades"] == []


def test_half_take_profit_then_exit(rules):
    rules["grid"]["take_profit_half_percentile"] = 30
    rules["grid"]["max_lots"] = 1
    px = make_price([10.0] * 10 + [12.0] * 10 + [15.0] * 10)   # 回放至少要 20 个交易日
    pcts = [5.0] * 10 + [35.0] * 10 + [60.0] * 10
    rp = replay(px, pct_frame(px, pcts), None, rules, require_cashflow=False)
    sells = [t for t in rp["trades"] if t["side"] == "sell"]
    assert [s["reason"] for s in sells] == ["估值回升，先卖一半", "估值回到目标分位"]
    assert sells[0]["lots"] == pytest.approx(0.5) and sells[1]["lots"] == pytest.approx(0.5)
    # 首格 10 买入；一半在 12 卖（+20% × 0.5），另一半在 15 卖（+50% × 0.5）
    assert rp["campaigns"][0]["return_on_invested"] == pytest.approx(0.35)
    assert rp["campaigns"][0]["trimmed"] is True


def test_time_stop(rules):
    rules["grid"]["max_hold_years"] = 0.1   # 约 36 天
    px = make_price([10.0] * 60)
    rp = replay(px, pct_frame(px, [5.0] * 2 + [20.0] * 58), None, rules, require_cashflow=False)
    sells = [t for t in rp["trades"] if t["side"] == "sell"]
    assert sells and sells[0]["reason"] == "持有到期，估值仍没回到目标"


def test_cost_lowers_return(rules):
    px = make_price([10.0] * 10 + [12.0] * 10)
    pcts = [5.0] * 10 + [60.0] * 10
    free = replay(px, pct_frame(px, pcts), None, rules, require_cashflow=False)["campaigns"][0]["return_on_invested"]
    rules["grid"]["cost_pct"] = 0.15
    paid = replay(px, pct_frame(px, pcts), None, rules, require_cashflow=False)["campaigns"][0]["return_on_invested"]
    assert free == pytest.approx(0.2) and paid == pytest.approx(12 * 0.9985 / (10 * 1.0015) - 1, abs=1e-4)


def test_plan_sizing_by_status(rules):
    p = plan(10.0, 1.0, 2.0, rules, status="研究中")
    assert p["sizing"]["total_pct"] == rules["position"]["research_pct"]
    assert p["sizing"]["per_lot_pct"] == pytest.approx(rules["position"]["research_pct"] / rules["grid"]["max_lots"], abs=1e-3)
    big = copy.deepcopy(rules)
    big["position"]["confirmed_pct"] = 50
    assert plan(10.0, None, None, big, status="确认可买")["sizing"]["total_pct"] == big["position"]["max_single_pct"]
    rules["grid"]["entry"] = "right"
    assert plan(10.0, None, None, rules)["levels"][1] == pytest.approx(11.0)
    rules["position"] = None
    assert plan(10.0, None, None, rules)["sizing"] is None


def test_decisions_file(tmp_path):
    p = tmp_path / "decisions.yaml"
    p.write_text('研究中: ["600104", "700"]\n确认可买: ["601088.SH"]\n', encoding="utf-8")
    d, problems = load_decisions(p)
    assert d == {"600104.SH": "研究中", "00700.HK": "研究中", "601088.SH": "确认可买"} and problems == []
    p.write_text('看好: ["600104"]\n', encoding="utf-8")
    assert "不认识" in load_decisions(p)[1][0]
    assert load_decisions(tmp_path / "none.yaml") == ({}, [])
    assert load_decisions(ROOT / "config" / "decisions.yaml") == ({}, [])


def test_correlation_groups():
    d = pd.bdate_range("2025-01-01", periods=80)
    rng = np.random.default_rng(0)
    base = rng.normal(0, 0.02, 80)
    mk = lambda r: pd.DataFrame({"date": d, "close": 10 * np.cumprod(1 + r)})  # noqa: E731
    prices = {"A": mk(base), "B": mk(base + rng.normal(0, 0.002, 80)), "C": mk(rng.normal(0, 0.02, 80))}
    assert correlation_groups(prices, 60, 0.7) == [["A", "B"]]


def test_backtest_summary():
    rows = [
        {"strategy_return": 0.2, "buy_and_hold": 0.1, "campaigns": 2, "wins": 1, "holding_now": False},
        {"strategy_return": -0.1, "buy_and_hold": 0.3, "campaigns": 0, "wins": 0, "holding_now": True},
        {"strategy_return": 0.0, "buy_and_hold": 0.5, "campaigns": 0, "wins": 0, "holding_now": False},  # 没信号
        {"strategy_return": None, "buy_and_hold": None, "campaigns": None, "wins": None, "holding_now": None},
    ]
    s = summarize(rows)
    assert (s["stocks"], s["replayed"], s["traded"], s["campaigns"]) == (4, 3, 2, 2)
    assert s["win_rate"] == 0.5 and s["avg_strategy_return"] == pytest.approx(0.05) and s["beat_buy_and_hold"] == 1
