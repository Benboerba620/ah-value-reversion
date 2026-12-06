"""第 3 步：现金流质量。参数在 rules.yaml 的 cashflow 段，计算在 avr/analytics.py 的 cash_view。"""
from __future__ import annotations

from ..analytics import cash_view
from . import RuleContext, RuleResult

TITLE = "现金流过关"


def evaluate(ctx: RuleContext, symbol: str) -> RuleResult:
    fin = ctx.fetch("financials", symbol)
    if fin is None:
        return RuleResult(None, "取不到年报：" + ctx.error("financials", symbol)[:120])
    lag = ctx.rules["grid"]["report_lag_days"]
    view = cash_view(fin, ctx.params("cashflow"), ctx.as_of, lag)
    if not view.ok:
        return RuleResult(None, view.note, view.to_dict())
    failed = [c for c in view.checks if not c["ok"]]
    if failed:
        summary = "没过：" + "；".join(f"{c['item']} {c['value']}（要求 {c['threshold']}）" for c in failed)
    else:
        summary = "；".join(f"{c['item']} {c['value']}" for c in view.checks)
    return RuleResult(view.passed, summary, view.to_dict())
