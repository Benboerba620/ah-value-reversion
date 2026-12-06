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


class Cache:
    """data/cache/ 下的 JSON 缓存。每个文件一份数据，删掉就会重新下载。"""

    def __init__(self, root: Path, hours: Dict[str, float]):
        self.root = Path(root)
        self.hours = hours
        self._lock = threading.Lock()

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
        age_h = (time.time() - payload.get("saved_at", 0)) / 3600
        if age_h > float(self.hours.get(capability, 24)):
            return None
        return _decode(capability, payload.get("data")), payload.get("source", "?")

    def put(self, capability: str, key: str, data: Any, source: str) -> None:
        path = self._path(capability, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"saved_at": time.time(), "source": source, "data": _encode(data)}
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
        if capability not in CAPABILITIES:
            raise ValueError(f"不认识的数据类型 {capability}")
        key = "_".join(args)
        if self.cache:
            hit = self.cache.get(capability, key)
            if hit is not None:
                self._count(hit[1])
                return hit[0]
        reasons = []
        for src in self.sources:
            if not _implements(src, capability):
                continue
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
            if self.cache:
                self.cache.put(capability, key, data, src.name)
            self._count(src.name)
            return data
        if not reasons:
            reasons.append("没有任何数据源提供这项数据")
        raise FetchError(f"{capability}({key}) 取不到：" + "；".join(reasons))

    def _count(self, name: str) -> None:
        with self._lock:
            self.used[name] = self.used.get(name, 0) + 1
