"""一键安装相关：提示命令、安装脚本的编码。"""
import os
import sys
from pathlib import Path

import avr

ROOT = Path(__file__).resolve().parents[1]


def test_command_outside_project_venv(monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(ROOT / "somewhere-else"))
    assert avr.command("run") == "python -m avr run"


def test_command_inside_project_venv(monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(ROOT / ".venv"))
    want = ".\\avr.bat run" if os.name == "nt" else "./avr.sh run"
    assert avr.command("run") == want
    assert avr.command() == want[: -len(" run")]


def test_install_ps1_has_no_bom():
    # irm | iex 会把 BOM 当成第一个命令的一部分而报错（CI 实测）。
    # 双击 install.bat 时按 UTF-8 读入再执行，所以不需要 BOM 也不会乱码。
    assert not (ROOT / "install.ps1").read_bytes().startswith(b"\xef\xbb\xbf")


def test_shell_scripts_have_unix_line_endings():
    for name in ("install.sh", "avr.sh"):
        assert b"\r\n" not in (ROOT / name).read_bytes(), name
