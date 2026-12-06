"""每天自动更新：跑一遍完整股票池，再列出今天该扫描的跟踪；结果追加记进 data/daily.log。

  python -m avr daily               现在跑一次（约 5 分钟；年报季后第一次约 35 分钟）
  python -m avr daily --schedule    设成每个工作日 18:30 自动跑（默认时间，可用 --at 改）
  python -m avr daily --unschedule  取消自动跑

定时任务用系统自带的功能：Mac 用 launchd（电脑睡着错过了，醒来后补跑），Linux 用 crontab，
Windows 用「任务计划程序」。电脑关机时不会跑。
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

from .config import Config

LABEL = "com.ah-value-reversion.daily"   # Mac launchd 任务名
TASK = "ah-value-reversion daily"        # Windows 任务名
CRON_MARK = "# ah-value-reversion daily"  # Linux crontab 里的标记


def log_path(cfg: Config) -> Path:
    return cfg.data_dir / "daily.log"


def run_daily(cfg: Config) -> int:
    """跑完整股票池 + 列跟踪，把一行结果追加进 data/daily.log。返回退出码。"""
    from .pipeline import run
    from .tracking import write_scan_queue

    start = time.time()
    status, code = "", 0
    try:
        run(cfg)
        import json

        r = json.loads((cfg.data_dir / "out" / "run.json").read_text(encoding="utf-8"))
        status = f"完成：{r.get('universe_size')} 只 → {len(r.get('finalists') or [])} 只通过，数据源 {r.get('sources_used')}"
    except Exception as exc:  # 网络断了、接口变了：记下来，等明天再跑
        status, code = f"没跑成：{type(exc).__name__}: {str(exc)[:200]}", 1
    try:
        _, todo, _ = write_scan_queue(cfg.root / "tracking")
        status += f"；今天要扫描 {len(todo)} 份跟踪"
    except Exception as exc:
        status += f"；跟踪清单没写成：{exc}"
    line = f"{datetime.now():%Y-%m-%d %H:%M} 用时 {time.time() - start:.0f} 秒，{status}"
    log = log_path(cfg)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    print(line)
    return code


def launcher(cfg: Config) -> List[str]:
    """定时任务要执行的命令：有一键安装的 .venv 就用 avr.sh / avr.bat，否则用当前 Python。"""
    root = cfg.root
    if os.name == "nt":
        bat = root / "avr.bat"
        if (root / ".venv" / "Scripts" / "python.exe").exists() and bat.exists():
            return [str(bat), "daily"]
    else:
        sh = root / "avr.sh"
        if (root / ".venv" / "bin" / "python").exists() and sh.exists():
            return [str(sh), "daily"]
    return [sys.executable, "-m", "avr", "daily"]


def _parse_at(at: str) -> Tuple[int, int]:
    h, _, m = at.partition(":")
    hour, minute = int(h), int(m or 0)
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError(f"时间写成 18:30 这样：{at}")
    return hour, minute


def launchd_plist(cfg: Config, at: str) -> str:
    hour, minute = _parse_at(at)
    args = "".join(f"<string>{a}</string>" for a in launcher(cfg))
    days = "".join(f"<dict><key>Weekday</key><integer>{d}</integer><key>Hour</key><integer>{hour}</integer>"
                   f"<key>Minute</key><integer>{minute}</integer></dict>" for d in range(1, 6))
    log = log_path(cfg)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>{LABEL}</string>
<key>ProgramArguments</key><array>{args}</array>
<key>WorkingDirectory</key><string>{cfg.root}</string>
<key>StartCalendarInterval</key><array>{days}</array>
<key>StandardOutPath</key><string>{log.with_suffix('.out.log')}</string>
<key>StandardErrorPath</key><string>{log.with_suffix('.out.log')}</string>
</dict></plist>
"""


def cron_line(cfg: Config, at: str) -> str:
    hour, minute = _parse_at(at)
    cmd = " ".join(f'"{a}"' for a in launcher(cfg))
    return f'{minute} {hour} * * 1-5 cd "{cfg.root}" && {cmd} >> "{log_path(cfg).with_suffix(".out.log")}" 2>&1 {CRON_MARK}'


def windows_cmd(cfg: Config, at: str) -> List[str]:
    hour, minute = _parse_at(at)
    tr = " ".join(f'"{a}"' for a in launcher(cfg))
    return ["schtasks", "/Create", "/F", "/SC", "WEEKLY", "/D", "MON,TUE,WED,THU,FRI",
            "/ST", f"{hour:02d}:{minute:02d}", "/TN", TASK, "/TR", tr]


def _plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def token_warning(cfg: Config) -> str:
    """用了 Tushare 但 token 只在终端的环境变量里：自动任务读不到，会悄悄换回 AKShare。"""
    if "tushare" not in cfg.settings.get("sources", []):
        return ""
    from .sources.tushare_source import env_file_value

    if env_file_value(cfg.root / ".env", "TUSHARE_TOKEN"):
        return ""
    return ("\n注意：sources 里有 tushare，但项目根目录的 .env 里没有 TUSHARE_TOKEN。"
            "自动任务读不到终端里设的环境变量，会换回 AKShare。在 .env 里写一行 TUSHARE_TOKEN=你的token。")


def schedule(cfg: Config, at: str = "18:30") -> str:
    """设定每个工作日自动跑。返回给用户看的说明。"""
    return _schedule(cfg, at) + token_warning(cfg)


def _schedule(cfg: Config, at: str) -> str:
    system = platform.system()
    if system == "Darwin":
        path = _plist_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        uid = os.getuid()
        subprocess.run(["launchctl", "bootout", f"gui/{uid}", str(path)], capture_output=True)
        path.write_text(launchd_plist(cfg, at), encoding="utf-8")
        subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", str(path)], check=True, capture_output=True)
        note = ""
        protected = [Path.home() / d for d in ("Documents", "Desktop", "Downloads")]
        if any(cfg.root.resolve().is_relative_to(p.resolve()) for p in protected if p.exists()):
            note = ("\n注意：项目在「文稿 / 桌面 / 下载」文件夹里，macOS 可能不让后台任务读写。"
                    "第一次自动跑后看 data/daily.log 有没有新的一行；没有的话，把项目文件夹移到主目录下再设一次。")
        return f"已设好：每个工作日 {at} 自动更新（Mac launchd，电脑睡着时错过的醒来后补跑）。{note}"
    if system == "Windows":
        subprocess.run(windows_cmd(cfg, at), check=True, capture_output=True)
        return f"已设好：每个工作日 {at} 自动更新（Windows 任务计划程序，任务名「{TASK}」）。电脑要开着。"
    current = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
    lines = [ln for ln in current.splitlines() if CRON_MARK not in ln] + [cron_line(cfg, at)]
    subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, check=True)
    return f"已设好：每个工作日 {at} 自动更新（crontab）。电脑要开着。"


def unschedule(cfg: Config) -> str:
    system = platform.system()
    if system == "Darwin":
        path = _plist_path()
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(path)], capture_output=True)
        if path.exists():
            path.unlink()
    elif system == "Windows":
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", TASK], capture_output=True)
    else:
        current = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        lines = [ln for ln in current.splitlines() if CRON_MARK not in ln]
        subprocess.run(["crontab", "-"], input="\n".join(lines) + ("\n" if lines else ""), text=True, check=True)
    return "已取消自动更新。"
