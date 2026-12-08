"""每天自动更新：跑一遍完整股票池，再列出今天该扫描的跟踪；结果追加记进 data/daily.log。

  python -m avr daily               现在跑一次（约 5 分钟；年报季后第一次约 35 分钟）
  python -m avr daily --schedule    设成每个工作日 18:30 自动跑（默认时间，可用 --at 改）
  python -m avr daily --unschedule  取消自动跑

定时任务用系统自带的功能：Mac 用 launchd（电脑睡着错过了，醒来后补跑），Linux 用 crontab，
Windows 用「任务计划程序」（后台运行不弹窗；用电池也跑；错过了开机后补跑）。电脑关机时不会跑。
"""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import List, Optional, Tuple
from xml.sax.saxutils import escape as xml_escape

from .config import Config

LABEL = "com.ah-value-reversion.daily"   # Mac launchd 任务名
TASK = "ah-value-reversion daily"        # Windows 任务名
CRON_MARK = "# ah-value-reversion daily"  # Linux crontab 里的标记


def log_path(cfg: Config) -> Path:
    return cfg.data_dir / "daily.log"


def run_daily(cfg: Config) -> int:
    """跑完整股票池 + 列跟踪，把一行结果追加进 data/daily.log。返回退出码。"""
    from .pipeline import run
    from .tracking import scan_for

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
        _, todo, _ = scan_for(cfg)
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


class Refresher:
    """看板上的「刷新数据」按钮：在后台线程里跑一次 run_daily，失败了自动再试一次。

    同一时间只跑一个；状态给看板轮询。跑之前重读配置，看板开着时改过的规则也算进去。
    """

    RETRY_WAIT = 30  # 第一次失败后等多久再试（秒），网络抖一下的情况第二次通常能过

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self._lock = threading.Lock()
        self.state = {"state": "idle", "started": None, "finished": None, "message": "", "attempts": 0}

    def status(self) -> dict:
        with self._lock:
            return dict(self.state)

    def start(self) -> bool:
        """开始刷新。已经在跑时返回 False。"""
        with self._lock:
            if self.state["state"] == "running":
                return False
            self.state = {"state": "running", "started": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "finished": None,
                          "message": "", "attempts": 0}
        threading.Thread(target=self._work, daemon=True).start()
        return True

    def _work(self) -> None:
        code, line = 1, ""
        for attempt in (1, 2):
            with self._lock:
                self.state["attempts"] = attempt
            try:
                from .config import load

                cfg = load(self.cfg.config_dir, self.cfg.root)
            except Exception as exc:  # 规则文件写坏了：重试也没用
                code, line = 1, f"配置文件读不出来：{type(exc).__name__}: {str(exc)[:200]}"
                break
            code = run_daily(cfg)
            line = last_log_line(cfg)
            if code == 0:
                break
            if attempt == 1:
                time.sleep(self.RETRY_WAIT)
        with self._lock:
            self.state.update(state="done" if code == 0 else "failed", message=line,
                              finished=f"{datetime.now():%Y-%m-%d %H:%M:%S}")


def last_log_line(cfg: Config) -> str:
    log = log_path(cfg)
    if not log.exists():
        return ""
    lines = [ln for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def scheduled(cfg: Config) -> bool:
    """有没有设过每个工作日自动跑。查不出来时当作没设。"""
    try:
        system = platform.system()
        if system == "Darwin":
            return _plist_path().exists()
        if system == "Windows":
            return subprocess.run(["schtasks", "/Query", "/TN", TASK], capture_output=True).returncode == 0
        out = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        return CRON_MARK in out
    except (OSError, subprocess.SubprocessError):
        return False


def launcher(cfg: Config) -> List[str]:
    """Mac / Linux 定时任务要执行的命令：有一键安装的 .venv 就用 avr.sh，否则用当前 Python（任务里会先进项目文件夹）。"""
    sh = cfg.root / "avr.sh"
    if (cfg.root / ".venv" / "bin" / "python").exists() and sh.exists():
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


def windows_action(cfg: Config) -> Tuple[str, str]:
    """Windows 定时任务执行的程序和参数。

    用 pythonw.exe：不弹黑色命令行窗口（输出写进 data/daily.out.log，见 __main__）。
    -X utf8：中文一律按 UTF-8 读写，和 avr.bat 里的 PYTHONUTF8=1 一样。
    有一键安装的 .venv 用它，否则用当前这个 Python；工作目录在任务里设成项目文件夹，python -m avr 才找得到代码。
    """
    venv = cfg.root / ".venv" / "Scripts" / "pythonw.exe"
    if venv.exists():
        exe = venv
    else:
        cur = Path(sys.executable)
        exe = cur.with_name("pythonw.exe") if cur.with_name("pythonw.exe").exists() else cur
    return str(exe), "-X utf8 -m avr daily"


def windows_task_xml(cfg: Config, at: str, today: Optional[date] = None) -> str:
    """Windows 任务计划程序的任务描述。

    不用 schtasks 的普通参数建任务：那样建出来的任务默认「用电池时不启动」「错过了不补跑」，
    也设不了工作目录。这里写明：用电池也跑、错过了开机后补跑、工作目录是项目文件夹、最多跑 2 小时。
    """
    hour, minute = _parse_at(at)
    exe, args = windows_action(cfg)
    start = f"{(today or date.today()).isoformat()}T{hour:02d}:{minute:02d}:00"
    days = "".join(f"<{d}/>" for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"))
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>策略可视化：每个工作日自动更新（python -m avr daily）</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{start}</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByWeek><DaysOfWeek>{days}</DaysOfWeek><WeeksInterval>1</WeeksInterval></ScheduleByWeek>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT2H</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{xml_escape(exe)}</Command>
      <Arguments>{args}</Arguments>
      <WorkingDirectory>{xml_escape(str(cfg.root))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def _console_text(raw: bytes) -> str:
    """schtasks 的报错按系统语言的编码输出（中文 Windows 是 GBK），解码后原样给用户看。"""
    for enc in ("utf-8", "mbcs", "gb18030"):
        try:
            return raw.decode(enc).strip()
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace").strip()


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
        xml = cfg.data_dir / "daily-task.xml"
        xml.parent.mkdir(parents=True, exist_ok=True)
        xml.write_text(windows_task_xml(cfg, at), encoding="utf-16")  # schtasks 要 UTF-16 的任务描述
        r = subprocess.run(["schtasks", "/Create", "/F", "/TN", TASK, "/XML", str(xml)], capture_output=True)
        if r.returncode:
            raise RuntimeError(_console_text(r.stderr or r.stdout) or f"schtasks 返回 {r.returncode}")
        return (f"已设好：每个工作日 {at} 自动更新（Windows 任务计划程序，任务名「{TASK}」）。"
                "后台运行，不弹窗口；用电池也跑；电脑睡着或关机错过了，开机后补跑。")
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
