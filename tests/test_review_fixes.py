"""独立审查发现的问题，每条一个回归测试。"""
import numpy as np
import pandas as pd
import pytest

from avr.analytics import available_financials, cash_view, percentile_path
from avr.config import ROOT, ConfigError, load
from avr.reasons import parse_card
from avr.sources import Cache, SourceChain, load_source
from avr.sources.base import DataSource
from test_config_rules import write_cfg

P_CASH = {"years": 3, "ocf_positive_min_years": 3, "fcf_positive_min_years": 3,
          "fcf_to_profit_min": 0.5, "net_debt_to_ocf_max": 3.0}


def test_csv_beats_cache_of_later_source(tmp_path):
    class Net(DataSource):
        name = "net"

        def valuation(self, symbol, metric):
            return pd.DataFrame({"date": ["2024-01-01"], "value": [9.9]})

    cache = Cache(tmp_path / "cache", {"valuation": 100})
    SourceChain([], cache=cache, sources=[Net()]).get("valuation", "600519.SH", "pb")   # 先有缓存
    custom = tmp_path / "custom"
    (custom / "valuation").mkdir(parents=True)
    (custom / "valuation" / "600519.SH_pb.csv").write_text("date,value\n2024-01-01,1.1\n", encoding="utf-8")
    chain = SourceChain([], cache=cache, sources=[load_source("csv", root=custom), Net()])
    assert chain.get("valuation", "600519.SH", "pb")["value"].iloc[0] == 1.1


def test_check_catches_broken_rule_and_source(tmp_path):
    bad_rule = ROOT / "avr" / "rules" / "zz_syntax.py"
    bad_src = ROOT / "avr" / "sources" / "zz_nosrc_source.py"
    bad_rule.write_text("def evaluate(ctx, symbol)\n    return None\n", encoding="utf-8")
    bad_src.write_text("X = 1\n", encoding="utf-8")
    try:
        d = write_cfg(tmp_path, edit_rules=lambda s: s.replace("  - cashflow ", "  - cashflow\n  - zz_syntax "),
                      edit_settings=lambda s: s.replace("sources: [csv, akshare]", "sources: [csv, zz_nosrc, akshare]"))
        with pytest.raises(ConfigError) as e:
            load(d)
        msg = str(e.value)
        assert "zz_syntax.py 加载不了" in msg and "语法错误" in msg
        assert "zz_nosrc_source.py 加载不了" in msg and "Source" in msg
    finally:
        bad_rule.unlink()
        bad_src.unlink()


def test_exit_must_be_above_entry(tmp_path):
    with pytest.raises(ConfigError) as e:
        load(write_cfg(tmp_path, edit_rules=lambda s: s.replace("exit_percentile: 50", "exit_percentile: 5")))
    assert "exit_percentile" in str(e.value)


def test_hk_non_december_fiscal_year():
    fin = pd.DataFrame({"fiscal_year": [2026], "period_end": [pd.Timestamp("2026-03-31")], "available_date": [pd.NaT],
                        "statement_type": ["unknown"], "ocf": [1.0], "capex": [0.0], "net_profit": [1.0], "debt": [0.0], "cash": [0.0]})
    assert len(available_financials(fin, pd.Timestamp("2026-07-29"), 120)) == 1   # 3/31 + 120 天
    assert len(available_financials(fin, pd.Timestamp("2026-07-28"), 120)) == 0


def test_missing_debt_is_not_net_cash():
    fin = pd.DataFrame({"fiscal_year": [2021, 2022, 2023], "available_date": pd.NaT, "statement_type": "general",
                        "ocf": [5.0] * 3, "capex": [1.0] * 3, "net_profit": [4.0] * 3, "debt": [np.nan] * 3, "cash": [np.nan] * 3})
    v = cash_view(fin, P_CASH, pd.Timestamp("2024-06-01"), 120)
    assert not v.ok and "负债" in v.note


def test_negative_points_blank_percentile():
    d = pd.date_range("2010-01-01", periods=600, freq="7D")
    vals = np.r_[np.linspace(10, 20, 590), [-3.0] * 10]
    path = percentile_path(pd.DataFrame({"date": d, "value": vals}), "pe_ttm", 10, 5)
    assert len(path) == 600 and path["percentile"].iloc[-10:].isna().all()
    assert path["percentile"].iloc[-11] == pytest.approx(100.0)


def test_bom_reason_card():
    text = "﻿---\nsymbol: 600519\nverdict: temporary\nupdated: 2026-12-01\nsources:\n  - title: t\n    url: https://a.com\n    date: 2026-11-01\n---\n正文\n"
    card, errs = parse_card(text, "x.md")
    assert card and not errs


def test_csv_profile_blank_industry(tmp_path):
    (tmp_path / "profile.csv").write_text("symbol,name,industry\n600519,贵州茅台,\n", encoding="utf-8")
    prof = load_source("csv", root=tmp_path).profile("600519")
    assert prof["industry"] == "" and prof["name"] == "贵州茅台"


def test_bad_symbol_gives_message(capsys):
    from avr.__main__ import main
    assert main(["run", "--symbols", "abc"]) == 1
    assert "看不懂的股票代码" in capsys.readouterr().err
    assert main(["probe", "abc"]) == 1
