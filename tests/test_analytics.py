import pytest
import numpy as np
import pandas as pd

from avr.analytics import available_financials, cash_view, combine, metric_view, percentile_path
from conftest import weekly

P_CASH = {"years": 5, "ocf_positive_min_years": 5, "fcf_positive_min_years": 4,
          "fcf_to_profit_min": 0.6, "net_debt_to_ocf_max": 3.0}


def test_percentile_basic():
    vals = list(np.linspace(1, 2, 400)) + [1.05]
    df = weekly("2018-01-01", 401, vals)
    v = metric_view(df, "pb", df["date"].iloc[-1], 10, 5)
    assert v.ok
    # 401 个点里 ≤1.05 的：原序列前 ~21 个 + 自己
    assert 4 < v.percentile < 7
    assert v.median > 1.4


def test_short_history_and_stale():
    df = weekly("2024-01-01", 100, np.ones(100))
    v = metric_view(df, "pb", df["date"].iloc[-1], 10, 5)
    assert not v.ok and "不足" in v.note
    old = weekly("2010-01-01", 400, np.ones(400))
    v = metric_view(old, "pb", pd.Timestamp("2026-01-01"), 10, 5)
    assert not v.ok and "过旧" in v.note


def test_negative_pe():
    vals = [10.0] * 399 + [-5.0]
    df = weekly("2018-01-01", 400, vals)
    v = metric_view(df, "pe_ttm", df["date"].iloc[-1], 10, 5)
    assert not v.ok and "亏损" in v.note


def test_lookback_window_excludes_old_values():
    # 前 5 年都是 0.5（很低），后 6 年 1~2；只看近 3 年时，旧的低值不该算进去
    vals = [0.5] * 260 + list(np.linspace(1, 2, 312))
    df = weekly("2015-01-01", len(vals), vals)
    as_of = df["date"].iloc[-1]
    df.loc[df.index[-1], "value"] = 1.1
    full = metric_view(df, "pb", as_of, 20, 5)
    recent = metric_view(df, "pb", as_of, 3, 5)
    assert full.percentile > recent.percentile


def test_percentile_path_has_no_lookahead():
    rng = np.random.RandomState(0)
    vals = np.exp(np.cumsum(rng.normal(0, 0.03, 600)))
    df = weekly("2014-01-01", 600, vals)
    full = percentile_path(df, "pb", 10, 5)
    cut = percentile_path(df.iloc[:450], "pb", 10, 5)
    a = full.iloc[:450]["percentile"].to_numpy()
    b = cut["percentile"].to_numpy()
    assert np.allclose(np.nan_to_num(a, nan=-1), np.nan_to_num(b, nan=-1))
    # 前 5 年没有分位
    assert full["percentile"].iloc[:250].isna().all()
    # 每一点和 metric_view 一致
    i = 500
    mv = metric_view(df, "pb", df["date"].iloc[i], 10, 5)
    assert abs(mv.percentile - full["percentile"].iloc[i]) < 0.01


def test_combine_modes():
    from avr.analytics import MetricView
    a = MetricView("pb", True, percentile=5.0)
    b = MetricView("pe_ttm", True, percentile=40.0)
    bad = MetricView("pe_ttm", False, "x")
    assert combine([a, b], "any") == 5.0
    assert combine([a, b], "all") == 40.0
    assert combine([a, bad], "any") == 5.0
    assert combine([a, bad], "all") is None
    assert combine([bad], "any") is None


def fin_frame(ocf, capex, np_, debt=None, cash=None, start=2020, avail=True):
    n = len(ocf)
    years = list(range(start, start + n))
    return pd.DataFrame({
        "fiscal_year": years,
        "available_date": [pd.Timestamp(f"{y + 1}-03-31") if avail else pd.NaT for y in years],
        "statement_type": ["general"] * n,
        "ocf": ocf, "capex": capex, "net_profit": np_,
        "debt": debt if debt is not None else [0.0] * n, "cash": cash if cash is not None else [10.0] * n,
    })


def test_cash_view_pass_and_fail():
    good = fin_frame([12, 13, 14, 15, 16], [3] * 5, [10] * 5)
    v = cash_view(good, P_CASH, pd.Timestamp("2025-06-01"), 120)
    assert v.ok and v.passed and v.net_debt_to_ocf == 0.0
    bad = fin_frame([12, -1, 14, 15, 16], [3] * 5, [10] * 5)
    v = cash_view(bad, P_CASH, pd.Timestamp("2025-06-01"), 120)
    assert v.ok and v.passed is False
    debt = fin_frame([10] * 5, [1] * 5, [10] * 5, debt=[100] * 5, cash=[10] * 5)
    v = cash_view(debt, P_CASH, pd.Timestamp("2025-06-01"), 120)
    assert v.net_debt_to_ocf == 9.0 and v.passed is False


def test_cash_view_loss_and_missing():
    loss = fin_frame([5] * 5, [1] * 5, [-1] * 5)
    v = cash_view(loss, P_CASH, pd.Timestamp("2025-06-01"), 120)
    assert v.passed is False
    assert any(c["value"] == "累计净利润 ≤ 0" for c in v.checks)
    short = fin_frame([5] * 3, [1] * 3, [4] * 3, start=2022)
    v = cash_view(short, P_CASH, pd.Timestamp("2025-06-01"), 120)
    assert not v.ok
    nocap = fin_frame([5] * 5, [np.nan] * 5, [4] * 5)
    assert not cash_view(nocap, P_CASH, pd.Timestamp("2025-06-01"), 120).ok


def test_available_financials_respects_dates_and_lag():
    f = fin_frame([1] * 5, [0] * 5, [1] * 5)          # 2020~2024，次年 3/31 公布
    assert available_financials(f, pd.Timestamp("2024-03-30"), 120)["fiscal_year"].max() == 2022
    assert available_financials(f, pd.Timestamp("2024-03-31"), 120)["fiscal_year"].max() == 2023
    hk = fin_frame([1] * 5, [0] * 5, [1] * 5, avail=False)  # 没有公告日：年末 + 120 天
    assert available_financials(hk, pd.Timestamp("2024-04-28"), 120)["fiscal_year"].max() == 2022
    assert available_financials(hk, pd.Timestamp("2024-04-29"), 120)["fiscal_year"].max() == 2023


def _fin_roic(**over):
    row = {"fiscal_year": 2024, "available_date": pd.Timestamp("2025-03-31"), "statement_type": "general",
           "ocf": 1, "capex": 0, "net_profit": 1, "debt": 400.0, "cash": 0,
           "pretax_profit": 100.0, "interest_expense": 20.0, "income_tax": 25.0, "equity": 600.0}
    row.update(over)
    return pd.DataFrame([row])


def test_roic_formula():
    from avr.analytics import roic_by_year
    r = roic_by_year(_fin_roic())[0]
    # (100 + 20) × (1 − 25%) ÷ (600 + 400) = 9%
    assert r["roic"] == pytest.approx(9.0)


def test_roic_skips_banks_missing_and_negative_capital():
    from avr.analytics import roic_by_year
    assert roic_by_year(_fin_roic(statement_type="bank")) == []
    assert roic_by_year(_fin_roic(equity=float("nan"))) == []
    assert roic_by_year(_fin_roic(equity=-500.0)) == []
    assert roic_by_year(_fin_roic().drop(columns=["equity"])) == []
    # 税前亏损：不扣税，ROIC 为负
    assert roic_by_year(_fin_roic(pretax_profit=-50.0, income_tax=5.0))[0]["roic"] == pytest.approx(-3.0)


def test_roic_view_uses_only_published_reports():
    from avr.analytics import roic_view
    fin = _fin_roic()
    assert roic_view(fin, pd.Timestamp("2025-03-01"), 120) is None
    assert roic_view(fin, pd.Timestamp("2025-04-01"), 120)["fiscal_year"] == 2024


def test_roic_bank_with_untyped_old_years_and_stale_years():
    from avr.analytics import roic_by_year, roic_view
    old = _fin_roic(fiscal_year=2008, statement_type="unknown", available_date=pd.Timestamp("2009-04-01"))
    new = _fin_roic(statement_type="bank")
    fin = pd.concat([old, new], ignore_index=True)
    assert roic_by_year(fin) == []
    assert roic_view(fin, pd.Timestamp("2025-06-01"), 120) is None
    # 最新一年缺股东权益：不拿更早的年份充数
    fin2 = pd.concat([old, _fin_roic(equity=float("nan"))], ignore_index=True)
    assert roic_view(fin2, pd.Timestamp("2025-06-01"), 120) is None
