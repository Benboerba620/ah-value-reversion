"""生成 README 首页的动态产品演示图 docs/demo.gif。

做法：用 data/out 里现有的真实结果启动本地看板，用无界面 Edge/Chrome 截取各页高分辨率长图，
再用 Pillow 合成带 macOS 窗口框、打字机输入、固定侧边栏平滑滚动、鼠标点击涟漪与底部进度条的动态 GIF。
第 1 幕「对 AI 说一句话」为终端交互示意，其余 4 幕均为本地看板真实截图。没网时加 --demo 用虚构公司。

用法（在项目根目录）：
    python3 docs/gen_demo_gif.py                 # 自动找 Edge / Chrome
    python3 docs/gen_demo_gif.py --browser <浏览器程序路径>
    python3 docs/gen_demo_gif.py --demo          # 用 12 家虚构公司
需要 Pillow（pip install pillow）和一个 Chromium 内核浏览器（Edge 或 Chrome）。
看板改版、README 里的说法改了，就重跑一次。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "demo.gif"
REPO = "https://github.com/Benboerba620/visual-stock"

# 截图尺寸（宽 1280，与看板响应式桌面布局一致）
SHOT_W = 1280
VIEW_SRC_H = 740          # 每次在长图里裁出的视口高度
SIDEBAR_SRC_W = 216       # 左侧导航栏宽度（滚动时固定不动，还原真实网页体验）

# 输出画布尺寸（860×564，GitHub README 居中清晰且体积控制在 2MB 内）
CANVAS_W, CANVAS_H = 860, 564
WIN_X, WIN_Y = 20, 14
WIN_W = CANVAS_W - WIN_X * 2   # 820
TITLE_H = 34
VIEW_W = WIN_W                 # 820
VIEW_H = round(VIEW_SRC_H * VIEW_W / SHOT_W)  # 474
WIN_H = TITLE_H + VIEW_H       # 508
FOOT_Y = WIN_Y + WIN_H + 8     # 底部字幕 + 进度条起点

# 配色（与看板深蓝暗色主题统一）
BG_OUTER = (7, 12, 24)
WIN_BG = (11, 17, 32)
TITLE_BG = (17, 25, 43)
BORDER = (38, 53, 77)
TEXT_MAIN = (241, 245, 249)
TEXT_SUB = (148, 163, 184)
TEXT_MUTE = (100, 116, 139)
BLUE = (59, 130, 246)
BLUE_LIGHT = (96, 165, 250)
GREEN = (34, 197, 94)
CYAN = (56, 189, 248)
PILL_BG = (23, 37, 64)

FONT_CANDIDATES = [
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0, 2),
    ("/System/Library/Fonts/STHeiti Medium.ttc", 0, 0),
    ("C:/Windows/Fonts/msyh.ttc", 0, 0),
    ("C:/Windows/Fonts/msyhbd.ttc", 0, 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0, 0),
    ("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", 0, 0),
]
BROWSER_CANDIDATES = [
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "microsoft-edge", "google-chrome", "chromium", "chromium-browser",
]

_FONT_CACHE: dict[Tuple[int, bool], ImageFont.FreeTypeFont] = {}


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, bold)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for path, reg_idx, bold_idx in FONT_CANDIDATES:
        if os.path.exists(path):
            idx = bold_idx if bold else reg_idx
            try:
                f = ImageFont.truetype(path, size, index=idx)
            except OSError:
                f = ImageFont.truetype(path, size)
            _FONT_CACHE[key] = f
            return f
    sys.exit("找不到中文字体，请在 FONT_CANDIDATES 里加一个本机字体路径")


def find_browser(given: Optional[str]) -> str:
    for c in ([given] if given else BROWSER_CANDIDATES):
        if c and (os.path.exists(c) or shutil.which(c)):
            return c if os.path.exists(c) else shutil.which(c)
    sys.exit("找不到 Edge 或 Chrome，用 --browser 指定浏览器程序路径")


def pick_python() -> str:
    for candidate in (ROOT / ".venv" / "bin" / "python", ROOT / ".venv" / "Scripts" / "python.exe"):
        if candidate.exists():
            return str(candidate)
    return sys.executable


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_up(url: str, seconds: int = 60) -> None:
    end = time.time() + seconds
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2).read()
            return
        except OSError:
            time.sleep(0.3)
    sys.exit(f"看板没有启动：{url}")


def screenshot(browser: str, url: str, out: Path, profile: str, height: int) -> Image.Image:
    subprocess.run(
        [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--user-data-dir={profile}",
            f"--window-size={SHOT_W},{height}",
            "--virtual-time-budget=6000",
            f"--screenshot={out}",
            url,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=120,
    )
    return Image.open(out).convert("RGB")


def ease_in_out(t: float) -> float:
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, t)))


def slice_scrolled(full_img: Image.Image, scroll_y: int) -> Image.Image:
    """从高分辨率长图里按 scroll_y 裁出视口，并保持左侧导航栏固定不动。"""
    max_y = max(0, full_img.height - VIEW_SRC_H)
    y = max(0, min(scroll_y, max_y))
    view = full_img.crop((0, y, SHOT_W, y + VIEW_SRC_H))
    if y > 0:
        sidebar = full_img.crop((0, 0, SIDEBAR_SRC_W, VIEW_SRC_H))
        view.paste(sidebar, (0, 0))
    return view.resize((VIEW_W, VIEW_H), Image.LANCZOS)


def draw_cursor(draw: ImageDraw.ImageDraw, x: int, y: int, ripple: float = 0.0) -> None:
    """画一个现代箭头光标，ripple in (0, 1] 时带点击扩散涟漪。"""
    if ripple > 0.0:
        r = int(7 + 20 * ripple)
        c = BLUE_LIGHT if ripple < 0.6 else CYAN
        draw.ellipse((x - r, y - r, x + r, y + r), outline=c, width=2)
        if ripple < 0.7:
            r2 = max(4, int(4 + 10 * ripple))
            draw.ellipse((x - r2, y - r2, x + r2, y + r2), outline=GREEN, width=2)
    pts = [
        (x, y),
        (x, y + 19),
        (x + 5, y + 14),
        (x + 9, y + 21),
        (x + 12, y + 19),
        (x + 8, y + 12),
        (x + 14, y + 12),
    ]
    draw.polygon(pts, fill=(255, 255, 255), outline=(15, 23, 42))


def draw_toast(img: Image.Image, text: str) -> Image.Image:
    """在视口上方居中叠加一条绿色确认浮层，不遮挡底部的复制按钮。"""
    out = img.copy()
    d = ImageDraw.Draw(out)
    f = load_font(14, bold=True)
    bbox = d.textbbox((0, 0), text, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pw, ph = tw + 34, th + 18
    x0 = (VIEW_W - pw) // 2 + 58  # 避开左侧导航栏，在内容区居中
    y0 = 18
    d.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), radius=10, fill=(14, 58, 42), outline=GREEN, width=2)
    d.text((x0 + 17, y0 + 8), text, font=f, fill=(220, 252, 231))
    return out


def draw_quadrant_highlight(img: Image.Image, pulse: float) -> Image.Image:
    """在估值地图左上角「便宜且回报高」区域叠加脉冲高亮框。"""
    out = img.copy()
    d = ImageDraw.Draw(out)
    sx = VIEW_W / SHOT_W
    # 对应 map 长图下滚 155px 后左上象限的准确位置
    x0, y0, x1, y1 = int(312 * sx), int(198 * sx), int(815 * sx), int(532 * sx)
    col = GREEN if pulse > 0.5 else CYAN
    d.rounded_rectangle((x0, y0, x1, y1), radius=8, outline=col, width=2)
    return out


def make_backdrop() -> Image.Image:
    """预渲染静态底板（纯色深蓝 + 圆角窗口外框），保证帧间零噪点、GIF 体积更小。"""
    bg = Image.new("RGB", (CANVAS_W, CANVAS_H), BG_OUTER)
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle(
        (WIN_X - 1, WIN_Y - 1, WIN_X + WIN_W + 1, WIN_Y + WIN_H + 1),
        radius=12,
        fill=WIN_BG,
        outline=BORDER,
        width=2,
    )
    return bg


def compose_frame(
    backdrop: Image.Image,
    viewport: Image.Image,
    url_text: str,
    step_badge: str,
    caption: str,
    progress: float,
    cursor: Optional[Tuple[int, int, float]] = None,
) -> Image.Image:
    """将视口、macOS 标题栏、光标、底部说明文字与实时进度条合成为一帧。"""
    frame = backdrop.copy()
    d = ImageDraw.Draw(frame)

    # 窗口标题栏
    d.rounded_rectangle((WIN_X, WIN_Y, WIN_X + WIN_W, WIN_Y + TITLE_H + 10), radius=11, fill=TITLE_BG)
    d.rectangle((WIN_X, WIN_Y + TITLE_H - 1, WIN_X + WIN_W, WIN_Y + TITLE_H + 10), fill=WIN_BG)
    d.line((WIN_X, WIN_Y + TITLE_H - 1, WIN_X + WIN_W, WIN_Y + TITLE_H - 1), fill=BORDER, width=1)

    # macOS 三色圆点
    for i, col in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        cx = WIN_X + 16 + i * 17
        cy = WIN_Y + TITLE_H // 2
        d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=col)

    # 地址栏胶囊
    url_font = load_font(12, bold=False)
    pill_w = 320
    px0 = WIN_X + (WIN_W - pill_w) // 2
    py0 = WIN_Y + 5
    d.rounded_rectangle((px0, py0, px0 + pill_w, py0 + 23), radius=7, fill=(11, 17, 32), outline=(34, 48, 72), width=1)
    ub = d.textbbox((0, 0), url_text, font=url_font)
    uw = ub[2] - ub[0]
    d.text((px0 + (pill_w - uw) // 2, py0 + 5), url_text, font=url_font, fill=TEXT_SUB)

    # 右侧步骤胶囊
    badge_font = load_font(12, bold=True)
    bb = d.textbbox((0, 0), step_badge, font=badge_font)
    bw = bb[2] - bb[0] + 20
    bx0 = WIN_X + WIN_W - bw - 12
    d.rounded_rectangle((bx0, py0, bx0 + bw, py0 + 23), radius=7, fill=PILL_BG, outline=BLUE, width=1)
    d.text((bx0 + 10, py0 + 5), step_badge, font=badge_font, fill=BLUE_LIGHT)

    # 粘贴主视口
    frame.paste(viewport, (WIN_X, WIN_Y + TITLE_H))

    # 重新描一遍窗口圆角外边框
    d.rounded_rectangle((WIN_X, WIN_Y, WIN_X + WIN_W, WIN_Y + WIN_H), radius=11, outline=BORDER, width=1)

    # 叠加光标（坐标相对于视口）
    if cursor is not None:
        cx, cy, ripple = cursor
        draw_cursor(d, WIN_X + cx, WIN_Y + TITLE_H + cy, ripple=ripple)

    # 底部字幕
    cap_font = load_font(13, bold=True)
    d.text((WIN_X + 2, FOOT_Y + 2), caption, font=cap_font, fill=TEXT_MAIN)

    # 底部全局进度条
    bar_y = CANVAS_H - 11
    bar_h = 4
    d.rounded_rectangle((WIN_X, bar_y, WIN_X + WIN_W, bar_y + bar_h), radius=2, fill=(24, 35, 56))
    fill_w = max(8, int(WIN_W * max(0.0, min(1.0, progress))))
    d.rounded_rectangle((WIN_X, bar_y, WIN_X + fill_w, bar_y + bar_h), radius=2, fill=BLUE_LIGHT)

    return frame


def render_terminal_viewport(typed_chars: int, done_steps: int, blink_on: bool) -> Image.Image:
    """第 1 幕：模拟 Claude Code / Codex / Cursor 对话框打字与自动安装进度。"""
    img = Image.new("RGB", (VIEW_W, VIEW_H), (11, 17, 32))
    d = ImageDraw.Draw(img)

    f_tag = load_font(12, bold=True)
    f_title = load_font(21, bold=True)
    f_sub = load_font(13, bold=False)
    f_prompt = load_font(16, bold=True)
    f_log = load_font(14, bold=False)

    # 动态计算顶部胶囊宽度，彻底避免文字溢出
    tag_txt = "零代码安装 · Claude Code / Codex / Cursor"
    tb = d.textbbox((0, 0), tag_txt, font=f_tag)
    tag_w = tb[2] - tb[0] + 28
    d.rounded_rectangle((44, 30, 44 + tag_w, 56), radius=13, fill=PILL_BG, outline=BLUE, width=1)
    d.text((58, 36), tag_txt, font=f_tag, fill=BLUE_LIGHT)

    d.text((44, 72), "不用写代码，对你的 AI 说一句话就行", font=f_title, fill=TEXT_MAIN)

    # 输入气泡框
    box = (44, 114, VIEW_W - 44, 196)
    d.rounded_rectangle(box, radius=13, fill=(20, 30, 52), outline=BLUE_LIGHT if done_steps == 0 else BORDER, width=2)
    d.text((box[0] + 20, box[1] + 13), "你", font=f_tag, fill=TEXT_MUTE)

    full_prompt = f"帮我安装 {REPO}"
    shown = full_prompt[:typed_chars]
    d.text((box[0] + 20, box[1] + 41), shown, font=f_prompt, fill=TEXT_MAIN)
    if typed_chars < len(full_prompt) or (done_steps == 0 and blink_on):
        pb = d.textbbox((box[0] + 20, box[1] + 41), shown, font=f_prompt)
        cx = pb[2] + 3
        d.rectangle((cx, box[1] + 42, cx + 8, box[1] + 62), fill=CYAN)

    # 自动执行清单
    steps = [
        ("准备 Python 独立环境 (.venv) 并安装依赖", "不碰系统原有环境，Mac / Windows 通用"),
        ("装入 350 只 A/H 股真实数据快照（沪深300 + 港股通50）", "装好立刻能看完整漏斗与回放，不用苦等"),
        ("自动启动本地可视化看板 → http://127.0.0.1:8765/", "浏览器自动打开，建议顺手加个书签"),
    ]
    y0 = 228
    for i, (main_txt, sub_txt) in enumerate(steps):
        if i >= done_steps:
            break
        cy = y0 + i * 70
        d.rounded_rectangle((44, cy, VIEW_W - 44, cy + 56), radius=10, fill=(16, 25, 44), outline=(30, 58, 48), width=1)
        d.ellipse((62, cy + 15, 86, cy + 39), fill=(20, 83, 45), outline=GREEN, width=2)
        d.text((68, cy + 19), "√", font=load_font(14, bold=True), fill=(187, 247, 208))
        d.text((100, cy + 10), main_txt, font=f_log, fill=TEXT_MAIN)
        d.text((100, cy + 32), sub_txt, font=f_sub, fill=TEXT_SUB)

    return img


def crossfade_frames(
    img_a: Image.Image,
    img_b: Image.Image,
    steps: int = 2,
    ms: int = 70,
) -> List[Tuple[Image.Image, int]]:
    out = []
    for i in range(1, steps + 1):
        alpha = i / (steps + 1)
        out.append((Image.blend(img_a, img_b, alpha), ms))
    return out


def build_timeline(
    shots: dict[str, Image.Image],
    top_symbol: str,
) -> List[Tuple[Image.Image, int]]:
    """编排 5 幕动态分镜，返回 [(RGB帧, 毫秒时长), ...]。"""
    backdrop = make_backdrop()
    raw: List[Tuple[str, str, str, Image.Image, int, Optional[Tuple[int, int, float]]]] = []
    sx = VIEW_W / SHOT_W

    def add(url: str, badge: str, cap: str, vp: Image.Image, ms: int, cursor=None):
        raw.append((url, badge, cap, vp, ms, cursor))

    def add_fade(url: str, badge: str, cap: str, vp_from: Image.Image, vp_to: Image.Image, steps: int = 2):
        for blended, ms in crossfade_frames(vp_from, vp_to, steps=steps, ms=65):
            add(url, badge, cap, blended, ms)

    # ------------------------------------------------------------
    # 第 1 幕：一句话安装（打字机 + 自动执行√）
    # ------------------------------------------------------------
    url1 = "AI Agent · Claude Code / Codex / Cursor"
    b1 = "1/5 · 一句话安装"
    c1 = "对你的 AI 说一句话，3~6 分钟自动装好并打开本地看板"
    full_prompt = f"帮我安装 {REPO}"
    for k in (5, 16, 28, 40, len(full_prompt)):
        add(url1, b1, c1, render_terminal_viewport(k, 0, True), 115)
    add(url1, b1, c1, render_terminal_viewport(len(full_prompt), 1, False), 340)
    add(url1, b1, c1, render_terminal_viewport(len(full_prompt), 2, False), 380)
    term_end = render_terminal_viewport(len(full_prompt), 3, False)
    add(url1, b1, "装好后浏览器自动打开，自带 350 只真实股票快照，立刻可看", term_end, 1000)

    # ------------------------------------------------------------
    # 第 2 幕：总览页（4 关筛选漏斗 → 平滑滚动看股票卡 → 点击估值地图）
    # ------------------------------------------------------------
    ov_full = shots["overview"]
    ov_top = slice_scrolled(ov_full, 0)
    url2 = "http://127.0.0.1:8765/#/"
    b2 = "2/5 · 筛选漏斗"
    c2_top = "总览：350 只股票经过 4 关客观粗筛（估值 · 行业 · 现金流 · ROIC），筛出 28 只"
    add_fade(url2, b2, c2_top, term_end, ov_top)
    add(url2, b2, c2_top, ov_top, 1450)

    c2_cards = "往下滚看通过筛选的股票卡：估值分位、按规则回放收益 vs 一直持有对比"
    scroll_end_ov = 650
    for i in range(1, 6):
        sy = int(scroll_end_ov * ease_in_out(i / 5))
        add(url2, b2, c2_cards, slice_scrolled(ov_full, sy), 80)
    ov_cards = slice_scrolled(ov_full, scroll_end_ov)
    add(url2, b2, c2_cards, ov_cards, 1450)

    for i in range(1, 4):
        sy = int(scroll_end_ov * (1.0 - ease_in_out(i / 3)))
        add(url2, b2, "点击「估值地图」，一张四象限图看谁又便宜、赚钱效率又高", slice_scrolled(ov_full, sy), 75)
    # 鼠标移向「估值地图」Tab（1280 坐标约 (470, 200)）
    tx, ty = int(470 * sx), int(200 * sx)
    for i in range(1, 4):
        t = ease_in_out(i / 3)
        cx = int(tx - 95 * (1 - t))
        cy = int(ty + 80 * (1 - t))
        add(url2, b2, "点击「估值地图」，一张四象限图看谁又便宜、赚钱效率又高", ov_top, 75, cursor=(cx, cy, 0.0))
    add(url2, b2, "点击「估值地图」，一张四象限图看谁又便宜、赚钱效率又高", ov_top, 95, cursor=(tx, ty, 0.4))
    add(url2, b2, "点击「估值地图」，一张四象限图看谁又便宜、赚钱效率又高", ov_top, 110, cursor=(tx, ty, 0.9))

    # ------------------------------------------------------------
    # 第 3 幕：估值地图（PE-ROIC 四象限 + 左上角脉冲高亮 + 精准点击宁德时代）
    # ------------------------------------------------------------
    map_full = shots["map"]
    map_top = slice_scrolled(map_full, 0)
    map_pan = slice_scrolled(map_full, 155)
    url3 = "http://127.0.0.1:8765/#/map"
    b3 = "3/5 · 估值地图"
    c3 = "估值地图：越往左越便宜（可切 PE/PB），越往上 ROIC 越高，左上角最值得细看"
    add_fade(url3, b3, c3, ov_top, map_top)
    for i in range(1, 4):
        sy = int(155 * ease_in_out(i / 3))
        add(url3, b3, c3, slice_scrolled(map_full, sy), 75)
    add(url3, b3, c3, draw_quadrant_highlight(map_pan, 0.8), 600)
    add(url3, b3, c3, draw_quadrant_highlight(map_pan, 0.3), 600)
    add(url3, b3, c3, map_pan, 550)

    # 精准落在「宁德时代」蓝色圆点上（1280 坐标约 (652, 634) - 155 = (652, 479)）
    mx, my = int(652 * sx), int((634 - 155) * sx)
    for i in range(1, 4):
        t = ease_in_out(i / 3)
        cx = int(mx + 120 * (1 - t))
        cy = int(my - 75 * (1 - t))
        add(url3, b3, "点击任意股票圆点，进入个股深度体检与 5 年网格回放", map_pan, 75, cursor=(cx, cy, 0.0))
    add(url3, b3, "点击任意股票圆点，进入个股深度体检与 5 年网格回放", map_pan, 95, cursor=(mx, my, 0.4))
    add(url3, b3, "点击任意股票圆点，进入个股深度体检与 5 年网格回放", map_pan, 115, cursor=(mx, my, 0.9))

    # ------------------------------------------------------------
    # 第 4 幕：个股页长图丝滑滚动（10年估值走廊 → ROIC/现金流/监控 → 5年网格回放）
    # ------------------------------------------------------------
    st_full = shots["stock"]
    st_top = slice_scrolled(st_full, 0)
    url4 = f"http://127.0.0.1:8765/#/stock/{top_symbol}"
    b4 = "4/5 · 个股与回放"
    c4_a = "个股页：10 年估值走廊，蓝线贴近下沿代表估值处于自身历史低位"
    add_fade(url4, b4, c4_a, map_pan, st_top)
    add(url4, b4, c4_a, st_top, 1500)

    y_mid = 740
    c4_b = "继续往下看：ROIC 逐年柱状图、5 年现金流质量、8 项基本面绿灯监控"
    for i in range(1, 6):
        sy = int(y_mid * ease_in_out(i / 5))
        add(url4, b4, c4_b, slice_scrolled(st_full, sy), 80)
    st_mid = slice_scrolled(st_full, y_mid)
    add(url4, b4, c4_b, st_mid, 1450)

    # 滚到底段：5 年网格回放 K 线 + 「如果今天开始」止损与 5 格价位标尺
    y_bot = min(2170, max(0, st_full.height - VIEW_SRC_H))
    c4_c = "近 5 年网格买卖回放与「如果今天开始」价位标尺（止损、加格、回中位数）"
    for i in range(1, 7):
        sy = int(y_mid + (y_bot - y_mid) * ease_in_out(i / 6))
        add(url4, b4, c4_c, slice_scrolled(st_full, sy), 80)
    st_bot = slice_scrolled(st_full, y_bot)
    add(url4, b4, c4_c, st_bot, 1850)

    # ------------------------------------------------------------
    # 第 5 幕：规则页（图解五部分 + 点击「复制」给 AI 改规则）
    # ------------------------------------------------------------
    ru_full = shots["rules"]
    ru_top = slice_scrolled(ru_full, 0)
    ru_pan_y = 220
    ru_pan = slice_scrolled(ru_full, ru_pan_y)
    url5 = "http://127.0.0.1:8765/#/rules"
    b5 = "5/5 · 说人话改规则"
    c5 = "规则页：选股、买入、仓位、应对、风控全图解，每条下面一键复制给 AI 就能改"
    add_fade(url5, b5, c5, st_bot, ru_top)
    for i in range(1, 4):
        sy = int(ru_pan_y * ease_in_out(i / 3))
        add(url5, b5, c5, slice_scrolled(ru_full, sy), 75)
    add(url5, b5, c5, ru_pan, 900)

    # 鼠标精准移到第一关「复制」按钮（1280 坐标约 (1196, 868) - 220 = (1196, 648)）
    rx, ry = int(1196 * sx), int((868 - ru_pan_y) * sx)
    for i in range(1, 4):
        t = ease_in_out(i / 3)
        cx = int(rx - 140 * (1 - t))
        cy = int(ry - 80 * (1 - t))
        add(url5, b5, c5, ru_pan, 75, cursor=(cx, cy, 0.0))
    add(url5, b5, c5, ru_pan, 95, cursor=(rx, ry, 0.4))
    add(url5, b5, c5, ru_pan, 110, cursor=(rx, ry, 0.9))

    ru_toast = draw_toast(ru_pan, "√ 已复制「把估值门槛从 10% 分位放宽到 20%」— 发给 AI 自动改完重跑")
    add(url5, b5, "免费数据 · 零代码 · 规则和股票池都能随时跟 AI 说人话修改", ru_toast, 1900)

    # 填充全局进度条并合成最终帧
    total_ms = sum(item[4] for item in raw)
    elapsed = 0
    frames: List[Tuple[Image.Image, int]] = []
    for url, badge, cap, vp, ms, cursor in raw:
        elapsed += ms
        prog = elapsed / total_ms
        f = compose_frame(backdrop, vp, url, badge, cap, prog, cursor=cursor)
        frames.append((f, ms))
    return frames


def save_gif(frames: List[Tuple[Image.Image, int]], out: Path, colors: int = 80) -> None:
    """用全局自适应调色板编码 GIF，兼顾暗色 UI 清晰度、高亮色保真与文件体积（目标 ≤ 2MB）。"""
    sample_idx = sorted(set(int(i * (len(frames) - 1) / min(16, len(frames) - 1)) for i in range(min(17, len(frames)))))
    swatch_h = 80
    strip = Image.new("RGB", (CANVAS_W, CANVAS_H * len(sample_idx) + swatch_h), BG_OUTER)
    for row, idx in enumerate(sample_idx):
        strip.paste(frames[idx][0], (0, row * CANVAS_H))
    # 底部放一条关键强调色色块，保证 MEDIANCUT 量化时保留红绿灯、K线红绿、漏斗橙色和确认绿
    sd = ImageDraw.Draw(strip)
    accents = [
        (255, 95, 86), (255, 189, 46), (39, 201, 63),      # macOS 窗口圆点
        (229, 72, 77), (34, 197, 94), (16, 185, 129),      # K 线红 / 绿 / 青绿
        (161, 98, 63), (217, 119, 6), (245, 158, 11),      # 漏斗橙棕 / 琥珀色
        (59, 130, 246), (96, 165, 250), (56, 189, 248),    # 主蓝 / 亮蓝 / 青色
        (14, 58, 42), (187, 247, 208), (168, 85, 247),     # 确认浮层绿 / 紫
    ]
    w_each = CANVAS_W // len(accents)
    y_sw = CANVAS_H * len(sample_idx)
    for i, col in enumerate(accents):
        sd.rectangle((i * w_each, y_sw, (i + 1) * w_each, y_sw + swatch_h), fill=col)

    palette_img = strip.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)

    quantized = [f.quantize(palette=palette_img, dither=Image.Dither.NONE) for f, _ in frames]
    durations = [ms for _, ms in frames]
    out.parent.mkdir(parents=True, exist_ok=True)
    quantized[0].save(
        out,
        save_all=True,
        append_images=quantized[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--browser")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--demo", action="store_true", help="用 12 家虚构公司（不联网）")
    ap.add_argument("--colors", type=int, default=80, help="GIF 调色板颜色数（默认 80）")
    args = ap.parse_args()
    browser = find_browser(args.browser)

    if not args.demo and not (ROOT / "data" / "out" / "run.json").exists():
        sys.exit("还没有真实结果：先运行 python -m avr run --sample，或加 --demo")

    port = free_port()
    py = pick_python()
    server = subprocess.Popen(
        [py, "-m", "avr", "serve", "--port", str(port)] + (["--demo"] if args.demo else []),
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}/"
    shots: dict[str, Image.Image] = {}
    try:
        wait_up(base + "api/run")
        run = json.loads(urllib.request.urlopen(base + "api/run", timeout=10).read())
        top = (run.get("finalists") or [s["symbol"] for s in run.get("stocks", [])] or [""])[0]
        print(f"看板已就绪（mode={run.get('mode')}, top={top}），开始截取长图...")
        pages = [
            ("overview", "#/", 1500),
            ("map", "#/map", 960),
            ("stock", f"#/stock/{top}", 3150),
            ("rules", "#/rules", 1500),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for name, route, h in pages:
                out_png = Path(tmp) / f"{name}.png"
                shots[name] = screenshot(browser, base + route, out_png, str(Path(tmp) / f"p_{name}"), h)
                print(f"  已截取 {name} ({SHOT_W}×{h})")
    finally:
        server.terminate()
        server.wait(timeout=10)

    print("合成动态帧...")
    frames = build_timeline(shots, top)
    out = Path(args.out)
    save_gif(frames, out, colors=args.colors)
    size_kb = out.stat().st_size / 1024
    total_sec = sum(ms for _, ms in frames) / 1000
    print(f"已生成 {out}（{len(frames)} 帧，{total_sec:.1f} 秒，{size_kb:.0f} KB / {size_kb/1024:.2f} MB）")


if __name__ == "__main__":
    main()
