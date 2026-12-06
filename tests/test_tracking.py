"""跟踪文件的格式检查和扫描清单。"""
import datetime as dt
from pathlib import Path

from avr.tracking import due, load_topics, parse_topic, write_scan_queue

ROOT = Path(__file__).resolve().parents[1]

GOOD = """---
title: 测试跟踪
kind: stock
symbols: ["600519"]
scan: weekly
last_scanned: 2026-12-01
hypotheses:
  - id: H1
    text: 假设一
    verify: 看年报
    wrong_if: 年报变差
evidence:
  - date: 2026-12-02
    hypothesis: H1
    direction: support
    title: 年报
    url: https://example.com
---
正文
"""


def test_parse_good_topic():
    t, errs = parse_topic(GOOD, "x.md")
    assert errs == []
    assert t["symbols"] == ["600519.SH"]
    assert t["hypotheses"][0]["status"] == "open"
    assert t["evidence"][0]["direction"] == "support"


def test_parse_reports_problems_in_chinese():
    bad = GOOD.replace("direction: support", "direction: up").replace("hypothesis: H1", "hypothesis: H9")
    t, errs = parse_topic(bad, "x.md")
    assert t is None
    assert any("direction" in e for e in errs) and any("H9" in e for e in errs)


def test_due_by_scan_frequency():
    t, _ = parse_topic(GOOD, "x.md")
    assert not due(t, dt.date(2026, 12, 5))
    assert due(t, dt.date(2026, 12, 8))
    t["status"] = "paused"
    assert not due(t, dt.date(2026, 12, 30))


def test_scan_queue_lists_due_topics(tmp_path):
    (tmp_path / "a.md").write_text(GOOD, encoding="utf-8")
    path, todo, problems = write_scan_queue(tmp_path, dt.date(2026, 12, 10))
    assert problems == [] and len(todo) == 1
    assert "假设一" in path.read_text(encoding="utf-8")


def test_shipped_examples_are_valid():
    topics, problems = load_topics(ROOT / "tracking")
    examples = [t for t in topics if t["id"].startswith("example")]
    assert examples and all(t["example"] and t["scan"] == "off" for t in examples)
    assert not [p for p in problems if p.startswith("example")]
