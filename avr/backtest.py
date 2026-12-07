"""全股票池回测：股票池里每一只都按规则回放一遍（`python -m avr backtest`）。

平时的 `run` 只给通过筛选的股票画回放；这里每一只都跑，看这套规则放到整个股票池上表现怎样。
要下载每只股票的行情，第一次比 run 慢；数据有缓存，第二次很快。

和个股页的回放是同一套代码（avr/strategy.py 的 replay），每一天只用当天以前的数据。
不在回放里的：行业排除按今天的行业算（排除的行业不回放）；第 4 步「赚钱能力稳定」和你的细筛状态不进回放；
股票池是今天的成分股（幸存者偏差：中途被剔除的公司不在里面，结果会偏好）。交易成本按 rules.yaml 的 replay.cost_pct 扣。
结果是一只一只股票的回放，不是整个组合的回测。
"""
from __future__ import annotations

import csv
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

from .config import Config
from .rules import RuleContext, load_rule
from .sources import Cache, SourceChain
from .strategy import combined_percentile_series, replay

Log = Callable[[str], None]

COLUMNS = [("symbol", "代码"), ("name", "名称"), ("industry", "行业"), ("campaigns", "完整轮数"), ("wins", "赚钱轮数"),
           ("strategy_return", "按规则回放收益"), ("buy_and_hold", "一直持有收益"), ("max_drawdown", "按规则最大回撤"),
           ("holding_now", "现在是否持有"), ("note", "说明")]


def one(ctx: RuleContext, rules: Dict[str, Any], sym: str, name: str) -> Dict[str, Any]:
    row: Dict[str, Any] = {"symbol": sym, "name": name, "industry": "", "campaigns": None, "wins": None,
                           "strategy_return": None, "buy_and_hold": None, "max_drawdown": None, "holding_now": None, "note": ""}
    if "sector" in rules["pipeline"]:
        sec = load_rule("sector").evaluate(ctx, sym)
        row["industry"] = sec.metrics.get("industry", "")
        if sec.passed is False:
            row["note"] = "行业排除，不回放：" + sec.summary
            return row
    val = load_rule("valuation").evaluate(ctx, sym)
    used = val.metrics.get("metrics_used") or list(rules["valuation"]["metrics"])
    price = ctx.fetch("price", sym)
    if price is None:
        row["note"] = "取不到行情"
        return row
    vp, g = rules["valuation"], rules["grid"]
    start = price["date"].iloc[-1] - pd.DateOffset(years=g["replay_years"])
    vals = {m: ctx.fetch("valuation", sym, m) for m in used}
    comb = combined_percentile_series(vals, used, vp["mode"], vp["lookback_years"], vp["min_history_years"], start,
                                      on_dates=price.loc[price["date"] >= start, "date"])
    rp = replay(price, comb, ctx.fetch("financials", sym), rules, require_cashflow="cashflow" in rules["pipeline"])
    if not rp.get("ok"):
        row["note"] = rp.get("note", "")
        return row
    s = rp["summary"]
    row.update({"campaigns": s["campaigns"], "wins": s["wins"], "strategy_return": s["total_return_on_budget"],
                "buy_and_hold": s["buy_and_hold"], "max_drawdown": s["max_drawdown"],
                "holding_now": bool(rp.get("open_position"))})
    if not rp["trades"]:
        row["note"] = "回放期间没有出现买入信号"
    return row


def summarize(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    done = [r for r in rows if r["strategy_return"] is not None]
    traded = [r for r in done if r["campaigns"] or r["holding_now"]]
    camps = sum(r["campaigns"] or 0 for r in traded)
    wins = sum(r["wins"] or 0 for r in traded)
    avg = lambda xs: round(sum(xs) / len(xs), 4) if xs else None  # noqa: E731
    return {
        "stocks": len(rows), "replayed": len(done), "traded": len(traded),
        "campaigns": camps, "win_rate": round(wins / camps, 4) if camps else None,
        "avg_strategy_return": avg([r["strategy_return"] for r in traded]),
        "avg_buy_and_hold": avg([r["buy_and_hold"] for r in traded]),
        "beat_buy_and_hold": sum(1 for r in traded if r["strategy_return"] > r["buy_and_hold"]),
    }


def run_backtest(cfg: Config, universe: List[Dict[str, str]], chain: Optional[SourceChain] = None,
                 as_of: Optional[pd.Timestamp] = None, out_path: Optional[Path] = None, log: Log = print) -> Dict[str, Any]:
    t0 = time.time()
    if chain is None:
        chain = SourceChain(cfg.settings["sources"], Cache(cfg.data_dir / "cache", cfg.settings["cache_hours"]))
    as_of = pd.Timestamp(as_of) if as_of is not None else pd.Timestamp.today().normalize()
    ctx = RuleContext(chain, cfg.rules, as_of)
    rows: List[Dict[str, Any]] = []

    def job(u: Dict[str, str]) -> Dict[str, Any]:
        try:
            return one(ctx, cfg.rules, u["symbol"], u.get("name", ""))
        except Exception as exc:  # 一只出错不影响别的
            return {"symbol": u["symbol"], "name": u.get("name", ""), "note": f"回放出错：{type(exc).__name__}: {exc}",
                    **{k: None for k, _ in COLUMNS if k not in ("symbol", "name", "note")}}

    with ThreadPoolExecutor(max_workers=cfg.settings["workers"]) as pool:
        for i, row in enumerate(pool.map(job, universe), 1):
            rows.append(row)
            if i % 25 == 0:
                log(f"  {i}/{len(universe)}")
    for r in rows:
        if not r["name"]:
            r["name"] = (ctx.peek("profile", r["symbol"]) or {}).get("name", "") or r["symbol"]
    out_path = Path(out_path) if out_path else cfg.data_dir / "out" / "backtest.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:  # utf-8-sig：Excel 直接打开不乱码
        w = csv.writer(f)
        w.writerow([title for _, title in COLUMNS])
        for r in sorted(rows, key=lambda r: (r["strategy_return"] is None, -(r["strategy_return"] or 0))):
            w.writerow(["" if r[k] is None else ("是" if r[k] is True else "否" if r[k] is False else r[k]) for k, _ in COLUMNS])
    summary = summarize(rows)
    summary.update({"seconds": round(time.time() - t0, 1), "path": str(out_path), "as_of": as_of.strftime("%Y-%m-%d"),
                    "replay_years": cfg.rules["grid"]["replay_years"]})
    return summary
