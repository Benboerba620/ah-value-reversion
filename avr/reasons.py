"""AI 原因卡：reasons/<代码>.md，由你的 AI 代理上网查完后按格式写好，看板读取显示。

卡片格式（文件开头的 --- 之间是固定字段，后面是正文）：

---
symbol: 600519.SH
verdict: temporary        # temporary 暂时性 / structural 结构性 / unclear 看不清
confidence: medium        # low / medium / high
updated: 2026-12-06       # 写卡的日期
sources:                  # 至少一条，每条要有标题、链接、发布日期
  - title: 公司三季报
    url: https://example.com/report
    date: 2026-10-30
---
正文：为什么便宜（市场在担心什么）、为什么判断是暂时性/结构性、什么情况说明判断错了。
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from . import TextEncodingError, load_yaml, read_user_text
from .symbols import normalize

VERDICTS = {"temporary": "暂时性", "structural": "结构性", "unclear": "看不清"}
CONFIDENCE = {"low", "medium", "high"}
STALE_DAYS = 90
_FRONT = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.S)


def _to_date(v: Any) -> Optional[dt.date]:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    try:
        return dt.date.fromisoformat(str(v).strip())
    except ValueError:
        return None


def parse_card(text: str, filename: str = "", today: Optional[dt.date] = None) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """解析一张卡。返回 (卡片, 问题列表)；有问题时卡片为 None。today 用来判断卡片是否过期。"""
    errors: List[str] = []
    m = _FRONT.match(text.lstrip("\ufeff").replace("\r\n", "\n"))
    if not m:
        return None, [f"{filename}: 开头要有 --- 包起来的字段区"]
    try:
        meta = load_yaml(m.group(1)) or {}
    except yaml.YAMLError as exc:
        return None, [f"{filename}: 字段区格式错误：{exc}"]
    if not isinstance(meta, dict):
        return None, [f"{filename}: 字段区格式错误"]
    body = m.group(2).strip()
    try:
        symbol = normalize(str(meta.get("symbol", ""))).symbol
    except ValueError as exc:
        errors.append(f"{filename}: symbol {exc}")
        symbol = ""
    verdict = meta.get("verdict")
    if verdict not in VERDICTS:
        errors.append(f"{filename}: verdict 只能是 {list(VERDICTS)}，现在是 {verdict!r}")
    conf = meta.get("confidence", "medium")
    if conf not in CONFIDENCE:
        errors.append(f"{filename}: confidence 只能是 {sorted(CONFIDENCE)}")
    updated = _to_date(meta.get("updated"))
    if updated is None:
        errors.append(f"{filename}: updated 要写日期，例如 2026-12-06")
    sources = meta.get("sources")
    clean_sources = []
    if not isinstance(sources, list) or not sources:
        errors.append(f"{filename}: sources 至少要有一条出处")
    else:
        for i, s in enumerate(sources):
            if not isinstance(s, dict):
                errors.append(f"{filename}: sources[{i}] 格式不对")
                continue
            url = str(s.get("url", ""))
            d = _to_date(s.get("date"))
            if not s.get("title"):
                errors.append(f"{filename}: sources[{i}] 缺标题 title")
            if not re.match(r"^https?://", url):
                errors.append(f"{filename}: sources[{i}] 的 url 要以 http:// 或 https:// 开头")
            if d is None:
                errors.append(f"{filename}: sources[{i}] 缺发布日期 date")
            clean_sources.append({"title": str(s.get("title", "")), "url": url,
                                  "date": d.isoformat() if d else ""})
    if not body:
        errors.append(f"{filename}: 正文是空的")
    if errors:
        return None, errors
    return {
        "symbol": symbol, "verdict": verdict, "verdict_text": VERDICTS[verdict],
        "confidence": conf, "updated": updated.isoformat(), "sources": clean_sources, "body": body,
        "stale": ((today or dt.date.today()) - updated).days > STALE_DAYS,
    }, []


def load_cards(folder: Path, today: Optional[dt.date] = None) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    cards: Dict[str, Dict[str, Any]] = {}
    problems: List[str] = []
    if not folder.exists():
        return cards, problems
    for path in sorted(folder.glob("*.md")):
        if path.name.startswith("_") or path.name.upper() == "README.MD":
            continue
        try:  # 一张读不出来只记一条问题，不连累其他原因卡
            text = read_user_text(path)
        except TextEncodingError as exc:
            problems.append(str(exc))
            continue
        except OSError as exc:
            problems.append(f"{path.name}: 读不了：{exc}")
            continue
        card, errs = parse_card(text, path.name, today)
        if errs:
            problems.extend(errs)
        elif card:
            cards[card["symbol"]] = card
    return cards, problems


def write_queue(folder: Path, items: List[Dict[str, Any]]) -> Path:
    """把需要 AI 查原因的股票写进 reasons/_queue.md，附上给 AI 的做法说明。"""
    folder.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 待查原因的股票",
        "",
        f"生成时间：{dt.datetime.now():%Y-%m-%d %H:%M}。由 `python -m avr run` 自动生成，不要手改。",
        "",
        "## 给 AI 的做法",
        "",
        "对下面每只股票：",
        "1. 上网搜索最近一年的公告、财报、新闻，弄清市场为什么给它这么低的估值。",
        "2. 判断这个原因是暂时性的（周期低点、一次性损失、情绪或流动性）还是结构性的（行业萎缩、竞争恶化、治理或会计问题），拿不准就写 unclear。",
        "3. 按 avr/reasons.py 开头的格式写 reasons/<代码>.md。每条依据都要有标题、链接和发布日期；找不到出处的说法不要写。",
        "4. 写完跑 `python -m avr check`，格式有问题会列出来。",
        "",
        "## 名单",
        "",
        "| 代码 | 名称 | 估值分位 | 现状 |",
        "|---|---|---|---|",
    ]
    for it in items:
        pct = it.get("percentile")
        lines.append(f"| {it['symbol']} | {it.get('name', '')} | {pct:.1f}% |  {it['status']} |" if pct is not None
                     else f"| {it['symbol']} | {it.get('name', '')} | — | {it['status']} |")
    if not items:
        lines.append("| — | 没有需要查的股票 | — | — |")
    path = folder / "_queue.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
