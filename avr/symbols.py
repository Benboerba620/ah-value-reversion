"""股票代码统一成一种写法：A 股 600036.SH / 000333.SZ / 830799.BJ，港股 00700.HK。"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Security:
    symbol: str   # 统一写法，例如 600036.SH、00700.HK
    code: str     # 纯代码，例如 600036、00700
    market: str   # "A" 或 "HK"
    exchange: str  # SH / SZ / BJ / HK


def normalize(raw: str) -> Security:
    """把各种写法（600036、SH600036、600036.SH、0700.HK、700、00700）转成统一写法。"""
    s = str(raw).strip().upper()
    if not s:
        raise ValueError("股票代码是空的")
    m = re.fullmatch(r"(\d{1,5})\.HK|HK(\d{1,5})", s)
    if m:
        code = (m.group(1) or m.group(2)).zfill(5)
        return Security(f"{code}.HK", code, "HK", "HK")
    m = re.fullmatch(r"(\d{6})\.(SH|SZ|BJ)|(SH|SZ|BJ)(\d{6})", s)
    if m:
        code = m.group(1) or m.group(4)
        exch = m.group(2) or m.group(3)
        return Security(f"{code}.{exch}", code, "A", exch)
    if re.fullmatch(r"\d{6}", s):
        return Security(f"{s}.{_a_exchange(s)}", s, "A", _a_exchange(s))
    if re.fullmatch(r"\d{1,5}", s):
        code = s.zfill(5)
        return Security(f"{code}.HK", code, "HK", "HK")
    raise ValueError(f"看不懂的股票代码：{raw!r}（A 股写 6 位数字，港股写 5 位数字）")


def _a_exchange(code: str) -> str:
    if code.startswith(("60", "68", "90")):
        return "SH"
    if code.startswith(("00", "30", "20")):
        return "SZ"
    if code.startswith(("43", "83", "87", "88", "92")):
        return "BJ"
    raise ValueError(f"无法判断 A 股代码 {code} 属于哪个交易所")
