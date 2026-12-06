"""第 1 步：估值够不够低。参数在 rules.yaml 的 valuation 段。"""
from __future__ import annotations

from typing import Dict, List, Optional

from ..analytics import MetricView, combine, metric_view
from . import RuleContext, RuleResult

TITLE = "估值够低"
METRIC_NAMES = {"pb": "PB", "pe_ttm": "PE"}


def views_for(ctx: RuleContext, symbol: str, metrics: List[str]) -> Dict[str, MetricView]:
    p = ctx.params("valuation")
    out = {}
    for m in metrics:
        df = ctx.fetch("valuation", symbol, m)
        if df is None:
            out[m] = MetricView(m, False, "取不到估值数据：" + ctx.error("valuation", symbol, m)[:120])
        else:
            out[m] = metric_view(df, m, ctx.as_of, p["lookback_years"], p["min_history_years"])
    return out


def used_metrics(configured: List[str], cyclical: Optional[bool]) -> List[str]:
    """周期股只看 PB（配置里没有 PB 时照常看配置的指标）。"""
    if cyclical and "pb" in configured:
        return ["pb"]
    return list(configured)


def evaluate(ctx: RuleContext, symbol: str) -> RuleResult:
    p = ctx.params("valuation")
    configured = list(p["metrics"])
    views = views_for(ctx, symbol, configured)

    # 只有「是不是周期股」会改变结论时才去查行业，省一次下载
    def verdict(ms: List[str]) -> Optional[float]:
        return combine([views[m] for m in ms], p["mode"])

    full, pb_only = verdict(configured), verdict(used_metrics(configured, True))
    thr = p["max_percentile"]
    same = (full is None and pb_only is None) or (
        full is not None and pb_only is not None and (full <= thr) == (pb_only <= thr))
    cyclical: Optional[bool] = False
    if "pb" in configured and len(configured) > 1 and not same:
        cyclical = ctx.is_cyclical(symbol)
    metrics_used = used_metrics(configured, cyclical)
    pct = verdict(metrics_used)

    parts = []
    for m in metrics_used:
        v = views[m]
        if v.ok:
            parts.append(f"{METRIC_NAMES[m]} {v.value:.2f}，处于近 {v.history_years:g} 年 {v.percentile:.0f}% 分位")
        else:
            parts.append(f"{METRIC_NAMES[m]}：{v.note}")
    if cyclical:
        parts.append("周期股，只看 PB")
    metrics = {
        "percentile": pct,
        "metrics_used": metrics_used,
        "cyclical": cyclical,
        "views": {m: views[m].to_dict() for m in configured},
    }
    if pct is None:
        return RuleResult(None, "；".join(parts) or "没有估值数据", metrics)
    return RuleResult(pct <= thr, "；".join(parts), metrics)
