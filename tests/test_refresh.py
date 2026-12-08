"""看板「刷新数据」：后台跑一次 daily，失败自动再试一次；演示模式不给刷新；POST 要带 X-AVR 头。"""
import json
import threading
import time
import urllib.request
from urllib.error import HTTPError

import pytest

from avr import daily
from avr.config import load


def _wait(ref, timeout=5):
    end = time.time() + timeout
    while ref.status()["state"] == "running" and time.time() < end:
        time.sleep(0.02)
    return ref.status()


def _cfg(tmp_path):
    import shutil
    from avr.config import ROOT

    shutil.copytree(ROOT / "config", tmp_path / "config")
    return load(tmp_path / "config", tmp_path)


def test_refresh_success(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    calls = []

    def fake(c):
        calls.append(c)
        daily.log_path(c).parent.mkdir(parents=True, exist_ok=True)
        daily.log_path(c).write_text("2026-12-08 10:00 用时 1 秒，完成\n", encoding="utf-8")
        return 0

    monkeypatch.setattr(daily, "run_daily", fake)
    ref = daily.Refresher(cfg)
    assert ref.start()
    st = _wait(ref)
    assert st["state"] == "done" and st["attempts"] == 1 and "完成" in st["message"]
    assert len(calls) == 1


def test_refresh_retries_once_then_fails(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    calls = []

    def fake(c):
        calls.append(c)
        daily.log_path(c).parent.mkdir(parents=True, exist_ok=True)
        with daily.log_path(c).open("a", encoding="utf-8") as fh:
            fh.write(f"第 {len(calls)} 次 没跑成：ConnectionError\n")
        return 1

    monkeypatch.setattr(daily, "run_daily", fake)
    monkeypatch.setattr(daily.Refresher, "RETRY_WAIT", 0)
    ref = daily.Refresher(cfg)
    ref.start()
    st = _wait(ref)
    assert st["state"] == "failed" and st["attempts"] == 2 and len(calls) == 2
    assert "第 2 次" in st["message"]


def test_refresh_second_retry_succeeds(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    codes = iter([1, 0])
    monkeypatch.setattr(daily, "run_daily", lambda c: next(codes))
    monkeypatch.setattr(daily.Refresher, "RETRY_WAIT", 0)
    ref = daily.Refresher(cfg)
    ref.start()
    assert _wait(ref)["state"] == "done"


def test_only_one_refresh_at_a_time(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    gate = threading.Event()
    monkeypatch.setattr(daily, "run_daily", lambda c: (gate.wait(5), 0)[1])
    ref = daily.Refresher(cfg)
    assert ref.start()
    assert not ref.start()
    gate.set()
    assert _wait(ref)["state"] == "done"


def _serve(cfg, demo):
    from avr.server import make_server

    httpd = make_server(cfg, "127.0.0.1", 0, demo=demo)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def _post(url, headers=None):
    req = urllib.request.Request(url, data=b"", method="POST", headers=headers or {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_server_refresh_endpoints(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    out = cfg.data_dir / "out"
    out.mkdir(parents=True)
    (out / "run.json").write_text("{}", encoding="utf-8")  # 有真实结果，不去装快照
    monkeypatch.setattr(daily, "run_daily", lambda c: 0)
    httpd, base = _serve(cfg, demo=False)
    try:
        st = json.loads(urllib.request.urlopen(base + "/api/refresh").read())
        assert st["available"] is True and st["state"] == "idle" and st["scheduled"] in (True, False)
        assert _post(base + "/api/refresh")[0] == 404          # 没带请求头
        code, body = _post(base + "/api/refresh", {"X-AVR": "1"})
        assert code == 202 and body["state"] == "running"
    finally:
        httpd.shutdown()



def test_demo_server_has_no_refresh(tmp_path):
    cfg = _cfg(tmp_path)
    httpd, base = _serve(cfg, demo=True)
    try:
        st = json.loads(urllib.request.urlopen(base + "/api/refresh").read())
        assert st["available"] is False
        assert _post(base + "/api/refresh", {"X-AVR": "1"})[0] == 403
    finally:
        httpd.shutdown()
