"""本地 CSV 数据源：把你自己的数据放进 data/custom/，就会优先用它。

不会写代码也能用：用 Excel 存成 CSV（UTF-8），按下面的文件名和列名放好即可。
有哪个文件就用哪个，没有的自动交给下一个数据源。

  data/custom/universe/<指数代码或自起名>.csv     列: symbol, name
  data/custom/valuation/<代码>_pb.csv             列: date, value
  data/custom/valuation/<代码>_pe_ttm.csv         列: date, value
  data/custom/price/<代码>.csv                    列: date, open, high, low, close
  data/custom/financials/<代码>.csv               列: 见 avr/sources/base.py 的 financials 约定
  data/custom/profile.csv                         列: symbol, name, industry

<代码> 用统一写法，例如 600519.SH、00700.HK。列的含义见 avr/sources/base.py。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd

from ..symbols import normalize
from .base import DataSource, NoData

DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "data" / "custom"


class Source(DataSource):
    name = "csv"
    cacheable = False  # 本地文件每次直接读，改了马上生效

    def __init__(self, root: Optional[Path] = None):
        self.root = Path(root) if root else DEFAULT_ROOT

    def _read(self, *parts: str) -> pd.DataFrame:
        path = self.root.joinpath(*parts)
        if not path.exists():
            raise NoData()
        return pd.read_csv(path, encoding="utf-8-sig", dtype={"symbol": str})

    def universe(self, index_code: str) -> pd.DataFrame:
        return self._read("universe", f"{index_code}.csv")

    def valuation(self, symbol: str, metric: str) -> pd.DataFrame:
        return self._read("valuation", f"{normalize(symbol).symbol}_{metric}.csv")

    def price(self, symbol: str) -> pd.DataFrame:
        return self._read("price", f"{normalize(symbol).symbol}.csv")

    def financials(self, symbol: str) -> pd.DataFrame:
        df = self._read("financials", f"{normalize(symbol).symbol}.csv")
        if "available_date" not in df.columns:
            df["available_date"] = pd.NaT
        if "statement_type" not in df.columns:
            df["statement_type"] = "unknown"
        return df

    def profile(self, symbol: str) -> Dict[str, Any]:
        df = self._read("profile.csv")
        df = df.astype(object).where(df.notna(), "")  # 整列空着时 pandas 读成数字列，直接 fillna("") 以后会报错
        want = normalize(symbol).symbol
        for _, row in df.iterrows():
            try:
                if normalize(str(row["symbol"])).symbol == want:
                    return {"name": str(row.get("name", "") or ""), "industry": str(row.get("industry", "") or "")}
            except ValueError:
                continue
        raise NoData()
