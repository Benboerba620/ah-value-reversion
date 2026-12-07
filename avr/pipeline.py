"""完整流程：股票池 → 按 pipeline 逐步筛选 → 通过的做网格回放和监控 → 写结果给网页读。"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pandas as pd

from . import __version__
from .analytics import available_financials, correlation_groups, percentile_path, roic_by_year, roic_view
from .decisions import DEFAULT as DEFAULT_STATUS, load as load_decisions
from .config import Config
from .reasons import load_cards, write_queue
from .rules import RuleContext, load_rule
from .sources import Cache, SourceChain
from .strategy import combined_percentile_series, plan, replay
from .symbols import normalize

Log = Callable[[str], None]


def _stderr(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def jsonable(x: Any) -> Any:
    """转成能写 JSON 的格式：NaN/无穷 → null，numpy 数字 → Python 数字，日期 → 文字。"""
    if x is pd.NaT or x is None:
        return None
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        f = float(x)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (pd.Timestamp, dt.datetime, dt.date)):
        return x.strftime("%Y-%m-%d")
    return x


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(jsonable(data), fh, ensure_ascii=False, allow_nan=False)
    os.replace(tmp, path)


def build_universe(cfg: Config, chain: SourceChain, log: Log) -> List[Dict[str, str]]:
    seen: Dict[str, Dict[str, str]] = {}
    for item in cfg.settings["universe"]:
        if item["type"] == "index":
            try:
                df = chain.get("universe", str(item["code"]))
            except Exception as exc:
                log(f"  股票池 {item['code']} 取不到：{exc}")
                continue
            for sym, name in zip(df["symbol"], df["name"]):
                seen.setdefault(sym, {"symbol": sym, "name": name})
            log(f"  股票池 {item['code']}：{len(df)} 只")
        else:
            for raw in item["symbols"]:
                try:
                    sym = normalize(raw).symbol
                except ValueError as exc:
                    log(f"  跳过 {raw}：{exc}")
                    continue
                seen.setdefault(sym, {"symbol": sym, "name": ""})
    return list(seen.values())


def _score(rec: Dict[str, Any], rules: Dict[str, Any], card: Optional[Dict[str, Any]]) -> float:
    r = rules["ranking"]
    thr = rules["valuation"]["max_percentile"] or 1
    pct = rec.get("percentile")
    depth = max(0.0, min(1.0, (thr - pct) / thr)) if pct is not None else 0.0
    ratio = (rec["steps"].get("cashflow", {}).get("metrics") or {}).get("fcf_to_profit")
    cash_q = max(0.0, min(1.0, ratio)) if isinstance(ratio, (int, float)) else 0.5
    reason = {"temporary": 1.0, "unclear": 0.5, "structural": 0.0}.get(card["verdict"], 0.5) if card else 0.5
    w = [r["weight_valuation_depth"], r["weight_cash_quality"], r["weight_reason"]]
    total = sum(w) or 1
    return round((w[0] * depth + w[1] * cash_q + w[2] * reason) / total * 100, 1)


def _detail(ctx: RuleContext, rec: Dict[str, Any], rules: Dict[str, Any]) -> Dict[str, Any]:
    sym = rec["symbol"]
    vp = rules["valuation"]
    val_metrics = rec["steps"].get("valuation", {}).get("metrics", {})
    used = val_metrics.get("metrics_used") or list(vp["metrics"])
    val = {m: ctx.fetch("valuation", sym, m) for m in vp["metrics"]}
    paths = {}
    for m, df in val.items():
        if df is not None:
            paths[m] = percentile_path(df, m, vp["lookback_years"], vp["min_history_years"]).to_dict(orient="records")
    price = ctx.fetch("price", sym)
    fin = ctx.fetch("financials", sym)
    out: Dict[str, Any] = {"symbol": sym, "name": rec["name"], "market": rec["market"],
                           "steps": rec["steps"], "valuation_paths": paths, "metrics_used": used,
                           "roic": rec.get("roic"),
                           "roic_years": roic_by_year(available_financials(fin, ctx.as_of, rules["grid"]["report_lag_days"]))
                           if fin is not None else []}
    if price is None:
        out["replay"] = {"ok": False, "note": "取不到行情：" + ctx.error("price", sym)[:160]}
        out["price"] = []
        return out
    g = rules["grid"]
    start = price["date"].iloc[-1] - pd.DateOffset(years=g["replay_years"])
    comb = combined_percentile_series({m: val.get(m) for m in used}, used, vp["mode"],
                                      vp["lookback_years"], vp["min_history_years"], start,
                                      on_dates=price.loc[price["date"] >= start, "date"])
    rp = replay(price, comb, fin, rules, require_cashflow="cashflow" in rules["pipeline"])
    out["replay"] = rp
    out["combined_percentile"] = comb[comb["date"] >= start].to_dict(orient="records")
    shown = price[price["date"] >= start]
    ohlc = ["open", "high", "low", "close"]
    shown = shown[["date"] + ohlc].copy()
    shown[ohlc] = shown[ohlc].round(4)  # 只对价格四舍五入；新版 pandas 对日期列调用 round 会警告
    out["price"] = shown.to_dict(orient="records")
    # 当前计划用分位最低的那个指标估算目标价
    views = val_metrics.get("views", {})
    best = None
    for m in used:
        v = views.get(m) or {}
        if v.get("ok") and (best is None or v["percentile"] < best["percentile"]):
            best = v
    last_close = float(price["close"].iloc[-1])
    out["plan"] = plan(last_close, best.get("value") if best else None, best.get("median") if best else None, rules,
                       status=rec.get("decision", DEFAULT_STATUS))
    out["plan"]["price_now"] = last_close
    out["plan"]["price_date"] = price["date"].iloc[-1]
    out["plan"]["metric"] = best.get("metric") if best else None
    out["monitor"] = _monitor(rec, rp, rules)
    return out


def _monitor(rec: Dict[str, Any], rp: Dict[str, Any], rules: Dict[str, Any]) -> List[Dict[str, Any]]:
    g = rules["grid"]
    items = []
    pct = rec.get("percentile")
    items.append({"item": "估值合成分位", "value": f"{pct:.1f}%" if pct is not None else "—",
                  "threshold": f"回到 ≥ {g['exit_percentile']}% 时卖出", "ok": True})
    cf = rec["steps"].get("cashflow")
    if cf:
        for c in (cf.get("metrics") or {}).get("checks", []):
            items.append({**c, "item": "基本面：" + c["item"]})
        ly = (cf.get("metrics") or {}).get("latest_year")
        if ly:
            items.append({"item": "最新年报", "value": f"{ly} 年", "threshold": "新年报公布后重跑", "ok": True})
    op = rp.get("open_position") if rp.get("ok") else None
    if op:
        items.append({"item": "回放中的持仓", "value": f"{op['lots']} 格，均价 {op['avg_cost']:.2f}",
                      "threshold": "停止加格" if op["halted"] else (f"下一格 {op['next_add_price']:.2f}" if op["next_add_price"] else "已买满"),
                      "ok": not op["halted"]})
        if g["stop_loss_pct"] is not None:
            line = op["avg_cost"] * (1 - g["stop_loss_pct"] / 100)
            items.append({"item": "止损线", "value": f"{line:.2f}", "threshold": f"现价 {op['last_price']:.2f}",
                          "ok": op["last_price"] > line})
    return items


def run(cfg: Config, chain: Optional[SourceChain] = None, as_of: Optional[pd.Timestamp] = None,
        out_dir: Optional[Path] = None, reasons_dir: Optional[Path] = None,
        symbols: Optional[List[str]] = None, limit: Optional[int] = None,
        mode: str = "live", scope: Optional[str] = None, log: Log = _stderr) -> Dict[str, Any]:
    t0 = time.time()
    rules = cfg.rules
    out_dir = Path(out_dir) if out_dir else cfg.data_dir / "out"
    reasons_dir = Path(reasons_dir) if reasons_dir else cfg.root / "reasons"
    if chain is None:
        cache = Cache(cfg.data_dir / "cache", cfg.settings["cache_hours"])
        chain = SourceChain(cfg.settings["sources"], cache)
    as_of = pd.Timestamp(as_of) if as_of is not None else pd.Timestamp(dt.date.today())
    workers = cfg.settings["workers"]

    log("1/4 读取股票池")
    if symbols:
        uni = []
        for s in symbols:
            uni.append({"symbol": normalize(s).symbol, "name": ""})
    else:
        uni = build_universe(cfg, chain, log)
    if limit:
        uni = uni[:limit]
    if not uni:
        raise RuntimeError("股票池是空的：检查 config/settings.yaml 的 universe，或网络是否正常")
    log(f"  共 {len(uni)} 只")

    ctx = RuleContext(chain, rules, as_of)
    decisions, decision_problems = load_decisions(cfg.config_dir / "decisions.yaml")
    records = []
    for u in uni:
        sec = normalize(u["symbol"])
        records.append({"symbol": sec.symbol, "name": u["name"], "market": sec.market,
                        "status": "passed", "stopped_at": None, "steps": {}, "percentile": None,
                        "decision": decisions.get(sec.symbol, DEFAULT_STATUS)})

    funnel = []
    alive = records
    for si, name in enumerate(rules["pipeline"]):
        rule = load_rule(name)
        title = getattr(rule, "TITLE", name)
        log(f"2/4 第 {si + 1} 步「{title}」：{len(alive)} 只")

        def one(rec: Dict[str, Any]) -> Dict[str, Any]:
            try:
                res = rule.evaluate(ctx, rec["symbol"]).to_dict()
            except Exception as exc:  # 规则代码出错：记下来，不中断整个流程
                res = {"passed": None, "summary": f"规则出错：{type(exc).__name__}: {exc}", "metrics": {}, "error": True}
            return res

        done = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = []
            for res in pool.map(one, alive):
                results.append(res)
                done += 1
                if done % 25 == 0:
                    log(f"    {done}/{len(alive)}")
        nxt = []
        counts = {"step": name, "title": title, "entered": len(alive), "passed": 0, "failed": 0, "missing": 0,
                  "by_market": {}}
        for rec, res in zip(alive, results):
            rec["steps"][name] = res
            if name == "valuation":
                rec["percentile"] = (res.get("metrics") or {}).get("percentile")
            bm = counts["by_market"].setdefault(rec["market"], {"entered": 0, "passed": 0})
            bm["entered"] += 1
            ok = res["passed"]
            if ok is None:
                counts["missing"] += 1
                if rules["on_missing"] == "pass" and not res.get("error"):
                    ok = True
            if ok:
                counts["passed"] += 1
                bm["passed"] += 1
                nxt.append(rec)
            else:
                if res["passed"] is False:
                    counts["failed"] += 1
                rec["status"] = "error" if res.get("error") else ("missing" if res["passed"] is None else "failed")
                rec["stopped_at"] = name
        funnel.append(counts)
        alive = nxt
        if si == 0 and mode == "live" and counts["entered"] and counts["missing"] == counts["entered"]:
            # 一只都没取到数据（多半是断网）：不写结果，免得看板显示一屏「数据不足」、盖掉之前的结果或演示
            raise RuntimeError("一只股票的数据都没取到，多半是网络问题（免费接口在国内网络下最稳）。之前的结果没有改动。")

    # 名称补全（股票池没给名称的，用公司资料里的）
    nameless = [r for r in records if not r["name"]]
    if nameless:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(lambda r: ctx.fetch("profile", r["symbol"]), nameless))
    for rec in records:
        prof = ctx.peek("profile", rec["symbol"])
        if not rec["name"]:
            rec["name"] = (prof or {}).get("name", "") or rec["symbol"]
        rec["industry"] = (prof or {}).get("industry", "")

    # 看板的 PE-ROIC 四象限图要看整个股票池，所以所有股票都取年报（有缓存，第二次很快）
    log(f"  取年报算 ROIC（画四象限图用）：{len(records)} 只")
    lag = rules["grid"]["report_lag_days"]

    def enrich(rec: Dict[str, Any]) -> None:
        fin = ctx.fetch("financials", rec["symbol"])
        rec["roic"] = roic_view(fin, as_of, lag) if fin is not None else None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(enrich, records))

    log(f"3/4 网格回放和监控：{len(alive)} 只")
    stocks_dir = out_dir / "stocks"
    details: Dict[str, Dict[str, Any]] = {}

    def detail(rec: Dict[str, Any]) -> None:
        try:
            details[rec["symbol"]] = _detail(ctx, rec, rules)
        except Exception as exc:
            details[rec["symbol"]] = {"symbol": rec["symbol"], "name": rec["name"], "market": rec["market"],
                                      "steps": rec["steps"], "price": [],
                                      "replay": {"ok": False, "note": f"回放出错：{type(exc).__name__}: {exc}"}}

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(detail, alive))

    log("4/4 原因卡和排序")
    cards, card_problems = load_cards(reasons_dir, as_of.date())
    for rec in alive:
        card = cards.get(rec["symbol"])
        rec["reason"] = {"verdict": card["verdict"], "verdict_text": card["verdict_text"],
                         "updated": card["updated"], "stale": card["stale"]} if card else None
        rec["score"] = _score(rec, rules, card)
        rp = details.get(rec["symbol"], {}).get("replay", {})
        rec["replay"] = rp.get("summary") if rp.get("ok") else None
        rec["holding"] = bool(rp.get("open_position")) if rp.get("ok") else False
        d = details.get(rec["symbol"])
        if d is not None:
            d["reason_card"] = card
            d["score"] = rec["score"]
            d["percentile"] = rec["percentile"]
            d["industry"] = rec.get("industry", "")
    ranked = sorted(alive, key=lambda r: -r["score"])
    # 可选：相关性分组（rules.yaml position.correlation_group），只看通过筛选的股票
    groups_out = None
    cg = (rules.get("position") or {}).get("correlation_group")
    if cg:
        prices = {r["symbol"]: ctx.peek("price", r["symbol"]) for r in alive}
        groups_out = []
        for g_ in correlation_groups(prices, cg["window_days"], cg["threshold"]):
            pct = sum((((details.get(s_) or {}).get("plan") or {}).get("sizing") or {}).get("total_pct", 0) for s_ in g_)
            groups_out.append({"symbols": g_, "suggested_pct": round(pct, 2), "over": pct > cg["max_group_pct"]})
    for i, rec in enumerate(ranked):
        rec["recommend"] = i < rules["ranking"]["top_n"]
        rec["rank"] = i + 1
    if stocks_dir.exists():
        for stale in stocks_dir.glob("*.json"):
            stale.unlink()
    for sym, d in details.items():
        write_json(stocks_dir / f"{sym}.json", d)

    queue = [{"symbol": r["symbol"], "name": r["name"], "percentile": r["percentile"],
              "status": "没有原因卡" if not r.get("reason") else "原因卡超过 90 天，需要更新"}
             for r in ranked if not r.get("reason") or r["reason"]["stale"]]
    if mode == "live":
        write_queue(reasons_dir, queue)

    run_info = {
        "version": __version__,
        "mode": mode,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "as_of": as_of.strftime("%Y-%m-%d"),
        "seconds": round(time.time() - t0, 1),
        "universe_size": len(records),
        # sample = 典型公司案例；symbols = 指定的几只；universe = 完整股票池
        "scope": scope or ("symbols" if symbols else "universe"),
        "sources_used": dict(chain.used),
        "funnel": funnel,
        "finalists": [r["symbol"] for r in ranked],
        "reason_queue": len(queue),
        "card_problems": card_problems,
        "decision_problems": decision_problems,
        "correlation_groups": groups_out,
        "rules": rules,
        "stocks": records,
    }
    write_json(out_dir / "run.json", run_info)
    log(f"完成：{len(records)} 只 → {len(alive)} 只通过，用时 {run_info['seconds']} 秒。结果在 {out_dir}")
    return run_info
