"""筛选规则。每个规则一个文件，rules.yaml 的 pipeline 决定用哪些、按什么顺序。

一个规则文件要有：
  TITLE = "给人看的名字"
  def evaluate(ctx: RuleContext, symbol: str) -> RuleResult

写新规则：复制 TEMPLATE.py，改好后把文件名（不带 .py）加进 rules.yaml 的 pipeline。
"""
from __future__ import annotations

import importlib
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

_DIR = Path(__file__).resolve().parent


def available_rules() -> List[str]:
    return sorted(p.stem for p in _DIR.glob("*.py") if p.stem not in ("__init__", "TEMPLATE") and not p.stem.startswith("_"))


def load_rule(name: str):
    if name not in available_rules():
        raise ValueError(f"找不到规则 {name!r}（应该有文件 avr/rules/{name}.py）")
    module = importlib.import_module(f"{__name__}.{name}")
    if not hasattr(module, "evaluate"):
        raise ValueError(f"avr/rules/{name}.py 里要有 evaluate(ctx, symbol) 函数")
    return module


@dataclass
class RuleResult:
    passed: Optional[bool]          # True 过 / False 没过 / None 数据缺失，判断不了
    summary: str                    # 一句话说明，显示在网页上
    metrics: Dict[str, Any] = field(default_factory=dict)  # 给网页和排序用的数字

    def to_dict(self) -> Dict[str, Any]:
        return {"passed": self.passed, "summary": self.summary, "metrics": self.metrics}


class RuleContext:
    """规则运行时能用的东西：取数（带缓存）、配置、参考日期。

    ctx.fetch("valuation", symbol, "pb") 取数；同一只股票同一项数据只下载一次，
    后面的规则和网格回放都直接复用。
    """

    def __init__(self, chain: Any, rules: Dict[str, Any], as_of: pd.Timestamp):
        self.chain = chain
        self.rules = rules
        self.as_of = as_of
        self._memo: Dict[tuple, Any] = {}
        self._errors: Dict[tuple, str] = {}
        self._locks: Dict[tuple, threading.Lock] = {}
        self._guard = threading.Lock()

    def params(self, name: str) -> Dict[str, Any]:
        return self.rules.get(name, {}) or {}

    def fetch(self, capability: str, *args: str) -> Any:
        """取数；取不到返回 None，原因用 ctx.error(...) 查。"""
        key = (capability,) + args
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            if key in self._memo:
                return self._memo[key]
            if key in self._errors:
                return None
            try:
                data = self.chain.get(capability, *args)
            except Exception as exc:
                self._errors[key] = str(exc)
                return None
            self._memo[key] = data
            return data

    def peek(self, capability: str, *args: str) -> Any:
        """已经取过的数据；没取过返回 None，不会触发下载。"""
        return self._memo.get((capability,) + args)

    def error(self, capability: str, *args: str) -> str:
        return self._errors.get((capability,) + args, "")

    def is_cyclical(self, symbol: str) -> Optional[bool]:
        prof = self.fetch("profile", symbol)
        if prof is None:
            return None
        industry = prof.get("industry", "")
        kws = self.params("valuation").get("cyclical_keywords", [])
        return any(k in industry for k in kws)


EvaluateFn = Callable[[RuleContext, str], RuleResult]
