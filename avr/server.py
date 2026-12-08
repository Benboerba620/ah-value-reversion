"""看板网页服务（只用 Python 自带的库）。网页上只看结果，不能改规则和研究记录；唯一的动作是「刷新数据」。

接口：
  GET /api/run              最近一次结果（总览、漏斗、股票列表）
  GET /api/stock/<代码>      单只股票详情（估值走廊、网格回放、监控、原因卡）
  GET /api/rules            当前规则文件原文和解析结果
  GET /api/refresh          刷新数据的进度，以及有没有设每天自动跑
  POST /api/refresh         重跑一遍股票池（同 daily，后台跑，失败自动再试一次）；要带请求头 X-AVR: 1
"""
from __future__ import annotations

import json
import mimetypes
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional, Tuple
from urllib.parse import unquote, urlparse

from . import __version__, command, load_yaml, read_user_text
from .config import Config
from .daily import Refresher, scheduled
from .symbols import normalize

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
# 常用类型写死：Windows 会用注册表覆盖 mimetypes，可能把 .js 认成 text/plain，浏览器就不执行脚本
TYPES = {".html": "text/html", ".js": "application/javascript", ".css": "text/css",
         ".json": "application/json", ".png": "image/png", ".svg": "image/svg+xml", ".txt": "text/plain"}


def result_dir(cfg: Config, demo: bool) -> Tuple[Path, str]:
    """看哪份结果：先看真实结果；还没跑过时先装入随项目附带的数据快照；都没有才用演示结果（没有就当场生成）。"""
    live = cfg.data_dir / "out"
    if not demo and not (live / "run.json").exists():
        from .snapshot import restore

        restore(cfg)
    if not demo and (live / "run.json").exists():
        return live, "live"
    demo_dir = cfg.data_dir / "demo_out"
    if not (demo_dir / "run.json").exists():
        from .__main__ import demo_config
        from .pipeline import run
        from .sources import SourceChain
        from .sources.demo_source import END

        dcfg = demo_config(cfg)
        run(dcfg, chain=SourceChain(["demo"]), as_of=END, out_dir=demo_dir,
            reasons_dir=cfg.root / "demo" / "reasons", mode="demo")
    return demo_dir, "demo"


def make_handler(cfg: Config, demo: bool):
    def current() -> Tuple[Path, str]:
        # 每次请求重新判断：看板开着时跑完 run，刷新页面就能看到真实结果
        live = cfg.data_dir / "out"
        if not demo and (live / "run.json").exists():
            return live, "live"
        return cfg.data_dir / "demo_out", "demo"

    refresher = Refresher(cfg)

    def can_refresh() -> bool:
        # 演示数据刷新没有意义；接了 Hub 时数据由 Hub 那边更新
        from .hub import locate

        return not demo and locate(cfg)[0] is None

    class Handler(BaseHTTPRequestHandler):
        server_version = "avr"

        def log_message(self, fmt: str, *args: Any) -> None:  # 安静一点：只记错误
            if args and str(args[1] if len(args) > 1 else "").startswith(("4", "5")):
                sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code: int, obj: Any) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _file(self, path: Path, ctype: Optional[str] = None) -> None:
            if not path.is_file():
                self._json(404, {"error": "找不到"})
                return
            ctype = ctype or TYPES.get(path.suffix.lower()) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype += "; charset=utf-8"
            self._send(200, path.read_bytes(), ctype)

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            try:
                self._route()
            except Exception as exc:  # 出错时回一个说明，不让连接直接断掉
                sys.stderr.write(f"处理 {self.path} 出错：{type(exc).__name__}: {exc}\n")
                try:
                    self._json(500, {"error": f"服务器出错：{type(exc).__name__}"})
                except Exception:
                    pass

        def do_POST(self) -> None:
            path = unquote(urlparse(self.path).path)
            # 要求自定义请求头：别的网站不能借浏览器偷偷让本机看板开跑
            if path != "/api/refresh" or self.headers.get("X-AVR") != "1":
                self._json(404, {"error": "找不到"})
                return
            if not can_refresh():
                self._json(403, {"error": "演示数据或接了 Hub 时，不在看板上刷新"})
                return
            started = refresher.start()
            self._json(202 if started else 409, refresher.status())

        def _route(self) -> None:
            path = unquote(urlparse(self.path).path)
            data_dir, mode = current()
            if path == "/api/version":  # 再次打开看板时用来认出「这个端口上已经是我」
                srv = cfg.settings["server"]  # 默认地址给「新手手册」页：临时换了端口也告诉用户平时该用哪个
                self._json(200, {"app": "visual-stock", "version": __version__, "root": str(cfg.root),
                                 "default_url": f"http://{srv['host']}:{srv['port']}/"})
                return
            if path == "/api/refresh":
                ok = can_refresh()
                self._json(200, dict(refresher.status(), available=ok, scheduled=scheduled(cfg) if ok else None))
                return
            if path == "/api/run":
                f = data_dir / "run.json"
                if not f.exists():
                    self._json(404, {"error": f"还没有结果，先运行 {command('run')} 或 {command('demo')}"})
                    return
                data = json.loads(f.read_text(encoding="utf-8"))
                data["serving_mode"] = mode
                self._json(200, data)
                return
            if path.startswith("/api/stock/"):
                raw = path[len("/api/stock/"):]
                try:
                    sym = normalize(raw).symbol
                except ValueError:
                    self._json(400, {"error": "代码格式不对"})
                    return
                self._file(data_dir / "stocks" / f"{sym}.json", "application/json")
                return
            if path == "/api/tracking":
                # 每次请求现读文件：改完跟踪刷新看板就能看到，不用重跑
                from .tracking import load_topics, watch_settings

                from .hub import HUB_URL, locate

                from .decisions import load as load_decisions

                topics, problems = load_topics(cfg.root / "tracking")
                hub, hub_problem = locate(cfg)
                # 细筛状态也现读：改了 decisions.yaml 不用重跑就能在研究页和提醒栏看到（仓位建议要等下次 run）
                decisions, dproblems = load_decisions(cfg.config_dir / "decisions.yaml")
                problems = problems + dproblems
                self._json(200, {"topics": topics, "problems": problems + ([hub_problem] if hub_problem else []),
                                 "hub": {"root": str(hub), "url": HUB_URL} if hub else None,
                                 "watch": watch_settings(cfg.settings), "decisions": decisions})
                return
            if path == "/api/rules":
                # parsed：文件现状解析后的结果，看板拿它和这次结果用的规则比，提示「改了还没重跑」
                import yaml

                text = read_user_text(cfg.config_dir / "rules.yaml")
                try:
                    parsed = load_yaml(text)
                except yaml.YAMLError:
                    parsed = None
                if isinstance(parsed, dict):
                    from .config import normalize_rules

                    try:  # 统一成新写法再比，旧写法和新写法不算「改过」
                        parsed = normalize_rules(parsed)
                    except (KeyError, TypeError):
                        pass
                self._json(200, {"text": text, "parsed": parsed if isinstance(parsed, dict) else None,
                                 "settings": read_user_text(cfg.config_dir / "settings.yaml")})
                return
            if path in ("/", "/index.html"):
                self._file(WEB_DIR / "index.html", "text/html")
                return
            # 静态文件：只允许 web/ 目录里的
            target = (WEB_DIR / path.lstrip("/")).resolve()
            try:
                target.relative_to(WEB_DIR.resolve())
            except ValueError:
                self._json(404, {"error": "找不到"})
                return
            self._file(target)

    return Handler


class Server(ThreadingHTTPServer):
    # Python 自带的网页服务默认打开「端口可重用」。Mac / Linux 上它只是让刚关掉的端口能马上再用；
    # Windows 上它却允许第二个程序直接占用同一个端口，两个看板抢着回应浏览器，也不报错。所以 Windows 上关掉。
    allow_reuse_address = os.name != "nt"


def make_server(cfg: Config, host: str, port: int, demo: bool = False) -> ThreadingHTTPServer:
    data_dir, mode = result_dir(cfg, demo)  # 需要时先生成演示结果
    httpd = Server((host, port), make_handler(cfg, demo))
    httpd.avr_data_dir, httpd.avr_mode = data_dir, mode  # type: ignore[attr-defined]
    return httpd


def running_dashboard(host: str, port: int) -> Optional[dict]:
    """这个端口上如果已经是本项目的看板，返回它的版本和项目文件夹；不是就返回 None。不走代理。"""
    import urllib.request

    import urllib.error

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{host}:{port}/api/version", timeout=2) as r:
            info = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # 0.3.0 以前的看板没有 /api/version，但回应头里写着 Server: avr
        return {"app": "visual-stock", "version": "0.3.0 或更早", "root": "未知"} if str(e.headers.get("Server", "")).startswith("avr") else None
    except Exception:
        return None
    return info if isinstance(info, dict) and info.get("app") == "visual-stock" else None


def _port_busy(cfg: Config, host: str, port: int, exc: OSError, open_browser: bool) -> int:
    """端口被占：是同一个看板就直接打开浏览器；是旧版或别的文件夹的看板就说清楚；别的程序就建议下一个端口。"""
    other = running_dashboard(host, port)
    url = f"http://{host}:{port}/"
    if other and other.get("root") == str(cfg.root) and other.get("version") == __version__:
        print(f"看板已经在运行：{url}" + ("，已打开浏览器。" if open_browser else ""))
        if open_browser:
            webbrowser.open(url)
        return 0
    if other:
        print(f"端口 {port} 上已经有一个看板在运行（版本 {other.get('version')}，项目文件夹 {other.get('root')}），"
              f"不是现在这个。关掉它的命令行窗口再打开，或者换个端口：{command(f'serve --port {port + 1}')}", file=sys.stderr)
    else:
        print(f"端口 {port} 被别的程序占用（{exc}）。换一个：{command(f'serve --port {port + 1}')}", file=sys.stderr)
    return 1


def serve(cfg: Config, host: str, port: int, demo: bool = False, open_browser: bool = False) -> None:
    try:
        httpd = make_server(cfg, host, port, demo)
    except OSError as exc:
        sys.exit(_port_busy(cfg, host, port, exc, open_browser))
    data_dir, mode = httpd.avr_data_dir, httpd.avr_mode  # type: ignore[attr-defined]
    label = "演示数据（虚构）" if mode == "demo" else "真实数据"
    print(f"看板已启动：http://{host}:{port}/   正在显示：{label}（{data_dir}）")
    print("按 Ctrl+C 停止")
    if open_browser:  # 服务起来以后再开浏览器，避免先看到「连不上」
        threading.Timer(0.5, webbrowser.open, args=(f"http://{host}:{port}/",)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        httpd.server_close()
