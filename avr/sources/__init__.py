"""数据源登记和切换：按 settings.yaml 的 sources 顺序取数，带本地缓存。"""
from __future__ import annotations

import importlib
import json
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .base import CAPABILITIES, BadData, DataSource, NoData, clean

_DIR = Path(__file__).resolve().parent


def available_sources() -> List[str]:
    """avr/sources/ 下所有 <名字>_source.py 的名字。"""
    return sorted(p.stem[: -len("_source")] for p in _DIR.glob("*_source.py"))


def load_source(name: str, **kwargs: Any) -> DataSource:
    if name not in available_sources():
        raise ValueError(f"找不到数据源 {name!r}（应该有文件 avr/sources/{name}_source.py）")
    module = importlib.import_module(f"{__name__}.{name}_source")
    cls = getattr(module, "Source", None)
    if cls is None:
        raise ValueError(f"avr/sources/{name}_source.py 里要有一个叫 Source 的类")
    return cls(**kwargs)


def _implements(src: DataSource, capability: str) -> bool:
    return getattr(type(src), capability) is not getattr(DataSource, capability)


class FetchError(Exception):
    """所有数据源都取不到。message 里列出每个数据源的原因。"""


# 缓存格式版本：某类数据新增了字段就把它加 1，旧缓存会自动作废、重新下载。
# financials 2：加了 ROIC 要用的税前利润、利息、所得税、股东权益。
SCHEMA = {"financials": 2}

# 年报下载后不会再变，所以年报缓存不按时间过期：只有下一份年报应该已经公布、本地还没有时才重新下载。
# 「应该已经公布」= 最新一份年报的期末日再过一年，再加这么多天（A 股法定 4 月 30 日前、港股 3 月 31 日前公布）。
NEXT_REPORT_DAYS = 120


def next_report_due(fin: pd.DataFrame) -> Optional[pd.Timestamp]:
    """下一份年报最晚什么时候该出来。没有年报数据时返回 None（按普通过期规则处理）。"""
    if fin is None or not len(fin) or "fiscal_year" not in fin:
        return None
    last = fin.sort_values("fiscal_year").iloc[-1]
    end = last.get("period_end") if "period_end" in fin else None
    end = pd.Timestamp(end) if end is not None and not pd.isna(end) else pd.Timestamp(int(last["fiscal_year"]), 12, 31)
    return end + pd.DateOffset(years=1) + pd.Timedelta(days=NEXT_REPORT_DAYS)


class Cache:
    """data/cache/ 下的 JSON 缓存。每个文件一份数据，删掉就会重新下载。"""

    def __init__(self, root: Path, hours: Dict[str, float]):
        self.root = Path(root)
        self.hours = hours

    def _path(self, capability: str, key: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in key)
        return self.root / capability / f"{safe}.json"

    def get(self, capability: str, key: str) -> Optional[Tuple[Any, str]]:
        path = self._path(capability, key)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if payload.get("schema", 1) != SCHEMA.get(capability, 1):
            return None
        data = _decode(capability, payload.get("data"))
        age_h = (time.time() - payload.get("saved_at", 0)) / 3600
        if capability == "financials":
            # 下一份年报还没到该出的时候，一直用缓存；到了还没取到（公司晚交、停牌），隔 cache_hours 再查一次
            due = next_report_due(data) if isinstance(data, pd.DataFrame) else None
            if due is not None and pd.Timestamp.now() < due:
                return data, payload.get("source", "?")
        if age_h > float(self.hours.get(capability, 24)):
            return None
        return data, payload.get("source", "?")

    def put(self, capability: str, key: str, data: Any, source: str) -> None:
        path = self._path(capability, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"saved_at": time.time(), "source": source, "schema": SCHEMA.get(capability, 1),
                   "data": _encode(data)}
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False)
        os.replace(tmp, path)


def _encode(data: Any) -> Any:
    if isinstance(data, pd.DataFrame):
        df = data.copy()
        for col in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                df[col] = df[col].dt.strftime("%Y-%m-%d")
        df = df.astype(object).where(pd.notna(df), None)
        return {"__frame__": df.to_dict(orient="list")}
    return data


def _decode(capability: str, data: Any) -> Any:
    if isinstance(data, dict) and "__frame__" in data:
        df = pd.DataFrame(data["__frame__"])
        return clean(capability, df, "cache")
    if capability == "profile" and isinstance(data, dict):
        return clean(capability, data, "cache")  # 旧缓存里的名称也按现在的规则整理
    return data


class SourceChain:
    """按顺序问每个数据源，第一个给出非空结果的为准，并写入缓存。"""

    def __init__(self, names: List[str], cache: Optional[Cache] = None,
                 sources: Optional[List[DataSource]] = None):
        self.sources = sources if sources is not None else [load_source(n) for n in names]
        self.cache = cache
        self.used: Dict[str, int] = {}
        self._lock = threading.Lock()

    def get(self, capability: str, *args: str) -> Any:
        """按 settings.yaml 的顺序逐个数据源取。

        缓存按数据源分开存：排在前面的数据源永远先被问到，不会被后面数据源的缓存挡住。
        本地数据源（csv、demo，cacheable = False）每次直接读，改了文件马上生效。
        """
        if capability not in CAPABILITIES:
            raise ValueError(f"不认识的数据类型 {capability}")
        key = "_".join(args)
        reasons = []
        for src in self.sources:
            if not _implements(src, capability):
                continue
            use_cache = self.cache is not None and getattr(src, "cacheable", True)
            ckey = f"{src.name}__{key}"
            if use_cache:
                hit = self.cache.get(capability, ckey)
                if hit is not None:
                    self._count(src.name)
                    return hit[0]
            try:
                raw = getattr(src, capability)(*args)
                data = clean(capability, raw, src.name)
            except NoData as exc:
                reasons.append(f"{src.name}: 没有数据{('（' + str(exc) + '）') if str(exc) else ''}")
                continue
            except BadData as exc:
                reasons.append(f"{src.name}: 格式不对：{exc}")
                continue
            except Exception as exc:  # 网络、接口变动等
                reasons.append(f"{src.name}: {type(exc).__name__}: {str(exc)[:160]}")
                continue
            if isinstance(data, pd.DataFrame) and data.empty:
                reasons.append(f"{src.name}: 返回空表")
                continue
            if isinstance(data, dict) and not (data.get("name") or data.get("industry")):
                reasons.append(f"{src.name}: 返回空资料")
                continue
            if use_cache:
                self.cache.put(capability, ckey, data, src.name)
            self._count(src.name)
            return data
        if not reasons:
            reasons.append("没有任何数据源提供这项数据")
        raise FetchError(f"{capability}({key}) 取不到：" + "；".join(reasons))

    def _count(self, name: str) -> None:
        with self._lock:
            self.used[name] = self.used.get(name, 0) + 1
