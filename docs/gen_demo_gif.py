"""生成 README 首页的新手指引动图 docs/demo.gif。

做法：用 data/out 里现有的真实结果启动看板（安装时默认跑的 20 家典型公司，先运行
`python -m avr run --sample`），用无界面浏览器给每一页截图，加上一行说明文字，拼成 GIF。
第一帧「对 AI 说一句话」是示意图，其余都是看板的真实截图。没网时加 --demo 用虚构公司。

用法（在项目根目录）：
    python docs/gen_demo_gif.py                 # 自动找 Edge / Chrome
    python docs/gen_demo_gif.py --browser <浏览器程序路径>
    python docs/gen_demo_gif.py --demo           # 用 12 家虚构公司
需要 Pillow（pip install pillow）和一个 Chromium 内核浏览器（Edge 或 Chrome）。
看板改版、README 里的说法改了，就重跑一次。
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo.gif"
PORT = 8791
SHOT_W, SHOT_H = 1280, 800      # 截图窗口
OUT_W = 960                     # 动图宽度
BAR_H = 92                      # 顶部说明条高度
BG, FG, MUTED, ACCENT = (15, 23, 42), (226, 232, 240), (148, 163, 184), (96, 165, 250)
REPO = "https://github.com/Benboerba620/strategy-visualizer"

# (页面, 标题, 小字说明, 停留毫秒)。页面为 None 表示文字卡片。
# 「{top}」会换成排名第一的股票代码
STEPS = [
    (None, "第 1 步：对你的 AI 说一句话", "「帮我安装 " + REPO + "」", 4200),
    ("#/map", "第 2 步：装好后自动打开看板，自带 350 只真实数据快照", "估值地图：四象限左上角是又便宜、回报又高的，横轴可切 PE 或 PB", 4800),
    ("#/all", "全部股票：每只走到第几步、为什么停下", "进度条是三步筛选，小条是估值分位和 ROIC", 3800),
    ("#/stock/{top}", "个股详情：估值走廊和 10 年区间", "蓝色带是历史上中间 80% 的时候，蓝线贴着下沿就是便宜", 4600),
    ("#/reasons", "第 3 步：让 AI 查「为什么便宜」", "AI 上网查资料，写成带出处的原因卡：暂时性、结构性，还是看不清", 3800),
    ("#/tracking", "第 4 步：开一份跟踪，写下自己的假设", "AI 帮你找证据、每天扫描，证据按时间落在线上，结论你来定", 4600),
    ("#/rules", "第 5 步：想改规则，直接跟 AI 说", "每一关用大白话和示意图讲清楚，下面一句改法复制给 AI 就行", 3800),
]

FONT_CANDIDATES = [
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
]
BROWSER_CANDIDATES = [
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "microsoft-edge", "google-chrome", "chromium", "chromium-browser",
]


def font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    sys.exit("找不到中文字体，请在 FONT_CANDIDATES 里加一个本机字体路径")


def find_browser(given: str | None) -> str:
    for c in ([given] if given else BROWSER_CANDIDATES):
        if c and (os.path.exists(c) or shutil.which(c)):
            return c if os.path.exists(c) else shutil.which(c)
    sys.exit("找不到 Edge 或 Chrome，用 --browser 指定浏览器程序路径")


def wait_up(url: str, seconds: int = 60) -> None:
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2).read()
            return
        except OSError:
            time.sleep(0.5)
    sys.exit(f"看板没有启动：{url}")


def screenshot(browser: str, url: str, out: Path, profile: str) -> Image.Image:
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    f"--user-data-dir={profile}", f"--window-size={SHOT_W},{SHOT_H}",
                    "--virtual-time-budget=6000", f"--screenshot={out}", url],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    return Image.open(out).convert("RGB")


def caption_bar(title: str, sub: str, index: int, total: int) -> Image.Image:
    bar = Image.new("RGB", (OUT_W, BAR_H), BG)
    d = ImageDraw.Draw(bar)
    d.text((24, 16), title, font=font(26), fill=FG)
    d.text((24, 56), sub, font=font(17), fill=MUTED)
    for i in range(total):  # 右上角进度点
        x = OUT_W - 24 - (total - i) * 18
        d.ellipse((x, 26, x + 10, 36), fill=ACCENT if i == index else (51, 65, 85))
    return bar


def text_card(title: str, sub: str, index: int, total: int, body_h: int) -> Image.Image:
    img = Image.new("RGB", (OUT_W, BAR_H + body_h), BG)
    img.paste(caption_bar(title, "示意：Claude Code、Codex、Cursor 等能运行命令的 AI 都可以", index, total), (0, 0))
    d = ImageDraw.Draw(img)
    box = (60, BAR_H + 70, OUT_W - 60, BAR_H + 70 + 120)
    d.rounded_rectangle(box, radius=14, fill=(30, 41, 59), outline=(51, 65, 85), width=2)
    d.text((box[0] + 28, box[1] + 22), "你", font=font(18), fill=MUTED)
    d.text((box[0] + 28, box[1] + 56), sub, font=font(19), fill=FG)
    lines = ["AI 会自己完成：", "  准备 Python 环境 → 下载项目 → 安装依赖 → 检查 → 打开看板",
             "  Windows 和 Mac 都可以，第一次约 3~6 分钟"]
    for i, line in enumerate(lines):
        d.text((84, box[3] + 50 + i * 36), line, font=font(19), fill=FG if i == 0 else MUTED)
    return img


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--browser")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--demo", action="store_true", help="用 12 家虚构公司（不联网）")
    args = ap.parse_args()
    browser = find_browser(args.browser)

    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            sys.exit(f"端口 {PORT} 已被占用，先关掉占用它的程序")
    if not args.demo and not (ROOT / "data" / "out" / "run.json").exists():
        sys.exit("还没有真实结果：先运行 python -m avr run --sample，或加 --demo")
    server = subprocess.Popen([sys.executable, "-m", "avr", "serve", "--port", str(PORT)] + (["--demo"] if args.demo else []),
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{PORT}/"
    frames, durations = [], []
    body_h = round(SHOT_H * OUT_W / SHOT_W)
    try:
        wait_up(base + "api/run")
        import json
        run = json.loads(urllib.request.urlopen(base + "api/run", timeout=10).read())
        top = (run.get("finalists") or [s["symbol"] for s in run.get("stocks", [])] or [""])[0]
        with tempfile.TemporaryDirectory() as tmp:
            for i, (page, title, sub, ms) in enumerate(STEPS):
                if page is None:
                    frame = text_card(title, sub, i, len(STEPS), body_h)
                else:
                    shot = screenshot(browser, base + page.replace("{top}", top), Path(tmp) / f"{i}.png", str(Path(tmp) / "profile"))
                    shot = shot.resize((OUT_W, body_h), Image.LANCZOS)
                    frame = Image.new("RGB", (OUT_W, BAR_H + body_h), BG)
                    frame.paste(caption_bar(title, sub, i, len(STEPS)), (0, 0))
                    frame.paste(shot, (0, BAR_H))
                frames.append(frame.quantize(colors=128, method=Image.MEDIANCUT, dither=Image.NONE))
                durations.append(ms)
                print(f"  {i + 1}/{len(STEPS)} {title}")
    finally:
        server.terminate()
        server.wait(timeout=10)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    print(f"已生成 {out}（{out.stat().st_size / 1024:.0f} KB）")


if __name__ == "__main__":
    main()
