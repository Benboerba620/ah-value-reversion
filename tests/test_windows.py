"""Windows 和新手常碰到的情况：文件不是 UTF-8、定时任务的设置、重复打开看板。

CI 在 Windows 上也跑这些测试，所以「两个看板抢同一个端口」这类只在 Windows 上出现的问题在这里能真测到。
"""
import datetime as dt
import shutil
import threading
from pathlib import Path

import pytest

from avr import TextEncodingError, __version__, daily, read_user_text, text_encoding
from avr.config import CONFIG_DIR, ConfigError, load
from avr.decisions import load as load_decisions
from avr.reasons import load_cards
from avr.server import _port_busy, make_server, running_dashboard
from avr.tracking import load_topics

TEXT = "研究中: [000333]\n"
TOPIC = """---
title: 美的：海外自有品牌
kind: stock
symbols: [000333]
hypotheses:
  - id: H1
    text: 海外自有品牌占比提高
    verify: 年报
    wrong_if: 连续两期下降
---
正文
"""


def _write(path: Path, text: str, how: str) -> Path:
    data = {
        "utf8": text.encode("utf-8"),
        "bom": "\ufeff".encode("utf-8") + text.encode("utf-8"),             # PowerShell 5.1 Set-Content -Encoding UTF8
        "utf16": text.replace("\n", "\r\n").encode("utf-16"),              # PowerShell 5.1 的 > 和 Out-File
        "gbk": text.encode("gbk"),                                         # PowerShell 5.1 Set-Content 默认、旧记事本
        "junk": b"\x80\x81\xff" * 20,
    }[how]
    path.write_bytes(data)
    return path


@pytest.mark.parametrize("how,enc", [("utf8", "utf-8"), ("bom", "utf-8"), ("utf16", "utf-16"), ("gbk", "gb18030")])
def test_read_user_text_common_windows_encodings(tmp_path, how, enc):
    p = _write(tmp_path / "decisions.yaml", TEXT, how)
    assert text_encoding(p) == enc
    assert read_user_text(p).replace("\r\n", "\n") == TEXT


def test_unreadable_file_names_itself(tmp_path):
    p = _write(tmp_path / "x.md", "", "junk")
    with pytest.raises(TextEncodingError, match="x.md 不是 UTF-8"):
        read_user_text(p)


@pytest.mark.parametrize("how", ["gbk", "utf16", "bom"])
def test_config_and_decisions_in_windows_encodings(tmp_path, how):
    cdir = tmp_path / "config"
    shutil.copytree(CONFIG_DIR, cdir)
    for name in ("rules.yaml", "settings.yaml"):
        text = (cdir / name).read_text(encoding="utf-8").replace("−", "-")  # GBK 里没有数学减号
        _write(cdir / name, text, how)
    cfg = load(config_dir=cdir)
    assert cfg.rules["pipeline"]
    decisions, problems = load_decisions(_write(cdir / "decisions.yaml", TEXT, how))
    assert decisions == {"000333.SZ": "研究中"} and problems == []


def test_config_unreadable_is_a_config_error(tmp_path):
    cdir = tmp_path / "config"
    shutil.copytree(CONFIG_DIR, cdir)
    _write(cdir / "rules.yaml", "", "junk")
    with pytest.raises(ConfigError, match="rules.yaml 不是 UTF-8"):
        load(config_dir=cdir)


def test_one_bad_tracking_file_does_not_hide_the_others(tmp_path):
    _write(tmp_path / "a.md", TOPIC, "gbk")
    _write(tmp_path / "b.md", TOPIC.replace("美的", "格力"), "utf16")
    _write(tmp_path / "c.md", "", "junk")
    topics, problems = load_topics(tmp_path)
    assert sorted(t["id"] for t in topics) == ["a", "b"]
    assert len(problems) == 1 and "c.md 不是 UTF-8" in problems[0]


def test_one_bad_reason_card_does_not_hide_the_others(tmp_path):
    _write(tmp_path / "bad.md", "", "junk")
    cards, problems = load_cards(tmp_path)
    assert cards == {} and problems == ["bad.md 不是 UTF-8 编码，读不出来。用记事本打开它，「另存为」时编码选 UTF-8。"]


def test_windows_task_runs_on_battery_catches_up_and_sets_folder(cfg):
    cfg.root = cfg.root / "R&D 研究"
    xml = daily.windows_task_xml(cfg, "18:30", today=dt.date(2026, 12, 7))
    assert "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>" in xml
    assert "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>" in xml
    assert "<StartWhenAvailable>true</StartWhenAvailable>" in xml
    assert f"<WorkingDirectory>{str(cfg.root).replace('&', '&amp;')}</WorkingDirectory>" in xml
    assert "<Arguments>-X utf8 -m avr daily</Arguments>" in xml
    assert "<StartBoundary>2026-12-07T18:30:00</StartBoundary>" in xml


def test_windows_task_uses_project_pythonw(cfg):
    exe = cfg.root / ".venv" / "Scripts" / "pythonw.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    assert daily.windows_action(cfg) == (str(exe), "-X utf8 -m avr daily")


@pytest.fixture
def running(cfg):
    httpd = make_server(cfg, "127.0.0.1", 0, demo=True)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield cfg, httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


def test_second_dashboard_on_same_port_is_refused(running):
    # Windows 上 Python 自带网页服务默认允许两个程序占同一个端口；关掉以后第二个必须报错
    cfg, port = running
    with pytest.raises(OSError):
        make_server(cfg, "127.0.0.1", port, demo=True)


def test_reopening_same_dashboard_just_points_to_it(running, capsys):
    cfg, port = running
    info = running_dashboard("127.0.0.1", port)
    assert info == {"app": "visual-stock", "version": __version__, "root": str(cfg.root),
                    "default_url": f"http://127.0.0.1:{cfg.settings['server']['port']}/"}
    assert _port_busy(cfg, "127.0.0.1", port, OSError("busy"), open_browser=False) == 0
    assert "看板已经在运行" in capsys.readouterr().out


def test_busy_port_hint_suggests_the_next_port(running, capsys, tmp_path):
    cfg, port = running
    other = type(cfg)(rules=cfg.rules, settings=cfg.settings, root=tmp_path / "另一个", config_dir=cfg.config_dir)
    assert _port_busy(other, "127.0.0.1", port, OSError("busy"), open_browser=False) == 1
    err = capsys.readouterr().err
    assert "不是现在这个" in err and f"--port {port + 1}" in err


def test_unquoted_codes_with_leading_zeros_stay_the_same_stock(tmp_path):
    # YAML 默认把 000333 读成八进制 219、00700 读成 448，美的和腾讯会悄悄变成别的股票
    p = tmp_path / "decisions.yaml"
    p.write_text("研究中: [000333, 00700, 002594]\n确认可买: [600519]\n", encoding="utf-8")
    decisions, problems = load_decisions(p)
    assert decisions == {"000333.SZ": "研究中", "00700.HK": "研究中", "002594.SZ": "研究中", "600519.SH": "确认可买"}
    (tmp_path / "t").mkdir()
    _write(tmp_path / "t" / "a.md", TOPIC, "utf8")  # 跟踪里写的也是 symbols: [000333]
    topics, _ = load_topics(tmp_path / "t")
    assert topics[0]["symbols"] == ["000333.SZ"]
