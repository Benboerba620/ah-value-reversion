"""新数据源模板。

用法：
  1. 复制本文件为 avr/sources/<名字>_source.py（文件名必须以 _source.py 结尾），例如 tushare_source.py
  2. 只实现你能提供的方法，其余删掉即可（没实现的会自动交给下一个数据源）
  3. 在 config/settings.yaml 的 sources 里加上 <名字>，放在想要的优先位置
  4. 跑 `python -m avr check` 检查格式，再跑 `python -m avr probe 600519` 看取到的数据

每个方法返回什么格式，见 avr/sources/base.py 开头的「数据约定」。
取不到数据时 raise NoData("原因")，程序会换下一个数据源。
需要密钥（token）的，从环境变量读，不要写进代码：os.environ.get("MY_TOKEN")
"""
from __future__ import annotations

import os
from typing import Any, Dict

import pandas as pd

from ..symbols import normalize
from .base import DataSource, NoData


class Source(DataSource):
    name = "my_source"  # 改成你的数据源名字，和文件名前缀一致

    def __init__(self) -> None:
        self.token = os.environ.get("MY_SOURCE_TOKEN", "")

    def valuation(self, symbol: str, metric: str) -> pd.DataFrame:
        sec = normalize(symbol)  # sec.code = 纯代码，sec.market = "A" 或 "HK"
        if metric not in ("pb", "pe_ttm"):
            raise NoData(f"不支持 {metric}")
        # 在这里调用你的接口，整理成两列：date（日期）、value（数字）
        raise NoData("还没实现")

    def financials(self, symbol: str) -> pd.DataFrame:
        # 每行一个财年，列：fiscal_year, available_date, statement_type, ocf, capex,
        # net_profit, debt, cash。缺的数字留 NaN，不要填 0。
        raise NoData("还没实现")

    def profile(self, symbol: str) -> Dict[str, Any]:
        return {"name": "", "industry": ""}  # 都为空表示没有，会交给下一个数据源
