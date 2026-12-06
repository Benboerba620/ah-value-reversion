"""Tushare 数据源（要自己的 token，默认不启用）。

提供 A 股的逐日估值（PE-TTM、PB）和逐日行情（前复权）。免费的 AKShare 估值大约每 5 天一个点，
换成 Tushare 后 A 股估值每个交易日一个点。港股、年报、公司资料不由它提供，会自动交给下一个数据源（AKShare）。

启用：
  1. 在 https://tushare.pro 注册，拿到 token。估值用的 daily_basic 接口需要账户积分达到一定档位，
     以 Tushare 官网说明为准；权限不够时程序会自动换 AKShare，不会中断。
  2. 在项目根目录新建 .env 文件，写一行  TUSHARE_TOKEN=你的token
     （.env 已在 .gitignore 里，不会提交到 git。不要把 token 写进代码或配置文件。）
     也可以设成环境变量 TUSHARE_TOKEN，但 daily --schedule 设的自动更新读不到 ~/.zshrc 里的设置，
     所以要每天自动更新的，用 .env。
  3. config/settings.yaml 的 sources 改成 [csv, tushare, akshare]
  4. 检查：python -m avr probe 600036 --no-cache，看估值和行情后面是不是 [tushare]

下载的数据只存在本机 data/cache/（不进 git）；snapshot --make 只打包 AKShare 数据，不会把 Tushare 数据带进快照。
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from ..symbols import normalize
from .base import DataSource, NoData

API = "http://api.tushare.pro"
YEARS = 11
# Tushare 服务器在国内，直连就行；不走系统代理（开着代理时请求会被代理拒掉，返回 400）
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 取多少年（估值分位看 10 年，多取一年留余量）


def env_file_value(path: Path, key: str) -> str:
    """从 .env 文件里读一项。兼容 Windows 记事本和 PowerShell 存出的编码（带 BOM、UTF-16），
    以及 `export KEY=...` 的写法。读不了就返回空，不让程序崩。"""
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = raw.decode("utf-16", errors="ignore")
    else:
        text = raw.decode("utf-8-sig", errors="ignore")
    for line in text.splitlines():
        k, sep, v = line.strip().partition("=")
        k = k.strip()
        if k.startswith("export "):
            k = k[len("export "):].strip()
        if sep and k == key:
            return v.strip().strip('"').strip("'")
    return ""


def _token() -> str:
    tok = os.environ.get("TUSHARE_TOKEN", "").strip()
    return tok or env_file_value(Path(__file__).resolve().parents[2] / ".env", "TUSHARE_TOKEN")


def to_frame(payload: Dict[str, Any]) -> pd.DataFrame:
    """把 Tushare 接口的返回（{code, msg, data: {fields, items}}）转成表。出错抛 NoData。"""
    if payload.get("code") != 0:
        raise NoData(f"Tushare 返回错误：{payload.get('msg') or payload.get('code')}")
    data = payload.get("data") or {}
    return pd.DataFrame(data.get("items") or [], columns=data.get("fields") or [])


def parse_daily_basic(df: pd.DataFrame, metric: str) -> pd.DataFrame:
    """daily_basic → date, value。Tushare 对亏损公司的 PE 给空值，这里记成 -1，
    看板据此显示「当前亏损，PE 没有意义」（和 AKShare 的负 PE 一样处理），历史分位也会跳过这些天。"""
    if df.empty:
        return pd.DataFrame(columns=["date", "value"])
    out = pd.DataFrame({"date": pd.to_datetime(df["trade_date"], format="%Y%m%d"),
                        "value": pd.to_numeric(df[metric], errors="coerce")})
    if metric == "pe_ttm":
        out["value"] = out["value"].fillna(-1.0)
    return out.dropna().sort_values("date").reset_index(drop=True)


def parse_qfq(daily: pd.DataFrame, adj: pd.DataFrame) -> pd.DataFrame:
    """不复权行情 × 复权因子 / 最新复权因子 = 前复权（和 AKShare 的 qfq 口径一致）。"""
    if daily.empty or adj.empty:
        return pd.DataFrame(columns=["date", "open", "high", "low", "close"])
    df = daily.merge(adj[["trade_date", "adj_factor"]], on="trade_date", how="inner")
    df = df.sort_values("trade_date").reset_index(drop=True)
    factor = pd.to_numeric(df["adj_factor"], errors="coerce")
    ratio = factor / factor.iloc[-1]
    out = pd.DataFrame({"date": pd.to_datetime(df["trade_date"], format="%Y%m%d")})
    for col in ("open", "high", "low", "close"):
        out[col] = pd.to_numeric(df[col], errors="coerce") * ratio
    return out


class Source(DataSource):
    name = "tushare"

    def __init__(self, token: Optional[str] = None) -> None:
        self.token = token if token is not None else _token()

    def _query(self, api_name: str, fields: str, _waited: bool = False, **params: Any) -> pd.DataFrame:
        if not self.token:
            raise NoData("没有设置 TUSHARE_TOKEN")
        body = json.dumps({"api_name": api_name, "token": self.token, "params": params,
                           "fields": fields}).encode("utf-8")
        last: Optional[Exception] = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
                with _OPENER.open(req, timeout=30) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                break
            except (OSError, ValueError) as exc:  # 网络抖动重试两次
                last = exc
                time.sleep(1.5 * (attempt + 1))
        else:
            raise NoData(f"连不上 Tushare：{last}")
        msg = str(payload.get("msg") or "")
        if not _waited and payload.get("code") not in (0, None) and ("每分钟" in msg or "频率" in msg):
            time.sleep(60)  # 超过每分钟调用次数：等一分钟再试一次
            return self._query(api_name, fields, _waited=True, **params)
        return to_frame(payload)

    def _a_share(self, symbol: str) -> str:
        sec = normalize(symbol)
        if sec.market != "A":
            raise NoData("Tushare 数据源只接了 A 股，港股交给下一个数据源")
        return f"{sec.code}.{sec.exchange}"

    @staticmethod
    def _range() -> Dict[str, str]:
        return {"start_date": (date.today() - timedelta(days=365 * YEARS)).strftime("%Y%m%d"),
                "end_date": date.today().strftime("%Y%m%d")}

    def valuation(self, symbol: str, metric: str) -> pd.DataFrame:
        if metric not in ("pb", "pe_ttm"):
            raise NoData(f"不支持 {metric}")
        df = self._query("daily_basic", f"trade_date,{metric}", ts_code=self._a_share(symbol), **self._range())
        return parse_daily_basic(df, metric)

    def price(self, symbol: str) -> pd.DataFrame:
        code = self._a_share(symbol)
        rng = self._range()
        daily = self._query("daily", "trade_date,open,high,low,close", ts_code=code, **rng)
        adj = self._query("adj_factor", "trade_date,adj_factor", ts_code=code, **rng)
        return parse_qfq(daily, adj)


__all__: List[str] = ["Source", "to_frame", "parse_daily_basic", "parse_qfq"]
