"""细筛：你自己拍板的股票状态。文件是 config/decisions.yaml。

三种状态：
  观察池   粗筛通过就是这个状态，不用写进文件
  研究中   你开始研究了
  确认可买 你研究完、拍板了。只有这个状态才算「确认」
仓位建议按状态给（rules.yaml 的 position 段）。AI 不替你改状态，你说了才改。

文件格式：
  研究中: ["600104", "00700"]
  确认可买: ["601088"]
代码写法和股票池一样：A 股 6 位，港股 5 位，带不带 .SH / .HK 都行。
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import yaml

from . import TextEncodingError, load_yaml, read_user_text
from .symbols import normalize

STATES = ("研究中", "确认可买")
DEFAULT = "观察池"


def load(path: Path) -> Tuple[Dict[str, str], List[str]]:
    """返回 {统一代码: 状态} 和问题列表。文件不在就当全是观察池。"""
    if not path.exists():
        return {}, []
    try:
        data = load_yaml(read_user_text(path)) or {}
    except TextEncodingError as exc:
        return {}, [str(exc)]
    except yaml.YAMLError as exc:
        return {}, [f"{path.name} 格式写错了（多半是缩进或冒号）：{exc}"]
    if not isinstance(data, dict):
        return {}, [f"{path.name} 应该写成「研究中: [代码, ...]」「确认可买: [代码, ...]」"]
    out: Dict[str, str] = {}
    problems: List[str] = []
    for key, items in data.items():
        if key not in STATES:
            problems.append(f"{path.name} 里的「{key}」不认识，只能是 {list(STATES)}")
            continue
        if items is None:
            continue
        if not isinstance(items, list):
            problems.append(f"{path.name} 的「{key}」应该是代码列表，例如 [\"600104\", \"00700\"]")
            continue
        for raw in items:
            try:
                sym = normalize(str(raw)).symbol
            except ValueError as exc:
                problems.append(f"{path.name} 的「{key}」里：{exc}")
                continue
            if sym in out and out[sym] != key:
                problems.append(f"{path.name} 里 {sym} 同时写在「{out[sym]}」和「{key}」，按「{key}」算")
            out[sym] = key
    return out, problems
