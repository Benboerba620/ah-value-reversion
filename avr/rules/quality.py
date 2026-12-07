"""第 4 步：赚钱能力稳定（ROIC 近几年稳不稳）。参数在 rules.yaml 的 quality 段，ROIC 的算法在 avr/analytics.py 的 roic_by_year。

用来挡掉偶尔赚一年钱的公司：最近 years 个财年里，ROIC ≥ roic_min 的年数要至少 min_good_years 年。
只看参考日期当天已经公布的年报。
"""
from __future__ import annotations

from ..analytics import available_financials, roic_by_year
from . import RuleContext, RuleResult

TITLE = "赚钱能力稳定"


def evaluate(ctx: RuleContext, symbol: str) -> RuleResult:
    p = ctx.params("quality")
    fin = ctx.fetch("financials", symbol)
    if fin is None:
        return RuleResult(None, "取不到年报：" + ctx.error("financials", symbol)[:120])
    avail = available_financials(fin, ctx.as_of, ctx.rules["grid"]["report_lag_days"])
    rows = roic_by_year(avail)[-p["years"]:]
    if len(rows) < p["years"]:
        return RuleResult(None, f"能算出 ROIC 的年报只有 {len(rows)} 年，不足 {p['years']} 年")
    good = [r for r in rows if r["roic"] >= p["roic_min"]]
    # 保留两位小数：7.96% 显示成 8.0% 会让人看不懂为什么没过 8% 的门槛
    years_text = "、".join(f"{r['fiscal_year']}年 {r['roic']:.2f}".rstrip("0").rstrip(".") + "%" for r in rows)
    metrics = {"good_years": len(good), "years": len(rows), "roic_by_year": [{"fiscal_year": r["fiscal_year"], "roic": r["roic"]} for r in rows]}
    passed = len(good) >= p["min_good_years"]
    head = "" if passed else f"没过：ROIC ≥ {p['roic_min']}% 的只有 {len(good)} 年（要求 ≥ {p['min_good_years']}）；"
    return RuleResult(passed, head + years_text, metrics)
