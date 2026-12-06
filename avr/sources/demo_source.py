"""演示数据源：12 家虚构公司，数字全部由程序按固定随机种子生成，和任何真实公司无关。

用途：没有网络、或者只想先看看效果时，`python -m avr demo` 用它生成一份完整结果。
每家公司对应一种情况（便宜且现金流好、便宜但现金流差、周期股、银行、新股……），
方便看清每一步筛选在做什么。
"""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from ..symbols import normalize
from .base import DataSource, NoData

END = pd.Timestamp("2026-11-30")   # 演示数据的最后一天
DEMO_INDEX = "DEMO"

# (代码, 名称, 行业, 情形, 种子)
COMPANIES: List[tuple] = [
    ("699001.SH", "演示家电", "可选消费/家用电器", "cheap_good", 11),
    ("699002.SH", "演示食品", "主要消费/食品", "cheap_good", 12),
    ("699003.SH", "演示机械", "工业/机械设备", "cheap_badcash", 13),
    ("699004.SH", "演示银行", "金融/银行", "cheap_bank", 14),
    ("699005.SH", "演示钢铁", "原材料/钢铁", "cheap_cyclical", 15),
    ("699006.SH", "演示软件", "信息技术/软件", "expensive", 16),
    ("699007.SH", "演示新股", "工业/电气设备", "young", 17),
    ("699008.SH", "演示制药", "医药卫生/化学制药", "cheap_good", 18),
    ("99901.HK", "演示港口", "交通运输/港口", "cheap_good", 21),
    ("99902.HK", "演示地产", "地产", "cheap_good", 22),
    ("99903.HK", "演示电讯", "电讯服务", "cheap_good", 23),
    ("99904.HK", "演示零售", "零售", "expensive", 24),
]
_BY_SYMBOL = {c[0]: c for c in COMPANIES}
# 个别公司的净资产收益率（不写的随机取 13%~17%）。让 PE-ROIC 四象限图的四个角都有公司
ROE = {"699003.SH": 0.06, "699006.SH": 0.26, "99904.HK": 0.05, "99903.HK": 0.09}


def _generate(symbol: str) -> Dict[str, Any]:
    _, name, industry, kind, seed = _BY_SYMBOL[symbol]
    rng = np.random.RandomState(seed)
    years = 3.2 if kind == "young" else 11
    days = pd.bdate_range(END - pd.Timedelta(days=int(years * 365.25)), END)
    n = len(days)
    t = np.arange(n) / 252.0
    period = 3.0 + rng.rand() * 1.5
    phase = rng.rand() * 2 * np.pi
    base = {"cheap_bank": np.log(0.9), "cheap_cyclical": np.log(1.3)}.get(kind, np.log(2.2 + rng.rand()))
    wave = 0.28 * np.sin(2 * np.pi * t / period + phase)
    ar = np.zeros(n)
    for i in range(1, n):
        ar[i] = 0.985 * ar[i - 1] + rng.normal(0, 0.012)
    log_pb = base + wave + ar
    # 最后半年：便宜的公司跌到十年低位，贵的公司涨到高位
    tail = min(n, 126)
    ramp = np.linspace(0, 1, tail)
    if kind.startswith("cheap") or kind == "young":
        target = base - 0.48
    else:
        target = base + 0.35
    log_pb[-tail:] = log_pb[-tail:] * (1 - ramp) + (target + ar[-tail:] * 0.3) * ramp
    pb = np.exp(log_pb)
    bvps = 8.0 * np.exp(0.06 * t)
    close = pb * bvps
    if kind == "cheap_cyclical":
        roe = 0.11 + 0.09 * np.sin(2 * np.pi * t / period + phase)
        roe[-tail:] = roe[-tail:] * (1 - ramp) + 0.025 * ramp   # 周期底部：利润很薄，PE 反而高
    else:
        r0 = 0.13 + rng.rand() * 0.04
        roe = np.full(n, ROE.get(symbol, r0))
    roe = np.clip(roe, 0.01, None)
    eps = roe * bvps
    pe = close / eps
    noise = rng.normal(0, 0.006, n)
    open_ = np.r_[close[0], close[:-1]] * (1 + noise)
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.008, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.008, n)))
    price = pd.DataFrame({"date": days, "open": open_, "high": high, "low": low, "close": close})
    step = slice(None, None, 5)  # 估值每周一个点，和免费接口的频率接近
    val = {
        "pb": pd.DataFrame({"date": days[step], "value": pb[step]}),
        "pe_ttm": pd.DataFrame({"date": days[step], "value": pe[step]}),
    }
    if days[-1] not in set(val["pb"]["date"]):
        val["pb"] = pd.concat([val["pb"], pd.DataFrame({"date": [days[-1]], "value": [pb[-1]]})])
        val["pe_ttm"] = pd.concat([val["pe_ttm"], pd.DataFrame({"date": [days[-1]], "value": [pe[-1]]})])
    # 年报：按财年的平均每股数据 × 10 亿股
    rows = []
    shares = 1e9
    for y in range(days[0].year, END.year):
        mask = days.year == y
        if not mask.any() or (kind == "young" and y < days[0].year + 1):
            continue
        np_y = float(eps[mask].mean() * shares)
        if kind == "cheap_badcash":
            ocf = np_y * (0.55 if y % 2 else 0.9)
            capex = np_y * 0.85
        else:
            ocf = np_y * (1.15 + rng.rand() * 0.2)
            capex = np_y * (0.25 + rng.rand() * 0.15)
        debt = np_y * (1.5 if kind == "cheap_badcash" else 0.8)
        cash = np_y * (0.4 if kind == "cheap_badcash" else 2.0)
        avail = pd.Timestamp(f"{y + 1}-03-31") if symbol.endswith((".SH", ".SZ")) else pd.NaT
        pretax = np_y / 0.8          # 有效税率 20%
        rows.append({"fiscal_year": y, "available_date": avail,
                     "statement_type": "bank" if kind == "cheap_bank" else "general",
                     "ocf": ocf, "capex": capex, "net_profit": np_y, "debt": debt, "cash": cash,
                     "pretax_profit": pretax, "interest_expense": debt * 0.04, "income_tax": pretax * 0.2,
                     "equity": float(bvps[mask][-1] * shares * 1.05)})
    fin = pd.DataFrame(rows)
    return {"price": price, "valuation": val, "financials": fin,
            "profile": {"name": name, "industry": industry}}


class Source(DataSource):
    name = "demo"
    cacheable = False

    def __init__(self) -> None:
        self._cache: Dict[str, Dict[str, Any]] = {}

    def _get(self, symbol: str) -> Dict[str, Any]:
        sym = normalize(symbol).symbol
        if sym not in _BY_SYMBOL:
            raise NoData("不是演示股票")
        if sym not in self._cache:
            self._cache[sym] = _generate(sym)
        return self._cache[sym]

    def universe(self, index_code: str) -> pd.DataFrame:
        if index_code != DEMO_INDEX:
            raise NoData("演示数据源只有 DEMO 这个股票池")
        return pd.DataFrame({"symbol": [c[0] for c in COMPANIES], "name": [c[1] for c in COMPANIES]})

    def valuation(self, symbol: str, metric: str) -> pd.DataFrame:
        return self._get(symbol)["valuation"][metric].copy()

    def price(self, symbol: str) -> pd.DataFrame:
        return self._get(symbol)["price"].copy()

    def financials(self, symbol: str) -> pd.DataFrame:
        return self._get(symbol)["financials"].copy()

    def profile(self, symbol: str) -> Dict[str, Any]:
        return dict(self._get(symbol)["profile"])
