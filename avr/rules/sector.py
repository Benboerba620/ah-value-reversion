"""第 2 步：排除现金流规则不适用的行业。参数在 rules.yaml 的 sector 段。"""
from __future__ import annotations

from . import RuleContext, RuleResult

TITLE = "行业适用"
FINANCIAL_TYPES = {"bank": "银行", "insurance": "保险", "securities": "券商"}


def evaluate(ctx: RuleContext, symbol: str) -> RuleResult:
    kws = ctx.params("sector").get("exclude_keywords", [])
    prof = ctx.fetch("profile", symbol)
    industry = (prof or {}).get("industry", "")
    hit = [k for k in kws if k in industry]
    if hit:
        return RuleResult(False, f"行业「{industry}」属于排除范围（{hit[0]}）", {"industry": industry})
    fin = ctx.fetch("financials", symbol)
    if fin is not None and len(fin):
        st = str(fin["statement_type"].iloc[-1])
        if st in FINANCIAL_TYPES:
            return RuleResult(False, f"财报是{FINANCIAL_TYPES[st]}格式，现金流规则不适用", {"industry": industry})
    if not industry:
        if fin is not None and len(fin) and str(fin["statement_type"].iloc[-1]) == "general":
            return RuleResult(True, "取不到行业名称，按财报格式判断是普通公司", {"industry": ""})
        return RuleResult(None, "取不到行业：" + ctx.error("profile", symbol)[:120], {"industry": ""})
    return RuleResult(True, f"行业「{industry}」", {"industry": industry})
