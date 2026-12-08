"""Tushare 数据源（用手写的小样本，不放真实下载的数据）和 daily 命令。"""
import datetime as dt
import json
import zipfile

import pandas as pd
import pytest

from avr import daily, snapshot
from avr.sources.base import NoData, clean
from avr.sources.tushare_source import Source, parse_daily_basic, parse_qfq, to_frame


def _payload(fields, items, code=0, msg=""):
    return {"code": code, "msg": msg, "data": {"fields": fields, "items": items}}


def test_daily_basic_loss_pe_becomes_negative():
    df = to_frame(_payload(["trade_date", "pe_ttm"], [["20261204", None], ["20261203", 8.5]]))
    out = clean("valuation", parse_daily_basic(df, "pe_ttm"), "tushare")
    assert out["date"].dt.strftime("%Y-%m-%d").tolist() == ["2026-12-03", "2026-12-04"]
    assert out["value"].tolist() == [8.5, -1.0]  # 亏损的 PE 记成负数，看板显示「当前亏损」


def test_qfq_uses_latest_factor():
    daily_ = to_frame(_payload(["trade_date", "open", "high", "low", "close"],
                               [["20261204", 10, 11, 9, 10], ["20261203", 20, 22, 18, 20]]))
    adj = to_frame(_payload(["trade_date", "adj_factor"], [["20261204", 2.0], ["20261203", 1.0]]))
    out = parse_qfq(daily_, adj)
    assert out["close"].tolist() == [10.0, 10.0]  # 除权前 20 元 × 1/2 = 10 元


def test_error_and_no_token():
    with pytest.raises(NoData):
        to_frame(_payload([], [], code=40203, msg="抱歉，您没有接口访问权限"))
    with pytest.raises(NoData):
        Source(token="").valuation("600036.SH", "pb")
    with pytest.raises(NoData):
        Source(token="x").valuation("00700.HK", "pb")  # 港股交给下一个数据源


def _write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")


def test_snapshot_never_packs_paid_data(cfg):
    d = cfg.data_dir
    run = {"mode": "live", "scope": "universe", "as_of": "2026-12-06", "universe_size": 1, "finalists": []}
    _write(d / "out" / "run.json", dict(run, sources_used={"tushare": 3, "akshare": 2}))
    with pytest.raises(RuntimeError, match="tushare"):
        snapshot.make(cfg)
    _write(d / "out" / "run.json", dict(run, sources_used={"akshare": 2}))
    _write(d / "cache" / "price" / "akshare__A.json", {})
    _write(d / "cache" / "price" / "tushare__A.json", {})  # 以前用过 Tushare 留下的缓存
    snapshot.make(cfg)
    names = zipfile.ZipFile(snapshot.snapshot_path(cfg)).namelist()
    assert "cache/price/akshare__A.json" in names and not any("tushare" in n for n in names)


def test_run_daily_logs_one_line(cfg, monkeypatch):
    def fake_run(c):
        _write(c.data_dir / "out" / "run.json", {"universe_size": 350, "finalists": ["A"], "sources_used": {"akshare": 1}})
    monkeypatch.setattr("avr.pipeline.run", fake_run)
    (cfg.root / "tracking").mkdir()
    assert daily.run_daily(cfg) == 0
    monkeypatch.setattr("avr.pipeline.run", lambda c: (_ for _ in ()).throw(RuntimeError("断网")))
    assert daily.run_daily(cfg) == 1
    lines = daily.log_path(cfg).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and "350 只 → 1 只通过" in lines[0] and "断网" in lines[1]


def test_schedule_texts(cfg):
    plist = daily.launchd_plist(cfg, "18:30")
    assert "<key>Hour</key><integer>18</integer>" in plist and plist.count("<key>Weekday</key>") == 5
    assert daily.cron_line(cfg, "7:05").startswith("5 7 * * 1-5 ") and daily.CRON_MARK in daily.cron_line(cfg, "7:05")
    xml = daily.windows_task_xml(cfg, "18:30", today=dt.date(2026, 12, 7))
    assert "<StartBoundary>2026-12-07T18:30:00</StartBoundary>" in xml and xml.count("day/>") == 5
    with pytest.raises(ValueError):
        daily.cron_line(cfg, "25:00")


def test_schedule_warns_when_token_not_in_env_file(cfg):
    cfg.settings["sources"] = ["csv", "tushare", "akshare"]
    assert "TUSHARE_TOKEN" in daily.token_warning(cfg)
    (cfg.root / ".env").write_text("TUSHARE_TOKEN=abc\n", encoding="utf-8")
    assert daily.token_warning(cfg) == ""
    cfg.settings["sources"] = ["csv", "akshare"]
    assert daily.token_warning(cfg) == ""


@pytest.mark.parametrize("data", [
    "TUSHARE_TOKEN=abc\n".encode("utf-8"),
    "\ufeffTUSHARE_TOKEN=abc\r\n".encode("utf-8"),          # 记事本带 BOM
    "TUSHARE_TOKEN=abc\r\n".encode("utf-16"),                # PowerShell 的 > 存出来的
    b'export TUSHARE_TOKEN="abc"\n',
])
def test_env_file_encodings(tmp_path, data):
    from avr.sources.tushare_source import env_file_value

    p = tmp_path / ".env"
    p.write_bytes(data)
    assert env_file_value(p, "TUSHARE_TOKEN") == "abc"
    assert env_file_value(tmp_path / "missing", "TUSHARE_TOKEN") == ""
