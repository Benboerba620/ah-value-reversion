"""数据源接口：所有数据源都返回同一种格式（下面的「数据约定」）。

要加新数据源：复制 TEMPLATE.py 为 <名字>_source.py，实现你能提供的方法（不必全部实现），
再把 <名字> 加进 config/settings.yaml 的 sources 列表。没实现的方法会自动交给下一个数据源。

数据约定（每个方法返回什么）：

  universe(index_code)      -> DataFrame 列: symbol, name
                               symbol 用统一写法（600036.SH / 00700.HK），见 avr/symbols.py
  valuation(symbol, metric) -> DataFrame 列: date, value
                               metric 是 "pb" 或 "pe_ttm"；date 是日期，按时间升序；value 是数字
  price(symbol)             -> DataFrame 列: date, open, high, low, close（前复权，按时间升序）
  financials(symbol)        -> DataFrame 每行一个财年，列:
                               fiscal_year     财年（整数，如 2024）
                               available_date  这份年报对外公布的日期；不知道就留空（会按规则里的 report_lag_days 估）
                               statement_type  general / bank / insurance / securities / unknown
                               ocf             经营活动现金流净额
                               capex           资本开支（正数）
                               net_profit      归属母公司股东的净利润
                               debt            有息负债合计
                               cash            现金及等价物
                               可选列 period_end 财年结束日（如港股 3 月 31 日结束的财年）；没有就按 12 月 31 日算
                               可选列（算 ROIC 用，只用于看板的图，不参与筛选）：
                                 pretax_profit     税前利润（利润总额）
                                 interest_expense  利息支出（没有借款填 0）
                                 income_tax        所得税
                                 equity            股东权益合计（含少数股东）
                               缺的数字留空（NaN），不要填 0。有资产负债表但确实没有借款时，debt 填 0。
  profile(symbol)           -> dict: name（名称）, industry（行业名称，文字）

取不到数据时抛 NoData（或返回空表），程序会换下一个数据源。
"""
from __future__ import annotations

import re
from typing import Any, Dict

import pandas as pd


def clean_name(name: Any) -> str:
    """公司简称整理：全角转半角，去掉汉字之间的空格（如「五 粮 液」），去掉「有限公司」这类后缀（港股资料给的是全称）。"""
    import unicodedata

    n = unicodedata.normalize("NFKC", str(name or "")).strip()
    n = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff\w])", "", n)
    for suffix in ("股份有限公司", "有限公司"):
        if n.endswith(suffix) and len(n) > len(suffix) + 1:
            n = n[: -len(suffix)]
    return n


class NoData(Exception):
    """这个数据源没有这项数据。"""


class DataSource:
    name = "base"
    cacheable = True  # 联网的数据源结果写进 data/cache/；本地文件类数据源设为 False

    def universe(self, index_code: str) -> pd.DataFrame:
        raise NotImplementedError

    def valuation(self, symbol: str, metric: str) -> pd.DataFrame:
        raise NotImplementedError

    def price(self, symbol: str) -> pd.DataFrame:
        raise NotImplementedError

    def financials(self, symbol: str) -> pd.DataFrame:
        raise NotImplementedError

    def profile(self, symbol: str) -> Dict[str, Any]:
        raise NotImplementedError


CAPABILITIES = ("universe", "valuation", "price", "financials", "profile")

FRAME_COLUMNS = {
    "universe": ["symbol", "name"],
    "valuation": ["date", "value"],
    "price": ["date", "open", "high", "low", "close"],
    "financials": ["fiscal_year", "available_date", "statement_type", "ocf", "capex",
                   "net_profit", "debt", "cash"],
}

NUMERIC = {
    "valuation": ["value"],
    "price": ["open", "high", "low", "close"],
    "financials": ["ocf", "capex", "net_profit", "debt", "cash"],
}

OPTIONAL = {"financials": ["period_end", "pretax_profit", "interest_expense", "income_tax", "equity"]}
OPTIONAL_NUMERIC = {"financials": ["pretax_profit", "interest_expense", "income_tax", "equity"]}

STATEMENT_TYPES = {"general", "bank", "insurance", "securities", "unknown"}


class BadData(ValueError):
    """数据源返回的格式不符合约定。"""


def clean(capability: str, data: Any, source_name: str) -> Any:
    """按数据约定检查并整理数据源返回的结果。格式不对抛 BadData，说清哪里不对。"""
    if capability == "profile":
        if not isinstance(data, dict):
            raise BadData(f"{source_name}.profile 应该返回 dict，实际是 {type(data).__name__}")
        return {"name": clean_name(data.get("name")), "industry": str(data.get("industry") or "")}
    if data is None:
        return pd.DataFrame(columns=FRAME_COLUMNS[capability])
    if not isinstance(data, pd.DataFrame):
        raise BadData(f"{source_name}.{capability} 应该返回 pandas DataFrame，实际是 {type(data).__name__}")
    need = FRAME_COLUMNS[capability]
    missing = [c for c in need if c not in data.columns]
    if missing:
        raise BadData(f"{source_name}.{capability} 少了这些列：{missing}（约定见 avr/sources/base.py）")
    extra = [c for c in OPTIONAL.get(capability, []) if c in data.columns]
    df = data[need + extra].copy()
    if capability in ("valuation", "price"):
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"])
    for col in NUMERIC.get(capability, []) + [c for c in OPTIONAL_NUMERIC.get(capability, []) if c in df.columns]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if capability == "valuation":
        df = df.dropna(subset=["value"])
    if capability == "price":
        df = df.dropna(subset=["close"])
        for col in ("open", "high", "low"):
            df[col] = df[col].fillna(df["close"])
    if capability in ("valuation", "price"):
        df = df.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)
    if capability == "financials":
        df["fiscal_year"] = pd.to_numeric(df["fiscal_year"], errors="coerce")
        df = df.dropna(subset=["fiscal_year"])
        df["fiscal_year"] = df["fiscal_year"].astype(int)
        df["available_date"] = pd.to_datetime(df["available_date"], errors="coerce")
        if "period_end" in df.columns:
            df["period_end"] = pd.to_datetime(df["period_end"], errors="coerce")
        df["statement_type"] = df["statement_type"].fillna("unknown").astype(str)
        bad = set(df["statement_type"]) - STATEMENT_TYPES
        if bad:
            raise BadData(f"{source_name}.financials 的 statement_type 有不认识的值 {sorted(bad)}，可选 {sorted(STATEMENT_TYPES)}")
        df = df.sort_values("fiscal_year").drop_duplicates("fiscal_year", keep="last").reset_index(drop=True)
    if capability == "universe":
        from ..symbols import normalize

        df["symbol"] = [normalize(s).symbol for s in df["symbol"]]
        # 有些名单把中文简称补了空格（如「五 粮 液」），去掉汉字之间的空格
        df["name"] = [clean_name(n) for n in df["name"].fillna("")]
        df = df.drop_duplicates("symbol").reset_index(drop=True)
    return df
