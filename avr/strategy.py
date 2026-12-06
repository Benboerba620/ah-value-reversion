"""网格回放（策略演示）和当前计划。参数在 rules.yaml 的 grid 段。

回放怎么避免「用到未来数据」：
  - 估值分位：每一天只用当天及以前的估值历史（analytics.percentile_path）
  - 现金流：每一天只用当天已经公布的年报（analytics.available_financials）
  - 成交：当天收盘后才知道信号，下一个交易日开盘成交
  - 加格：盘中最低价碰到加格价就成交（跳空低开则按开盘价成交）
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .analytics import availability_dates, cash_view, percentile_path


def combined_percentile_series(val: Dict[str, pd.DataFrame], metrics: List[str], mode: str,
                               lookback_years: float, min_history_years: float,
                               start: pd.Timestamp, stale_days: int = 30,
                               on_dates: Optional[pd.Series] = None) -> pd.DataFrame:
    """合成分位（any 取最低，all 取最高）。返回列 date, percentile。

    on_dates 给定时（例如交易日），就在这些日期上算：每个指标取当天能看到的最新观测，
    超过 stale_days 没更新的指标当作没有。不给时用各指标观测日的并集。
    """
    paths = []
    for m in metrics:
        df = val.get(m)
        if df is None or df.empty:
            if mode == "all":
                return pd.DataFrame(columns=["date", "percentile"])
            continue
        p = percentile_path(df, m, lookback_years, min_history_years,
                            start=start - pd.Timedelta(days=stale_days))[["date", "percentile"]]
        paths.append(p.rename(columns={"percentile": m}))
    if not paths:
        return pd.DataFrame(columns=["date", "percentile"])
    if on_dates is not None:
        dates = sorted(set(pd.to_datetime(pd.Series(on_dates))))
    else:
        dates = sorted(set().union(*[set(p["date"]) for p in paths]))
    grid = pd.DataFrame({"date": pd.to_datetime(dates).astype("datetime64[ns]")})
    for p in paths:
        p = p.sort_values("date").copy()
        p["date"] = p["date"].astype("datetime64[ns]")
        p["_d"] = p["date"]
        grid = pd.merge_asof(grid, p, on="date", direction="backward")
        col = p.columns[1]
        too_old = (grid["date"] - grid["_d"]).dt.days > stale_days
        grid.loc[too_old, col] = np.nan
        grid = grid.drop(columns=["_d"])
    cols = [c for c in grid.columns if c != "date"]
    vals = grid[cols]
    if mode == "any":
        comb = vals.min(axis=1, skipna=True)
    else:
        comb = vals.max(axis=1, skipna=False)
    return pd.DataFrame({"date": grid["date"], "percentile": comb})


def _cash_state_by_year(fin: Optional[pd.DataFrame], params: Dict[str, Any], lag: int,
                        dates: pd.Series) -> List[Optional[bool]]:
    """每个交易日当时能看到的年报下，现金流规则过不过（年报只在公布日变化，所以按公布日分段算）。"""
    if fin is None or fin.empty:
        return [None] * len(dates)
    avail = availability_dates(fin, lag)
    change_points = sorted(set(avail.dropna()))
    cache: Dict[tuple, Optional[bool]] = {}
    out: List[Optional[bool]] = []
    idx = np.searchsorted(np.array(change_points, dtype="datetime64[ns]"), dates.to_numpy(), side="right")
    for i, d in zip(idx, dates):
        # 同一批已公布年报 + 同一个自然年，结论相同（cash_view 会按年份判断年报是否太旧）
        key = (int(i), pd.Timestamp(d).year)
        if key not in cache:
            view = cash_view(fin, params, pd.Timestamp(d), lag)
            cache[key] = view.passed if view.ok else None
        out.append(cache[key])
    return out


def replay(price: pd.DataFrame, pct: pd.DataFrame, fin: Optional[pd.DataFrame],
           rules: Dict[str, Any], require_cashflow: bool = True) -> Dict[str, Any]:
    """在过去 replay_years 年里按规则逐日回放。返回成交、每一轮的结果和汇总。"""
    g = rules["grid"]
    thr = rules["valuation"]["max_percentile"]
    if price is None or price.empty:
        return {"ok": False, "note": "没有行情数据"}
    end = price["date"].iloc[-1]
    start = end - pd.DateOffset(years=g["replay_years"])
    px = price[price["date"] >= start].reset_index(drop=True)
    if len(px) < 20:
        return {"ok": False, "note": "回放区间内行情太少"}
    if pct is None or pct.empty:
        return {"ok": False, "note": "回放区间内没有可用的估值分位"}

    # 每个交易日能看到的最新合成分位（30 天以上没更新就当没有）
    p = pct.dropna(subset=["percentile"]).sort_values("date").copy()
    p["date"] = p["date"].astype("datetime64[ns]")
    p["_d"] = p["date"]
    left = px[["date"]].copy()
    left["date"] = left["date"].astype("datetime64[ns]")
    daily = pd.merge_asof(left, p, on="date", direction="backward")
    stale = (daily["date"] - daily["_d"]).dt.days > 30
    daily.loc[stale, "percentile"] = np.nan
    pct_d = daily["percentile"].to_numpy()

    if require_cashflow:
        cash_ok = _cash_state_by_year(fin, rules["cashflow"], g["report_lag_days"], px["date"])
    else:
        cash_ok = [True] * len(px)

    step = g["step_pct"] / 100.0
    stop = g["stop_loss_pct"] / 100.0 if g["stop_loss_pct"] is not None else None
    max_lots = g["max_lots"]
    trades: List[Dict[str, Any]] = []
    campaigns: List[Dict[str, Any]] = []
    lots: List[float] = []
    realized = 0.0          # 已实现盈亏（以「一格 = 1」为单位）
    pending: Optional[str] = None  # 收盘后决定、下一日开盘执行的动作：buy / exit / stop
    halted = False
    last_exit: Optional[pd.Timestamp] = None
    camp_start: Optional[pd.Timestamp] = None
    equity = []

    def close_campaign(d: pd.Timestamp, price_: float, reason: str) -> None:
        nonlocal lots, realized, halted, last_exit, camp_start
        invested = len(lots)
        value = sum(price_ / c for c in lots)
        pnl = value - invested
        realized += pnl
        campaigns.append({
            "start": camp_start.strftime("%Y-%m-%d"), "end": d.strftime("%Y-%m-%d"),
            "lots": invested, "avg_cost": round(invested / sum(1 / c for c in lots), 4),
            "exit_price": round(price_, 4), "return_on_invested": round(pnl / invested, 4),
            "return_on_budget": round(pnl / max_lots, 4), "days": int((d - camp_start).days),
            "exit_reason": reason, "open": False,
        })
        trades.append({"date": d.strftime("%Y-%m-%d"), "side": "sell", "price": round(price_, 4),
                       "lots": invested, "reason": reason})
        lots = []
        halted = False
        last_exit = d
        camp_start = None

    for i in range(len(px)):
        d = px["date"].iloc[i]
        o, h, l, c = (float(px[k].iloc[i]) for k in ("open", "high", "low", "close"))
        # 1) 开盘执行昨天收盘后的决定
        if pending == "buy" and not lots:
            lots.append(o)
            camp_start = d
            trades.append({"date": d.strftime("%Y-%m-%d"), "side": "buy", "price": round(o, 4),
                           "lots": 1, "reason": "估值信号首格"})
        elif pending in ("exit", "stop") and lots:
            close_campaign(d, o, "估值回到目标分位" if pending == "exit" else "触发止损")
        pending = None
        # 2) 盘中加格
        while lots and not halted and len(lots) < max_lots:
            trigger = lots[-1] * (1 - step)
            if l > trigger:
                break
            fill = min(o, trigger)
            lots.append(fill)
            trades.append({"date": d.strftime("%Y-%m-%d"), "side": "buy", "price": round(fill, 4),
                           "lots": 1, "reason": f"下跌加格（第 {len(lots)} 格）"})
        # 3) 收盘后判断
        pv = pct_d[i]
        if lots:
            avg = len(lots) / sum(1 / x for x in lots)
            if g["halt_on_fundamental_break"] and cash_ok[i] is False:
                halted = True
            if not np.isnan(pv) and pv >= g["exit_percentile"]:
                pending = "exit"
            elif stop is not None and c <= avg * (1 - stop):
                pending = "stop"
        else:
            cooled = last_exit is None or (d - last_exit).days >= g["cooldown_days"]
            if cooled and not np.isnan(pv) and pv <= thr and cash_ok[i] is True:
                pending = "buy"
        unreal = sum(c / x for x in lots) - len(lots) if lots else 0.0
        equity.append((d, 1 + (realized + unreal) / max_lots))

    last_close = float(px["close"].iloc[-1])
    open_pos = None
    if lots:
        invested = len(lots)
        pnl = sum(last_close / x for x in lots) - invested
        open_pos = {
            "start": camp_start.strftime("%Y-%m-%d"), "lots": invested,
            "avg_cost": round(invested / sum(1 / x for x in lots), 4),
            "last_price": round(last_close, 4), "return_on_invested": round(pnl / invested, 4),
            "return_on_budget": round(pnl / max_lots, 4), "halted": halted,
            "next_add_price": round(lots[-1] * (1 - step), 4) if len(lots) < max_lots and not halted else None,
        }
    eq = pd.Series([e[1] for e in equity])
    dd = float((eq / eq.cummax() - 1).min()) if len(eq) else 0.0
    closed = campaigns
    wins = sum(1 for cp in closed if cp["return_on_invested"] > 0)
    summary = {
        "start": px["date"].iloc[0].strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d"),
        "campaigns": len(closed), "wins": wins,
        "win_rate": round(wins / len(closed), 4) if closed else None,
        "total_return_on_budget": round(float(eq.iloc[-1] - 1), 4) if len(eq) else 0.0,
        "max_drawdown": round(dd, 4),
        "buy_and_hold": round(last_close / float(px["close"].iloc[0]) - 1, 4),
        "pending_action": pending,
    }
    return {
        "ok": True, "note": "", "trades": trades, "campaigns": campaigns, "open_position": open_pos,
        "summary": summary,
        "equity": [{"date": d.strftime("%Y-%m-%d"), "value": round(v, 5)} for d, v in equity],
    }


def plan(price_now: float, metric_value: Optional[float], metric_median: Optional[float],
         rules: Dict[str, Any]) -> Dict[str, Any]:
    """如果今天按规则开始：每一格的价格、买满后的平均成本、止损线、估值回到中位数对应的大致价格。"""
    g = rules["grid"]
    step = g["step_pct"] / 100.0
    levels = [round(price_now * (1 - step) ** k, 4) for k in range(g["max_lots"])]
    avg_full = len(levels) / sum(1 / x for x in levels)
    stop_line = round(avg_full * (1 - g["stop_loss_pct"] / 100.0), 4) if g["stop_loss_pct"] is not None else None
    target = None
    if metric_value and metric_median and metric_value > 0:
        target = round(price_now * metric_median / metric_value, 4)
    return {
        "levels": levels, "avg_cost_if_full": round(avg_full, 4), "stop_line_if_full": stop_line,
        "target_price_at_median": target,
        "target_note": "假设账面价值或盈利不变，估值回到历史中位数时的价格，只作参考",
    }
