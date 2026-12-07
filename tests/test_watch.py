"""每天检查（settings.ai_watch）：确认可买的股票每天按跟踪假设找资料。"""
import datetime as dt

import pytest

from avr.config import ConfigError, load
from avr.tracking import WATCH_DEFAULT, parse_topic, watch_settings, write_scan_queue
from test_config_rules import write_cfg
from test_tracking import GOOD

ON = {"enabled": True, "states": ["确认可买"], "sources": ["wind", "search"]}
TODAY = dt.date(2026, 12, 3)   # GOOD 上次扫描 12-01、每周一次：按自己的 scan 今天不该扫


def test_default_is_off():
    assert watch_settings({}) == WATCH_DEFAULT and WATCH_DEFAULT["enabled"] is False


def test_off_keeps_old_behaviour(tmp_path):
    (tmp_path / "a.md").write_text(GOOD, encoding="utf-8")
    _, todo, _ = write_scan_queue(tmp_path, TODAY, watch_settings({}), {"600519.SH": "确认可买"})
    assert todo == []


def test_confirmed_stock_scanned_daily_with_source_order(tmp_path):
    (tmp_path / "a.md").write_text(GOOD, encoding="utf-8")
    path, todo, _ = write_scan_queue(tmp_path, TODAY, ON, {"600519.SH": "确认可买", "000333.SZ": "研究中"})
    text = path.read_text(encoding="utf-8")
    assert len(todo) == 1 and "wind → search" in text and "source" in text
    assert "还没写要点" not in text          # 研究中的美的不在查的范围里


def test_confirmed_without_tracking_listed_as_no_points(tmp_path):
    (tmp_path / "a.md").write_text(GOOD, encoding="utf-8")
    path, _, _ = write_scan_queue(tmp_path, TODAY, ON, {"601088.SH": "确认可买"}, {"601088.SH": "中国神华"})
    text = path.read_text(encoding="utf-8")
    assert "还没写要点" in text and "中国神华（601088.SH）" in text


def test_scanned_today_not_repeated(tmp_path):
    (tmp_path / "a.md").write_text(GOOD.replace("2026-12-01", "2026-12-03"), encoding="utf-8")
    _, todo, _ = write_scan_queue(tmp_path, TODAY, ON, {"600519.SH": "确认可买"})
    assert todo == []


def test_hub_mode_hands_over_to_daily_watch(tmp_path):
    (tmp_path / "a.md").write_text(GOOD, encoding="utf-8")
    path, todo, _ = write_scan_queue(tmp_path, TODAY, ON, {"600519.SH": "确认可买"}, hub=True)
    text = path.read_text(encoding="utf-8")
    assert todo == [] and "daily-watchlist-watchlist.md" in text and "600519.SH" in text


def test_evidence_source_field():
    t, _ = parse_topic(GOOD.replace("url: https://example.com", "url: https://example.com\n    source: wind"), "x.md")
    assert t["evidence"][0]["source"] == "wind"


@pytest.mark.parametrize("bad, word", [
    ("sources: [search, wind]", "最后一项"),
    ("states: [观察池]", "states"),
    ("enabled: yes please", "enabled"),
])
def test_bad_watch_settings(tmp_path, bad, word):
    key = bad.split(":")[0]
    old = {"sources": "sources: [search]", "states": "states: [确认可买]", "enabled": "enabled: false"}[key]
    with pytest.raises(ConfigError) as e:
        load(write_cfg(tmp_path, edit_settings=lambda s: s.replace("  " + old, "  " + bad, 1)))
    assert word in str(e.value)
