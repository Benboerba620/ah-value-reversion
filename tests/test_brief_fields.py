"""原因卡的精简字段和跟踪的 short / next：可选，写了要守字数上限；旧格式照样能读。"""
from avr.reasons import parse_card
from avr.tracking import parse_topic

BASE = """---
symbol: 600519.SH
verdict: unclear
confidence: medium
updated: 2026-12-06
sources:
  - title: 三季报
    url: https://example.com/a
    date: 2026-10-30
{extra}---
正文
"""


def test_old_card_has_empty_brief():
    card, errs = parse_card(BASE.format(extra=""), "a.md")
    assert errs == []
    assert card["summary"] == "" and card["points"] == [] and card["temporary"] == []


def test_brief_fields_parsed():
    extra = ("summary: 一句话\npoints:\n  - label: 利润\n    value: -30%\n"
             "temporary: [理由一]\nstructural: 理由二\nwrong_if: [信号]\n")
    card, errs = parse_card(BASE.format(extra=extra), "a.md")
    assert errs == []
    assert card["points"] == [{"label": "利润", "value": "-30%"}]
    assert card["structural"] == ["理由二"] and card["wrong_if"] == ["信号"]


def test_brief_limits_enforced():
    extra = "summary: " + "长" * 61 + "\ntemporary: [a, b, c, d]\npoints:\n  - label: x\n"
    card, errs = parse_card(BASE.format(extra=extra), "a.md")
    assert card is None
    text = "\n".join(errs)
    assert "summary" in text and "temporary 最多" in text and "points[0]" in text


TOPIC = """---
title: 测试
symbols: ["600519"]
hypotheses:
  - id: H1
    {short}text: 假设一
evidence: []
{next}---
笔记
"""


def test_topic_short_and_next():
    t, errs = parse_topic(TOPIC.format(short="short: 短名\n    ", next="next: [查年报]\n"), "t.md")
    assert errs == []
    assert t["hypotheses"][0]["short"] == "短名" and t["next"] == ["查年报"]


def test_topic_old_format_and_limits():
    t, errs = parse_topic(TOPIC.format(short="", next=""), "t.md")
    assert errs == [] and t["hypotheses"][0]["short"] == "" and t["next"] == []
    t, errs = parse_topic(TOPIC.format(short="short: " + "长" * 13 + "\n    ", next="next: [" + ",".join("x" * 6) + "]\n"), "t.md")
    assert t is None and any("short" in e for e in errs) and any("next 最多" in e for e in errs)
