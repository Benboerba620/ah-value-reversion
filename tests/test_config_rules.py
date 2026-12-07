import copy
import shutil

import numpy as np
import pandas as pd
import pytest

from avr.config import ROOT, ConfigError, load
from avr.rules import RuleContext, available_rules, load_rule
from avr.sources import SourceChain
from avr.sources.base import DataSource


def write_cfg(tmp_path, edit_rules=None, edit_settings=None):
    d = tmp_path / "config"
    shutil.copytree(ROOT / "config", d)
    for name, edit in (("rules.yaml", edit_rules), ("settings.yaml", edit_settings)):
        if edit:
            p = d / name
            p.write_text(edit(p.read_text(encoding="utf-8")), encoding="utf-8")
    return d


def test_default_config_loads():
    cfg = load()
    assert cfg.rules["pipeline"] == ["valuation", "sector", "cashflow", "quality"]


@pytest.mark.parametrize("edit,msg", [
    (lambda s: s.replace("max_percentile: 10", "max_percentile: 150"), "超出范围"),
    (lambda s: s.replace("mode: any", "mode: some"), "只能是"),
    (lambda s: s.replace("  - cashflow ", "  - cashflo "), "找不到对应文件"),
    (lambda s: s.replace("step_pct: 8", "step_pct: 八"), "应该是数字"),
    (lambda s: s.replace("\n  years: 5\n", "\n  years: 3\n"), "不能大于"),
    (lambda s: s + "\nvaluaton:\n  a: 1\n", "不认识"),
    (lambda s: s.replace("metrics: [pb, pe_ttm]", "metrics: [pb, roe]"), "不认识"),
])
def test_bad_rules_are_explained(tmp_path, edit, msg):
    with pytest.raises(ConfigError) as e:
        load(write_cfg(tmp_path, edit_rules=edit))
    assert msg in str(e.value)


def test_bad_settings(tmp_path):
    with pytest.raises(ConfigError) as e:
        load(write_cfg(tmp_path, edit_settings=lambda s: s.replace("sources: [csv, akshare]", "sources: [csv, wind]")))
    assert "wind" in str(e.value)
    with pytest.raises(ConfigError) as e:
        load(write_cfg(tmp_path / "b", edit_settings=lambda s: s.replace('code: "000300"', "code: 300")))
    assert "加引号" in str(e.value)


def test_yaml_syntax_error(tmp_path):
    with pytest.raises(ConfigError) as e:
        load(write_cfg(tmp_path, edit_rules=lambda s: s + "\n  bad: [unclosed\n"))
    assert "格式写错" in str(e.value)


def test_custom_rule_section_allowed(tmp_path):
    rules_dir = ROOT / "avr" / "rules"
    custom = rules_dir / "zz_test_rule.py"
    custom.write_text((rules_dir / "TEMPLATE.py").read_text(encoding="utf-8"), encoding="utf-8")
    try:
        d = write_cfg(tmp_path, edit_rules=lambda s: s.replace("  - cashflow ", "  - cashflow\n  - zz_test_rule ") + "\nzz_test_rule:\n  min_profit: 1\n")
        cfg = load(d)
        assert "zz_test_rule" in cfg.rules["pipeline"]
        assert "zz_test_rule" in available_rules()
        mod = load_rule("zz_test_rule")
        assert mod.TITLE
    finally:
        custom.unlink()


# ---------- 规则行为 ----------

class Fake(DataSource):
    name = "fake"

    def __init__(self, pb, pe, industry="工业", fin=None):
        self.pb, self.pe, self.industry, self.fin = pb, pe, industry, fin
        self.profile_calls = 0

    def valuation(self, symbol, metric):
        return self.pb if metric == "pb" else self.pe

    def profile(self, symbol):
        self.profile_calls += 1
        return {"name": "x", "industry": self.industry}

    def financials(self, symbol):
        if self.fin is None:
            from avr.sources.base import NoData
            raise NoData()
        return self.fin


def val(last, n=600, lo=1.0, hi=2.0):
    d = pd.date_range(end="2026-11-27", periods=n, freq="7D")
    return pd.DataFrame({"date": d, "value": np.r_[np.linspace(lo, hi, n - 1), last]})


AS_OF = pd.Timestamp("2026-11-30")


def ctx_for(src):
    return RuleContext(SourceChain([], sources=[src]), copy.deepcopy(load().rules), AS_OF)


def test_cyclical_in_any_mode_uses_pb_only():
    # 周期股在 any 模式下也只看 PB：PE 的分位不能参与，回放用的指标也只有 PB
    src = Fake(val(1.5), val(5, lo=10, hi=20), industry="原材料/钢铁")
    res = load_rule("valuation").evaluate(ctx_for(src), "600000.SH")
    assert res.metrics["metrics_used"] == ["pb"] and res.metrics["cyclical"] is True
    assert res.passed is False            # PB 在中间，虽然 PE 很低也不算
    src2 = Fake(val(1.5), val(5, lo=10, hi=20), industry="可选消费/家电")
    assert load_rule("valuation").evaluate(ctx_for(src2), "600000.SH").passed is True


def test_negative_pb_not_cheap():
    src = Fake(val(-0.5), val(30, lo=10, hi=20))
    res = load_rule("valuation").evaluate(ctx_for(src), "600000.SH")
    assert res.passed is not True and "净资产为负" in res.summary


def test_cyclical_uses_pb_only_in_all_mode():
    src = Fake(val(0.9), val(30, lo=10, hi=20), industry="原材料/钢铁")
    c = ctx_for(src)
    c.rules["valuation"]["mode"] = "all"
    res = load_rule("valuation").evaluate(c, "600000.SH")
    assert res.passed is True and res.metrics["cyclical"] is True and src.profile_calls == 1
    src2 = Fake(val(0.9), val(30, lo=10, hi=20), industry="可选消费/家电")
    c2 = ctx_for(src2)
    c2.rules["valuation"]["mode"] = "all"
    assert load_rule("valuation").evaluate(c2, "600000.SH").passed is False


def test_valuation_missing_data():
    class NoVal(DataSource):
        name = "noval"
    res = load_rule("valuation").evaluate(ctx_for(NoVal()), "600000.SH")
    assert res.passed is None


def test_sector_rule():
    fin = pd.DataFrame({"fiscal_year": [2024], "available_date": [pd.NaT], "statement_type": ["bank"],
                        "ocf": [1.0], "capex": [0.0], "net_profit": [1.0], "debt": [0.0], "cash": [0.0]})
    assert load_rule("sector").evaluate(ctx_for(Fake(None, None, industry="地产")), "01109.HK").passed is False
    assert load_rule("sector").evaluate(ctx_for(Fake(None, None, industry="", fin=fin)), "600036.SH").passed is False
    assert load_rule("sector").evaluate(ctx_for(Fake(None, None, industry="工业/机械")), "600000.SH").passed is True


def test_rule_exception_does_not_crash_pipeline(cfg, tmp_path):
    from avr import pipeline
    from avr.sources.demo_source import END
    rules_dir = ROOT / "avr" / "rules"
    bad = rules_dir / "zz_boom.py"
    bad.write_text("TITLE='炸'\ndef evaluate(ctx, symbol):\n    raise RuntimeError('故意出错')\n", encoding="utf-8")
    try:
        cfg.rules["pipeline"] = ["valuation", "zz_boom"]
        cfg.settings["universe"] = [{"type": "index", "code": "DEMO"}]
        info = pipeline.run(cfg, chain=SourceChain(["demo"]), as_of=END, out_dir=tmp_path / "o",
                            reasons_dir=tmp_path / "r", mode="demo", log=lambda m: None)
        errs = [s for s in info["stocks"] if s["status"] == "error"]
        assert errs and "故意出错" in errs[0]["steps"]["zz_boom"]["summary"]
    finally:
        bad.unlink()
