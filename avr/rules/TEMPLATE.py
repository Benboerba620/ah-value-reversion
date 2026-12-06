"""新规则模板。

用法：
  1. 复制本文件为 avr/rules/<名字>.py，例如 dividend.py
  2. 需要参数的话，在 config/rules.yaml 顶层加一段和文件同名的参数（可选），例如：
       dividend:
         min_yield: 3
     规则里用 ctx.params("dividend")["min_yield"] 读取
  3. 把 <名字> 加进 rules.yaml 的 pipeline，放在想要的位置
  4. 跑 `python -m avr check`，再跑 `python -m avr run --limit 20` 试一下

evaluate 返回 RuleResult(passed, summary, metrics)：
  passed  True 过 / False 没过 / None 数据不够判断不了（按 rules.yaml 的 on_missing 处理）
  summary 一句给人看的话，会显示在网页上
  metrics 想在网页上显示或给后面步骤用的数字（dict）
"""
from __future__ import annotations

from . import RuleContext, RuleResult

TITLE = "我的规则"


def evaluate(ctx: RuleContext, symbol: str) -> RuleResult:
    params = ctx.params("my_rule")                   # 读 rules.yaml 里同名的那段参数（没有就是空的）
    fin = ctx.fetch("financials", symbol)            # 取数：universe / valuation / price / financials / profile
    if fin is None:
        return RuleResult(None, "取不到年报")
    threshold = params.get("min_profit", 0)
    latest = fin.dropna(subset=["net_profit"]).tail(1)
    if latest.empty:
        return RuleResult(None, "没有净利润数据")
    profit = float(latest["net_profit"].iloc[0])
    return RuleResult(profit > threshold, f"最近一年净利润 {profit / 1e8:.1f} 亿", {"net_profit": profit})
