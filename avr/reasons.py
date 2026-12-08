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
# 下面五项是看板上的精简版，可选，但建议都写；写了就要守字数上限（check 会查）
summary: 一句话结论，60 字以内
points:                   # 市场在担心什么，最多 4 条，每条一个数字
  - label: 利润增速掉队    # 12 字以内
    value: 净利 +15%，营收 +59%   # 24 字以内
temporary: [偏暂时性的理由，每条 40 字以内，最多 3 条]
structural: [偏结构性的理由，同上]
wrong_if: [什么情况说明判断错了，同上]
---
正文：完整版，看板上默认收起。为什么便宜、为什么判断是暂时性/结构性、什么情况说明判断错了。
精简版里的每个数字都要在正文或出处里找得到。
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


LIMITS = {"summary": 60, "label": 12, "value": 24, "item": 40, "points": 4, "items": 3}


def brief_fields(meta: Dict[str, Any], filename: str) -> Tuple[Dict[str, Any], List[str]]:
    """原因卡的精简字段（都可选）：summary、points、temporary、structural、wrong_if。超字数算格式问题。"""
    errors: List[str] = []
    out: Dict[str, Any] = {"summary": "", "points": [], "temporary": [], "structural": [], "wrong_if": []}
    summary = str(meta.get("summary") or "").strip()
    if len(summary) > LIMITS["summary"]:
        errors.append(f"{filename}: summary 要在 {LIMITS['summary']} 字以内，现在 {len(summary)} 字")
    out["summary"] = summary
    pts = meta.get("points") or []
    if not isinstance(pts, list):
        errors.append(f"{filename}: points 要写成列表")
        pts = []
    if len(pts) > LIMITS["points"]:
        errors.append(f"{filename}: points 最多 {LIMITS['points']} 条")
    for i, p in enumerate(pts):
        if not isinstance(p, dict) or not p.get("label") or not p.get("value"):
            errors.append(f"{filename}: points[{i}] 要有 label 和 value")
            continue
        lab, val = str(p["label"]).strip(), str(p["value"]).strip()
        if len(lab) > LIMITS["label"]:
            errors.append(f"{filename}: points[{i}] 的 label 要在 {LIMITS['label']} 字以内")
        if len(val) > LIMITS["value"]:
            errors.append(f"{filename}: points[{i}] 的 value 要在 {LIMITS['value']} 字以内")
        out["points"].append({"label": lab, "value": val})
    for key in ("temporary", "structural", "wrong_if"):
        items = meta.get(key) or []
        if isinstance(items, str):
            items = [items]
        if not isinstance(items, list):
            errors.append(f"{filename}: {key} 要写成列表")
            continue
        if len(items) > LIMITS["items"]:
            errors.append(f"{filename}: {key} 最多 {LIMITS['items']} 条")
        for i, it in enumerate(items):
            t = str(it).strip()
            if len(t) > LIMITS["item"]:
                errors.append(f"{filename}: {key}[{i}] 要在 {LIMITS['item']} 字以内，现在 {len(t)} 字")
            if t:
                out[key].append(t)
    return out, errors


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
    brief, berrs = brief_fields(meta, filename)
    errors += berrs
    if errors:
        return None, errors
    return {
        "symbol": symbol, "verdict": verdict, "verdict_text": VERDICTS[verdict],
        "confidence": conf, "updated": updated.isoformat(), "sources": clean_sources, "body": body, **brief,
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
        "   看板默认只显示精简版：summary 一句话、points 最多 4 个数字、偏暂时/偏结构/判断错的信号各最多 3 条。精简版要写，字数有上限。",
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
