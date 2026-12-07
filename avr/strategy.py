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
    """在过去 replay_years 年里按规则逐日回放。返回成交、每一轮的结果和汇总。

    买入（rules 的 buy 段）：left 左侧，信号出现就买、越跌越买；right 右侧，信号出现后等收盘站上均线再买、越涨越买。
    应对（respond 段）：估值回到 exit_percentile 全卖、止损、基本面变坏停止加格；
    可选的分批止盈、基本面变坏卖出、时间止损默认不开。
    每格金额相同，盈亏以「一格 = 1」为单位；分批止盈卖掉的是每一格的一半。
    """
    g = rules["grid"]
    thr = rules["valuation"]["max_percentile"]
    if price is None or price.empty:
        return {"ok": False, "note": "没有行情数据"}
    end = price["date"].iloc[-1]
    start = end - pd.DateOffset(years=g["replay_years"])
    entry = g.get("entry", "left")
    # 均线用整段行情算，回放第一天也有完整的均线（只用当天及以前的收盘价）
    ma_all = price["close"].astype(float).rolling(int(g.get("right_ma_days") or 20)).mean()
    keep = price["date"] >= start
    px = price[keep].reset_index(drop=True)
    ma = ma_all[keep].reset_index(drop=True).to_numpy()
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
    tp_half = g.get("take_profit_half_percentile")
    sell_break = bool(g.get("sell_on_fundamental_break"))
    max_hold = g.get("max_hold_years")
    max_lots = g["max_lots"]
    cost = (g.get("cost_pct") or 0) / 100.0   # 单边交易成本：买入价按高这么多算，卖出价按低这么多算
    trades: List[Dict[str, Any]] = []
    campaigns: List[Dict[str, Any]] = []
    lots: List[List[float]] = []   # 每一格 [含成本的买入价, 还剩几成, 成交价]，分批止盈后「还剩几成」变成 0.5
    realized = 0.0          # 已实现盈亏（以「一格 = 1」为单位）
    camp_realized = 0.0     # 这一轮里分批止盈已经实现的盈亏
    pending: Optional[str] = None  # 收盘后决定、下一日开盘执行的动作：buy / exit / stop / break / time / half
    halted = False          # 停止加格（基本面变坏，或已经开始分批止盈）
    trimmed = False         # 这一轮已经卖过一半
    armed = False           # 右侧：估值信号出现过，等企稳
    last_exit: Optional[pd.Timestamp] = None
    camp_start: Optional[pd.Timestamp] = None
    equity = []
    reasons = {"exit": "估值回到目标分位", "stop": "触发止损", "break": "基本面变坏，卖出", "time": "持有到期，估值仍没回到目标"}

    def value_of(price_: float) -> float:
        return sum(f * price_ / c for c, f, _ in lots)

    def cost_left() -> float:
        return sum(f for _, f, _ in lots)

    def avg_cost() -> float:
        return len(lots) / sum(1 / c for c, _, _ in lots)

    def close_campaign(d: pd.Timestamp, price_: float, reason: str) -> None:
        nonlocal lots, realized, halted, last_exit, camp_start, camp_realized, trimmed
        invested = len(lots)
        net = price_ * (1 - cost)
        pnl = camp_realized + value_of(net) - cost_left()
        realized += value_of(net) - cost_left()
        campaigns.append({
            "start": camp_start.strftime("%Y-%m-%d"), "end": d.strftime("%Y-%m-%d"),
            "lots": invested, "avg_cost": round(avg_cost(), 4),
            "exit_price": round(price_, 4), "return_on_invested": round(pnl / invested, 4),
            "return_on_budget": round(pnl / max_lots, 4), "days": int((d - camp_start).days),
            "exit_reason": reason, "trimmed": trimmed, "open": False,
        })
        trades.append({"date": d.strftime("%Y-%m-%d"), "side": "sell", "price": round(price_, 4),
                       "lots": round(cost_left(), 4), "reason": reason})
        lots = []
        halted = False
        trimmed = False
        camp_realized = 0.0
        last_exit = d
        camp_start = None

    for i in range(len(px)):
        d = px["date"].iloc[i]
        o, h, l, c = (float(px[k].iloc[i]) for k in ("open", "high", "low", "close"))
        # 1) 开盘执行昨天收盘后的决定
        if pending == "buy" and not lots:
            lots.append([o * (1 + cost), 1.0, o])
            camp_start = d
            armed = False
            trades.append({"date": d.strftime("%Y-%m-%d"), "side": "buy", "price": round(o, 4), "lots": 1,
                           "reason": "估值信号首格" if entry == "left" else "估值信号后企稳，买首格"})
        elif pending == "half" and lots:
            gain = sum(0.5 * f * (o * (1 - cost) / cst - 1) for cst, f, _ in lots)
            sold = cost_left() * 0.5
            for lot in lots:
                lot[1] *= 0.5
            realized += gain
            camp_realized += gain
            trimmed = halted = True
            trades.append({"date": d.strftime("%Y-%m-%d"), "side": "sell", "price": round(o, 4),
                           "lots": round(sold, 4), "reason": "估值回升，先卖一半"})
        elif pending in reasons and lots:
            close_campaign(d, o, reasons[pending])
        pending = None
        # 2) 盘中加格：左侧越跌越买，右侧越涨越买
        while lots and not halted and len(lots) < max_lots:
            last = lots[-1][2]
            if entry == "left":
                trigger = last * (1 - step)
                if l > trigger:
                    break
                fill, why = min(o, trigger), f"下跌加格（第 {len(lots) + 1} 格）"
            else:
                trigger = last * (1 + step)
                if h < trigger:
                    break
                fill, why = max(o, trigger), f"上涨加格（第 {len(lots) + 1} 格）"
            lots.append([fill * (1 + cost), 1.0, fill])
            trades.append({"date": d.strftime("%Y-%m-%d"), "side": "buy", "price": round(fill, 4), "lots": 1, "reason": why})
        # 3) 收盘后判断
        pv = pct_d[i]
        if lots:
            if g["halt_on_fundamental_break"] and cash_ok[i] is False:
                halted = True
            if not np.isnan(pv) and pv >= g["exit_percentile"]:
                pending = "exit"
            elif stop is not None and c <= avg_cost() * (1 - stop):
                pending = "stop"
            elif sell_break and cash_ok[i] is False:
                pending = "break"
            elif max_hold is not None and (d - camp_start).days >= max_hold * 365.25:
                pending = "time"
            elif tp_half is not None and not trimmed and not np.isnan(pv) and pv >= tp_half:
                pending = "half"
        else:
            cooled = last_exit is None or (d - last_exit).days >= g["cooldown_days"]
            signal = cooled and not np.isnan(pv) and pv <= thr and cash_ok[i] is True
            if entry == "left":
                if signal:
                    pending = "buy"
            else:
                if signal:
                    armed = True
                if armed and ((not np.isnan(pv) and pv >= g["exit_percentile"]) or cash_ok[i] is False):
                    armed = False   # 还没企稳估值就回升了，或者基本面变坏：这次信号作废
                if armed and not np.isnan(ma[i]) and c > ma[i]:
                    pending = "buy"
        unreal = value_of(c) - cost_left() if lots else 0.0
        equity.append((d, 1 + (realized + unreal) / max_lots))

    last_close = float(px["close"].iloc[-1])
    open_pos = None
    if lots:
        invested = len(lots)
        pnl = camp_realized + value_of(last_close) - cost_left()
        nxt = lots[-1][2] * (1 - step if entry == "left" else 1 + step)
        open_pos = {
            "start": camp_start.strftime("%Y-%m-%d"), "lots": invested,
            "avg_cost": round(avg_cost(), 4),
            "last_price": round(last_close, 4), "return_on_invested": round(pnl / invested, 4),
            "return_on_budget": round(pnl / max_lots, 4), "halted": halted, "trimmed": trimmed,
            "next_add_price": round(nxt, 4) if len(lots) < max_lots and not halted else None,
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
        "pending_action": pending, "waiting_for_rebound": armed and not lots,
    }
    return {
        "ok": True, "note": "", "trades": trades, "campaigns": campaigns, "open_position": open_pos,
        "summary": summary,
        "equity": [{"date": d.strftime("%Y-%m-%d"), "value": round(v, 5)} for d, v in equity],
    }


# config/decisions.yaml 里的状态 → rules.yaml position 段里对应的仓位项
STATUS_POSITION = {"观察池": "observe_pct", "研究中": "research_pct", "确认可买": "confirmed_pct"}


def plan(price_now: float, metric_value: Optional[float], metric_median: Optional[float],
         rules: Dict[str, Any], status: str = "观察池") -> Dict[str, Any]:
    """如果今天按规则开始：每一格的价格、买满后的平均成本、止损线、估值回到中位数对应的大致价格，
    以及按状态给的建议仓位（占总资金的 %，平均分到每一格）。"""
    g = rules["grid"]
    step = g["step_pct"] / 100.0
    right = g.get("entry", "left") == "right"
    levels = [round(price_now * ((1 + step) if right else (1 - step)) ** k, 4) for k in range(g["max_lots"])]
    avg_full = len(levels) / sum(1 / x for x in levels)
    stop_line = round(avg_full * (1 - g["stop_loss_pct"] / 100.0), 4) if g["stop_loss_pct"] is not None else None
    target = None
    if metric_value and metric_median and metric_value > 0:
        target = round(price_now * metric_median / metric_value, 4)
    sizing = None
    pos = rules.get("position")
    if pos:
        total = min(pos[STATUS_POSITION.get(status, "observe_pct")], pos["max_single_pct"])
        sizing = {"status": status, "total_pct": total, "per_lot_pct": round(total / g["max_lots"], 3),
                  "max_positions": pos["max_positions"]}
    return {
        "entry": "right" if right else "left",
        "levels": levels, "avg_cost_if_full": round(avg_full, 4), "stop_line_if_full": stop_line,
        "target_price_at_median": target,
        "target_note": "假设账面价值或盈利不变，估值回到历史中位数时的价格，只作参考",
        "sizing": sizing,
    }
