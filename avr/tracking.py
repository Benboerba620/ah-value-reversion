"""跟踪：你自己的研究假设，放在 tracking/<名字>.md。原因卡是 AI 的初步扫描，跟踪是之后的持续研究。

一个文件跟踪一只股票或一个主题。你写下假设，每条假设写清怎么验证、什么情况说明想错了；
你或你的 AI 找到新证据就记进 evidence，看板按时间画出来。文件改完刷新看板就能看到，不用重跑。

格式（文件开头的 --- 之间是字段，后面是正文，写你的想法和下一步要查什么）：

---
title: 美的：海外自有品牌能不能撑起估值
kind: stock                 # stock 跟踪一只股票 / theme 跟踪一个主题（可以关联多只股票）
symbols: ["000333"]         # 关联的股票，看板的个股页会显示这份跟踪
status: active              # active 跟踪中 / paused 暂停 / closed 结束
scan: weekly                # daily / weekly / off：多久让 AI 扫描一次新证据
last_scanned: 2026-12-06    # AI 上次扫描的日期（AI 扫描完更新）
hypotheses:
  - id: H1
    short: 海外自有品牌占比   # 可选：卡片上的短名，12 字以内
    text: 海外自有品牌收入占比继续提高
    verify: 年报、中报里海外自有品牌收入的占比
    wrong_if: 连续两个报告期占比下降
    status: open            # open 待验证 / holding 目前成立 / confirmed 已证实 / broken 被证伪
evidence:
  - date: 2026-10-30
    hypothesis: H1
    direction: support      # support 支持 / against 反对 / neutral 中性
    title: 公司三季报
    url: https://example.com/report
    note: 一句话写这条证据说明了什么
    by: ai                  # ai 或 me
    source: search          # 可选：从哪个来源找到的（每天检查时写，比如 search 上网搜、wind、自己的研报库）
next:                       # 可选：后续建议，最多 5 条，每条 50 字以内，看板上单独一张卡
  - 等年报出来核对海外自有品牌占比
---
正文：笔记，看板上默认收起
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from . import TextEncodingError, load_yaml, read_user_text
from .reasons import _FRONT, _to_date
from .symbols import normalize

KINDS = {"stock", "theme"}
STATUSES = {"active", "paused", "closed"}
SCANS = {"daily": 1, "weekly": 7, "off": None}
H_STATUSES = {"open": "待验证", "holding": "目前成立", "confirmed": "已证实", "broken": "被证伪"}
DIRECTIONS = {"support": "支持", "against": "反对", "neutral": "中性"}
QUEUE = "_scan.md"


def parse_topic(text: str, filename: str = "") -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """解析一份跟踪。返回 (跟踪, 问题列表)；有问题时跟踪为 None。"""
    m = _FRONT.match(text.lstrip("\ufeff").replace("\r\n", "\n"))
    if not m:
        return None, [f"{filename}: 开头要有 --- 包起来的字段区"]
    try:
        meta = load_yaml(m.group(1)) or {}
    except yaml.YAMLError as exc:
        return None, [f"{filename}: 字段区格式错误：{exc}"]
    if not isinstance(meta, dict):
        return None, [f"{filename}: 字段区格式错误"]
    errors: List[str] = []
    title = str(meta.get("title") or "").strip()
    if not title:
        errors.append(f"{filename}: 缺 title（标题）")
    kind = str(meta.get("kind") or "stock")
    if kind not in KINDS:
        errors.append(f"{filename}: kind 只能是 {sorted(KINDS)}，现在是 {kind!r}")
    symbols = []
    for raw in meta.get("symbols") or []:
        try:
            symbols.append(normalize(str(raw)).symbol)
        except ValueError as exc:
            errors.append(f"{filename}: symbols 里的 {raw!r} 不对：{exc}")
    status = str(meta.get("status") or "active")
    if status not in STATUSES:
        errors.append(f"{filename}: status 只能是 {sorted(STATUSES)}，现在是 {status!r}")
    scan = str(meta.get("scan") or "off")
    if scan not in SCANS:
        errors.append(f"{filename}: scan 只能是 {sorted(SCANS)}，现在是 {scan!r}")
    last = meta.get("last_scanned")
    last_scanned = _to_date(last) if last not in (None, "") else None
    if last not in (None, "") and last_scanned is None:
        errors.append(f"{filename}: last_scanned 要写成 2026-12-06 这样的日期")

    hyps, ids = [], set()
    for i, h in enumerate(meta.get("hypotheses") or [], 1):
        if not isinstance(h, dict):
            errors.append(f"{filename}: 第 {i} 条假设格式不对")
            continue
        hid = str(h.get("id") or f"H{i}")
        if hid in ids:
            errors.append(f"{filename}: 假设编号 {hid} 重复")
        ids.add(hid)
        hs = str(h.get("status") or "open")
        if hs not in H_STATUSES:
            errors.append(f"{filename}: 假设 {hid} 的 status 只能是 {sorted(H_STATUSES)}")
        if not str(h.get("text") or "").strip():
            errors.append(f"{filename}: 假设 {hid} 缺 text（假设内容）")
        short = str(h.get("short") or "").strip()
        if len(short) > 12:
            errors.append(f"{filename}: 假设 {hid} 的 short 要在 12 字以内")
        hyps.append({"id": hid, "short": short, "text": str(h.get("text") or ""), "verify": str(h.get("verify") or ""),
                     "wrong_if": str(h.get("wrong_if") or ""), "status": hs, "status_text": H_STATUSES.get(hs, hs)})

    evidence = []
    for i, e in enumerate(meta.get("evidence") or [], 1):
        if not isinstance(e, dict):
            errors.append(f"{filename}: 第 {i} 条证据格式不对")
            continue
        d = _to_date(e.get("date"))
        if d is None:
            errors.append(f"{filename}: 第 {i} 条证据缺日期（date: 2026-12-06）")
        direction = str(e.get("direction") or "neutral")
        if direction not in DIRECTIONS:
            errors.append(f"{filename}: 第 {i} 条证据的 direction 只能是 {sorted(DIRECTIONS)}")
        hid = str(e.get("hypothesis") or "")
        if hid and hid not in ids:
            errors.append(f"{filename}: 第 {i} 条证据对应的假设 {hid} 不存在")
        if not str(e.get("title") or "").strip():
            errors.append(f"{filename}: 第 {i} 条证据缺 title（出处标题）")
        evidence.append({"date": d.isoformat() if d else None, "hypothesis": hid, "direction": direction,
                         "title": str(e.get("title") or ""), "url": str(e.get("url") or ""),
                         "note": str(e.get("note") or ""), "by": str(e.get("by") or ""),
                         "source": str(e.get("source") or "")})
    nxt = meta.get("next") or []
    if isinstance(nxt, str):
        nxt = [nxt]
    if not isinstance(nxt, list):
        errors.append(f"{filename}: next 要写成列表")
        nxt = []
    if len(nxt) > 5:
        errors.append(f"{filename}: next 最多 5 条")
    for i, n in enumerate(nxt):
        if len(str(n)) > 50:
            errors.append(f"{filename}: next[{i}] 要在 50 字以内")
    if errors:
        return None, errors
    evidence.sort(key=lambda e: e["date"] or "")
    return {"id": Path(filename).stem, "title": title, "kind": kind, "symbols": symbols, "status": status,
            "scan": scan, "last_scanned": last_scanned.isoformat() if last_scanned else None,
            "example": bool(meta.get("example")), "hypotheses": hyps, "evidence": evidence, "next": [str(n).strip() for n in nxt if str(n).strip()],
            "body": m.group(2).strip()}, []


def load_topics(folder: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    """读 tracking/ 下所有跟踪（下划线开头的文件和 README.md 跳过）。"""
    topics, problems = [], []
    folder = Path(folder)
    if not folder.exists():
        return topics, problems
    for f in sorted(folder.glob("*.md")):
        if f.name.startswith("_") or f.name.lower() == "readme.md":
            continue
        try:  # 一份读不出来只记一条问题，不连累其他跟踪
            text = read_user_text(f)
        except TextEncodingError as exc:
            problems.append(str(exc))
            continue
        except OSError as exc:
            problems.append(f"{f.name}: 读不了：{exc}")
            continue
        t, errs = parse_topic(text, f.name)
        problems += errs
        if t:
            topics.append(t)
    return topics, problems


def scan_for(cfg, today: Optional[dt.date] = None) -> Tuple[Path, List[Dict[str, Any]], List[str]]:
    """track 命令和 daily 用的入口：读设置、细筛状态、股票名，写 tracking/_scan.md。"""
    import json

    from .decisions import load as load_decisions
    from .hub import locate

    decisions, dproblems = load_decisions(cfg.config_dir / "decisions.yaml")
    names: Dict[str, str] = {}
    run_json = cfg.data_dir / "out" / "run.json"
    if run_json.exists():
        try:
            names = {s["symbol"]: s.get("name") or s["symbol"] for s in json.loads(run_json.read_text(encoding="utf-8")).get("stocks", [])}
        except (ValueError, KeyError):
            names = {}
    hub, _ = locate(cfg)
    path, todo, problems = write_scan_queue(cfg.root / "tracking", today, watch_settings(cfg.settings),
                                            decisions, names, hub=bool(hub))
    return path, todo, problems + dproblems


def due(topic: Dict[str, Any], today: dt.date) -> bool:
    """这份跟踪今天该不该扫描。"""
    days = SCANS.get(topic["scan"])
    if topic["status"] != "active" or days is None:
        return False
    if not topic["last_scanned"]:
        return True
    return (today - dt.date.fromisoformat(topic["last_scanned"])).days >= days


# 每天检查（settings.yaml 的 ai_watch 段，默认关）：AI 每天按「确认可买」股票的跟踪假设找新资料，
# 资料按 sources 的顺序找，search（上网搜）放最后兜底。开之前要用户确认，因为每天都耗 AI 用量。
WATCH_DEFAULT = {"enabled": False, "states": ["确认可买"], "sources": ["search"]}


def watch_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    """settings.yaml 的 ai_watch 段，没写的项用默认值。"""
    w = dict(WATCH_DEFAULT)
    w.update((settings or {}).get("ai_watch") or {})
    return w


def write_scan_queue(folder: Path, today: Optional[dt.date] = None, watch: Optional[Dict[str, Any]] = None,
                     decisions: Optional[Dict[str, str]] = None, names: Optional[Dict[str, str]] = None,
                     hub: bool = False) -> Tuple[Path, List[Dict[str, Any]], List[str]]:
    """把今天该扫描的跟踪写进 tracking/_scan.md，给 AI 照着做。

    watch 开着时，状态在 watch["states"] 里的股票，它的个股跟踪每天都扫（不管文件里的 scan 写什么）；
    这些股票还没有跟踪的，列在「还没写要点」。接入 Hub 时不扫这里的跟踪，改成提醒把这些股票交给 Hub 的 daily-watch。
    """
    today = today or dt.date.today()
    topics, problems = load_topics(folder)
    watch = watch or dict(WATCH_DEFAULT)
    names = names or {}
    watched = sorted(s for s, st in (decisions or {}).items() if st in watch["states"]) if watch["enabled"] else []

    def watched_topic(t: Dict[str, Any]) -> bool:
        return (t["kind"] == "stock" and t["status"] == "active" and any(s in watched for s in t["symbols"])
                and t["last_scanned"] != today.isoformat())

    todo = [] if hub else [t for t in topics if due(t, today) or watched_topic(t)]
    covered = {s for t in topics if t["kind"] == "stock" and t["status"] == "active" for s in t["symbols"]}
    no_points = [s for s in watched if s not in covered]
    label = lambda s: f"{names.get(s, s)}（{s}）"
    lines = [f"# 今天要扫描的跟踪（{today.isoformat()} 生成，{len(todo)} 份）", ""]
    if watch["enabled"]:
        lines += [f"每天检查已开：状态是 {'、'.join(watch['states'])} 的股票每天查一次，现在 {len(watched)} 只。",
                  f"找资料的顺序：{' → '.join(watch['sources'])}。前面的来源找到了就不用往后找；search 是上网搜，放最后兜底。", ""]
        if hub:
            lines += ["接入了 Hub：这些股票的每天检查交给 Hub 的 daily-watch，本项目不再自己查。",
                      "确认下面每只都在 Hub 的 config/daily-watchlist-watchlist.md 里，不在的按那个文件的格式加进去（加之前告诉用户）：", ""]
            lines += [f"- {label(s)}" for s in watched] + [""]
    lines += [
             "给 AI 的做法（详见 AGENTS.md「跟踪」）：", "",
             "1. 逐份打开下面的文件，按每条假设的「怎么验证」找上次扫描之后的新公告、财报、新闻、行业数据"
             + ("（按上面「找资料的顺序」）。" if watch["enabled"] else "（上网查）。"),
             "2. 找到相关的，就在该文件的 evidence 里加一条：日期、对应假设、支持/反对/中性、标题、链接、一句话说明，by 写 ai。",
             "   没有出处的不写；没找到新东西就不加。",
             "3. 某条证据碰到了「什么情况说明想错了」，在给用户的汇报里单独指出，不要自己改假设的 status，由用户决定。",
             "4. 每份扫完把 last_scanned 改成今天。全部做完跑 python -m avr check。", ""]
    if watch["enabled"]:
        lines.insert(len(lines) - 1, "5. 每天检查的证据多写一项 source：这条是从哪个来源找到的（按上面的顺序）。")
    if no_points and not hub:
        lines += ["## 还没写要点", "",
                  "下面这些股票要每天检查，但还没有跟踪，不知道要盯哪几条。下次和用户对话时先和他定下 2~4 条要点，"
                  "按 AGENTS.md「跟踪」写成假设。定之前，只查原因卡（reasons/<代码>.md）里写的原因有没有新消息，有就在回复里告诉用户。", ""]
        lines += [f"- {label(s)}" for s in no_points] + [""]
    for t in todo:
        lines.append(f"## {t['title']}（tracking/{t['id']}.md）")
        lines.append(f"- 关联股票：{'、'.join(t['symbols']) or '无'}；上次扫描：{t['last_scanned'] or '从没扫过'}")
        for h in t["hypotheses"]:
            if h["status"] in ("open", "holding"):
                lines.append(f"- {h['id']}（{h['status_text']}）{h['text']}")
                if h["verify"]:
                    lines.append(f"  - 怎么验证：{h['verify']}")
                if h["wrong_if"]:
                    lines.append(f"  - 什么情况说明想错了：{h['wrong_if']}")
        lines.append("")
    if not todo:
        lines.append("今天没有需要扫描的跟踪。")
    path = Path(folder) / QUEUE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, todo, problems
