"""命令行入口：python -m avr <命令>

  run      用真实数据跑一遍筛选和回放（--sample 只跑 20 家典型公司，约 2~3 分钟）
  daily    每天更新用：跑完整股票池并列出今天的跟踪；--schedule 设成每个工作日自动跑
  snapshot 装入项目自带的数据快照（350 只的真实结果）；维护者用 --make 重新打包
  demo     没网时用虚构数据生成一份演示结果（几秒钟）
  serve    打开看板网页（默认 http://127.0.0.1:8765）
  track    列出今天该扫描的跟踪，写进 tracking/_scan.md 给 AI 照做
  check    检查配置、原因卡、跟踪和数据源有没有写错
  probe    看某只股票能取到哪些数据，用来测试新数据源，例如 python -m avr probe 600519
"""
from __future__ import annotations

import argparse
import copy
import sys

from . import __version__, command


def _load_cfg():
    from .config import ConfigError, load

    try:
        return load()
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)


def demo_config(cfg):
    from .config import Config

    settings = copy.deepcopy(cfg.settings)
    settings["sources"] = ["demo"]
    settings["universe"] = [{"type": "index", "code": "DEMO"}]
    return Config(rules=copy.deepcopy(cfg.rules), settings=settings, root=cfg.root, config_dir=cfg.config_dir)


def cmd_demo(args) -> int:
    from .pipeline import run
    from .sources import SourceChain
    from .sources.demo_source import END

    cfg = demo_config(_load_cfg())
    run(cfg, chain=SourceChain(["demo"]), as_of=END, out_dir=cfg.data_dir / "demo_out",
        reasons_dir=cfg.root / "demo" / "reasons", mode="demo")
    print(f"演示结果已生成。打开看板：{command('serve --demo')}")
    return 0


def cmd_run(args) -> int:
    from .pipeline import run

    cfg = _load_cfg()
    try:
        symbols = args.symbols or (cfg.settings["sample"] if args.sample else None)
        run(cfg, symbols=symbols, limit=args.limit, scope="sample" if args.sample and not args.symbols else None)
    except (RuntimeError, ValueError) as exc:
        print(f"没跑成：{exc}", file=sys.stderr)
        return 1
    print(f"完成。打开看板：{command('serve')}")
    return 0


def cmd_serve(args) -> int:
    from .server import serve

    cfg = _load_cfg()
    host = args.host or cfg.settings["server"]["host"]
    port = args.port or cfg.settings["server"]["port"]
    serve(cfg, host, port, demo=args.demo, open_browser=args.open)
    return 0


def cmd_snapshot(args) -> int:
    from . import snapshot

    cfg = _load_cfg()
    try:
        if args.make:
            m = snapshot.make(cfg)
            print(f"快照已生成：{snapshot.snapshot_path(cfg)}（{m['size_mb']} MB，参考日期 {m['as_of']}，{m['universe_size']} 只 → {m['finalists']} 只通过）")
            return 0
        m = snapshot.restore(cfg, force=args.force)
    except Exception as exc:  # 快照坏了或格式不对
        print(f"{'快照没打包成' if args.make else '快照装不进来'}：{exc}", file=sys.stderr)
        return 1
    if m:
        print(f"已装入数据快照：参考日期 {m['as_of']}，{m['universe_size']} 只 → {m['finalists']} 只通过。")
        print(f"想更新到最新数据：{command('run')}（快照里没过期的数据会接着用）")
        return 0
    if not snapshot.snapshot_path(cfg).exists():
        print("项目里没有数据快照（snapshot/data-snapshot.zip）。", file=sys.stderr)
        return 1
    print(f"已经有结果了，没有覆盖。要换成快照：{command('snapshot --force')}")
    return 0


def cmd_daily(args) -> int:
    from . import daily

    cfg = _load_cfg()
    try:
        if args.unschedule:
            print(daily.unschedule(cfg))
            return 0
        if args.schedule:
            print(daily.schedule(cfg, args.at))
            print(f"每次的结果追加在 {daily.log_path(cfg).relative_to(cfg.root)}。取消：{command('daily --unschedule')}")
            return 0
    except Exception as exc:
        print(f"定时任务没设成：{exc}。可以把这句话发给你的 AI，让它帮你设。", file=sys.stderr)
        return 1
    return daily.run_daily(cfg)


def _encoding_hint(cfg) -> None:
    """不是 UTF-8 但读得出来的文件（多半是 Windows 上用 PowerShell 5.1 或旧记事本存的），提醒改回 UTF-8。"""
    from . import TextEncodingError, text_encoding

    files = sorted(cfg.config_dir.glob("*.yaml")) + [
        f for d in ("tracking", "reasons") for f in sorted((cfg.root / d).glob("*.md"))
        if not f.name.startswith("_") and f.name.lower() != "readme.md"]  # 和读跟踪、原因卡时跳过的一样
    odd = []
    for f in files:
        try:
            enc = text_encoding(f)
        except (OSError, TextEncodingError):
            continue  # 读不出来的已经在上面列成问题
        if enc != "utf-8":
            odd.append(f"{f.relative_to(cfg.root)}（{'GBK' if enc == 'gb18030' else 'UTF-16'}）")
    if odd:
        print(f"提醒：{len(odd)} 个文件不是 UTF-8 编码，现在能读，但别的工具可能显示乱码：{'、'.join(odd)}。"
              "让 AI 把它们改存成 UTF-8；Windows 上别用 PowerShell 5.1 的 Set-Content 或 > 写这些文件。")


def cmd_check(args) -> int:
    from .reasons import load_cards
    from .rules import available_rules
    from .sources import available_sources

    cfg = _load_cfg()
    print(f"配置：没有问题（当前策略：{cfg.rules.get('strategy', '价值回归')}）")
    print(f"  规则步骤：{' → '.join(cfg.rules['pipeline'])}（已有规则：{', '.join(available_rules())}）")
    print(f"  数据源顺序：{' → '.join(cfg.settings['sources'])}（已有数据源：{', '.join(available_sources())}）")
    cards, problems = load_cards(cfg.root / "reasons")
    print(f"原因卡：{len(cards)} 张格式正确" + (f"，{len(problems)} 处问题：" if problems else ""))
    for p in problems:
        print(f"  - {p}")
    from .tracking import load_topics

    topics, tproblems = load_topics(cfg.root / "tracking")
    print(f"跟踪：{len(topics)} 份格式正确" + (f"，{len(tproblems)} 处问题：" if tproblems else ""))
    for p in tproblems:
        print(f"  - {p}")
    from .hub import locate, own_topics

    hub, hub_problem = locate(cfg)
    if hub_problem:
        tproblems = tproblems + [hub_problem]
        print(f"接入 Hub：{hub_problem}")
    elif hub:
        print(f"接入 Hub：{hub}。假设写在 Hub 的 hypothesis/，这里的 tracking/ 不再新开跟踪。")
        own = own_topics(topics)
        if own:
            print(f"  提醒：tracking/ 里有 {len(own)} 份你自己写的跟踪（{', '.join(t['id'] for t in own)}），不会自动搬到 Hub。要搬就让 AI 按 Hub 的假设模板重写。")
    from .decisions import load as load_decisions

    decisions, dproblems = load_decisions(cfg.config_dir / "decisions.yaml")
    counts = {k: sum(1 for v in decisions.values() if v == k) for k in ("研究中", "确认可买")}
    print(f"细筛状态：研究中 {counts['研究中']} 只，确认可买 {counts['确认可买']} 只" + (f"，{len(dproblems)} 处问题：" if dproblems else ""))
    for p in dproblems:
        print(f"  - {p}")
    problems = problems + tproblems + dproblems
    _encoding_hint(cfg)
    try:
        import akshare  # noqa: F401
    except ImportError:
        if "akshare" in cfg.settings["sources"]:
            print("提醒：没有安装 akshare，真实数据跑不了。重新运行一键安装（install.sh / install.ps1），或 pip install -r requirements.txt")
    return 1 if problems else 0


def cmd_backtest(args) -> int:
    from .backtest import run_backtest
    from .pipeline import build_universe
    from .sources import Cache, SourceChain
    from .symbols import normalize

    cfg = _load_cfg()
    chain = SourceChain(cfg.settings["sources"], Cache(cfg.data_dir / "cache", cfg.settings["cache_hours"]))
    if args.symbols:
        uni = [{"symbol": normalize(s).symbol, "name": ""} for s in args.symbols]
    else:
        uni = build_universe(cfg, chain, print)
    if args.limit:
        uni = uni[:args.limit]
    if not uni:
        print("股票池是空的：检查 config/settings.yaml 的 universe，或网络是否正常", file=sys.stderr)
        return 1
    print(f"回测 {len(uni)} 只股票，每只按规则回放近 {cfg.rules['grid']['replay_years']} 年。第一次要下载每只股票的行情，会比较慢。")
    s = run_backtest(cfg, uni, chain=chain)
    pct = lambda x: "—" if x is None else f"{x * 100:+.1f}%"  # noqa: E731
    print(f"完成，用时 {s['seconds']} 秒。")
    win = "—" if s["win_rate"] is None else f"{s['win_rate'] * 100:.0f}%"
    print(f"  {s['stocks']} 只里 {s['replayed']} 只能回放，{s['traded']} 只出现过买入信号，共 {s['campaigns']} 轮完整买卖，胜率 {win}。")
    print(f"  出现过信号的股票：按规则平均 {pct(s['avg_strategy_return'])}，同期一直持有平均 {pct(s['avg_buy_and_hold'])}，"
          f"{s['beat_buy_and_hold']}/{s['traded']} 只跑赢一直持有。")
    print(f"  每只的结果在 {s['path']}（Excel 能直接打开）。")
    print(f"  注意：股票池是今天的成分股，中途被剔除的公司不在里面，结果会偏好。交易成本按单边 {cfg.rules['grid'].get('cost_pct', 0)}% 扣了。这是一只一只的回放，不是组合回测。")
    return 0


def cmd_track(args) -> int:
    from .tracking import scan_for, watch_settings

    cfg = _load_cfg()
    path, todo, problems = scan_for(cfg)
    w = watch_settings(cfg.settings)
    print(f"每天检查（ai_watch）：{'开着，查' + '、'.join(w['states']) + '，找资料顺序 ' + ' → '.join(w['sources']) if w['enabled'] else '关着'}。")
    for p in problems:
        print(f"格式问题：{p}", file=sys.stderr)
    print(f"今天要扫描 {len(todo)} 份跟踪，清单写在 {path.relative_to(cfg.root)}。")
    if todo:
        print("对你的 AI 说：「打开 tracking/_scan.md 照做」。")
    return 1 if problems else 0


def cmd_probe(args) -> int:
    from .sources import Cache, SourceChain
    from .symbols import normalize

    cfg = _load_cfg()
    try:
        sym = normalize(args.symbol).symbol
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    chain = SourceChain(cfg.settings["sources"], None if args.no_cache else Cache(cfg.data_dir / "cache", cfg.settings["cache_hours"]))
    print(f"{sym}，数据源顺序：{' → '.join(cfg.settings['sources'])}")
    jobs = [("profile", (sym,)), ("valuation", (sym, "pb")), ("valuation", (sym, "pe_ttm")),
            ("price", (sym,)), ("financials", (sym,))]
    bad = 0
    for cap, a in jobs:
        label = cap + (f"({a[1]})" if len(a) > 1 else "")
        before = dict(chain.used)
        try:
            data = chain.get(cap, *a)
        except Exception as exc:
            bad += 1
            print(f"  ✗ {label}: {exc}")
            continue
        src = next((k for k, v in chain.used.items() if v != before.get(k, 0)), "?")
        if cap == "profile":
            print(f"  ✓ {label} [{src}]: {data}")
        elif cap == "financials":
            print(f"  ✓ {label} [{src}]: {len(data)} 个财年，{int(data['fiscal_year'].min())}~{int(data['fiscal_year'].max())}")
            print(data.tail(3).to_string(index=False))
        else:
            print(f"  ✓ {label} [{src}]: {len(data)} 行，{data['date'].iloc[0]:%Y-%m-%d} ~ {data['date'].iloc[-1]:%Y-%m-%d}，最新 {data.iloc[-1, 1]:.4g}")
    return 1 if bad else 0


def main(argv=None) -> int:
    if sys.stdout is None or sys.stderr is None:  # pythonw.exe（Windows 定时任务）没有窗口：输出记进 data/daily.out.log
        from pathlib import Path

        log = Path(__file__).resolve().parents[1] / "data" / "daily.out.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        fh = open(log, "a", encoding="utf-8")
        sys.stdout = sys.stdout or fh
        sys.stderr = sys.stderr or fh
    # Windows 旧控制台默认不是 UTF-8，打印中文出错时用替代字符，不让程序崩
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(prog="python -m avr", description="策略可视化：A/H 股价值回归")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("demo", help="没网时用虚构数据生成演示结果")
    p = sub.add_parser("run", help="用真实数据跑筛选和回放")
    p.add_argument("--sample", action="store_true", help="只跑 config/settings.yaml 里的典型公司")
    p.add_argument("--limit", type=int, help="只跑股票池前 N 只（试跑用）")
    p.add_argument("--symbols", nargs="*", help="只跑这几只，例如 --symbols 600519 00700")
    p = sub.add_parser("serve", help="打开看板网页")
    p.add_argument("--demo", action="store_true", help="看演示结果")
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.add_argument("--open", action="store_true", help="自动打开浏览器")
    sub.add_parser("check", help="检查配置、原因卡和跟踪")
    p = sub.add_parser("daily", help="每天更新：跑完整股票池并列出今天的跟踪")
    p.add_argument("--schedule", action="store_true", help="设成每个工作日自动跑")
    p.add_argument("--unschedule", action="store_true", help="取消自动跑")
    p.add_argument("--at", default="18:30", help="自动跑的时间，默认 18:30（A 股、港股都已收盘）")
    p = sub.add_parser("snapshot", help="装入随项目附带的数据快照（完整股票池的真实结果）")
    p.add_argument("--force", action="store_true", help="已有结果也换成快照")
    p.add_argument("--make", action="store_true", help="维护者用：把当前数据和结果打包成快照")
    sub.add_parser("track", help="列出今天该扫描的跟踪，写进 tracking/_scan.md")
    p = sub.add_parser("backtest", help="全股票池回测：每一只都按规则回放，结果写进 data/out/backtest.csv")
    p.add_argument("--limit", type=int, help="只回测股票池前 N 只（试跑用）")
    p.add_argument("--symbols", nargs="*", help="只回测这几只")
    p = sub.add_parser("probe", help="看某只股票能取到哪些数据")
    p.add_argument("symbol")
    p.add_argument("--no-cache", action="store_true", help="不用缓存，直接问数据源")
    args = parser.parse_args(argv)
    handlers = {"demo": cmd_demo, "run": cmd_run, "serve": cmd_serve, "check": cmd_check, "track": cmd_track, "probe": cmd_probe,
                "snapshot": cmd_snapshot, "daily": cmd_daily, "backtest": cmd_backtest}
    if args.cmd not in handlers:
        parser.print_help()
        return 0
    return handlers[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
