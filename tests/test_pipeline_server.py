import json
import threading
import urllib.error
import urllib.request

import pytest

from avr import pipeline
from avr.reasons import load_cards, parse_card
from avr.server import make_server
from avr.sources import SourceChain
from avr.sources.demo_source import END
from conftest import ROOT


@pytest.fixture
def demo_run(cfg, tmp_path):
    cfg.settings["universe"] = [{"type": "index", "code": "DEMO"}]
    cfg.settings["sources"] = ["demo"]
    out = tmp_path / "data" / "demo_out"
    info = pipeline.run(cfg, chain=SourceChain(["demo"]), as_of=END, out_dir=out,
                        reasons_dir=ROOT / "demo" / "reasons", mode="demo", log=lambda m: None)
    return cfg, out, info


def test_demo_funnel(demo_run):
    _, out, info = demo_run
    f = info["funnel"]
    assert info["universe_size"] == 12
    assert [x["passed"] for x in f] == [9, 7, 6, 5]
    assert f[0]["missing"] == 1               # 新股历史不够
    status = {s["symbol"]: s["status"] for s in info["stocks"]}
    assert status["699004.SH"] == "failed" and status["99902.HK"] == "failed"   # 银行、地产
    assert status["699003.SH"] == "failed"                                       # 现金流差
    assert status["699007.SH"] == "missing"
    assert status["99903.HK"] == "failed"                                        # ROIC 一直略低于 8%
    stopped = {s["symbol"]: s["stopped_at"] for s in info["stocks"]}
    assert stopped["99903.HK"] == "quality" and stopped["699005.SH"] is None      # 周期股 5 年里 4 年过线，过
    # 每只通过的股票都有详情文件，JSON 里没有 NaN
    for sym in info["finalists"]:
        text = (out / "stocks" / f"{sym}.json").read_text(encoding="utf-8")
        assert "NaN" not in text
        d = json.loads(text)
        assert d["replay"]["ok"] and d["price"] and d["plan"]["levels"]
    run_text = (out / "run.json").read_text(encoding="utf-8")
    assert "NaN" not in run_text


def test_demo_ranking_uses_reason_cards(demo_run):
    _, _, info = demo_run
    by = {s["symbol"]: s for s in info["stocks"]}
    assert by["699001.SH"]["reason"]["verdict"] == "temporary"
    assert by["699001.SH"]["score"] > by["699008.SH"]["score"]  # 暂时性 > 结构性
    assert info["card_problems"] == []


def test_live_mode_writes_queue(cfg, tmp_path):
    cfg.settings["universe"] = [{"type": "index", "code": "DEMO"}]
    rd = tmp_path / "reasons"
    pipeline.run(cfg, chain=SourceChain(["demo"]), as_of=END, out_dir=tmp_path / "o", reasons_dir=rd,
                 mode="live", log=lambda m: None)
    q = (rd / "_queue.md").read_text(encoding="utf-8")
    assert "699001.SH" in q and "给 AI 的做法" in q


def test_on_missing_pass(cfg, tmp_path):
    cfg.rules["on_missing"] = "pass"
    cfg.settings["universe"] = [{"type": "index", "code": "DEMO"}]
    info = pipeline.run(cfg, chain=SourceChain(["demo"]), as_of=END, out_dir=tmp_path / "o",
                        reasons_dir=tmp_path / "r", mode="demo", log=lambda m: None)
    assert info["funnel"][0]["passed"] == 10


def test_jsonable():
    import numpy as np
    import pandas as pd
    out = pipeline.jsonable({"a": np.float64("nan"), "b": np.int64(3), "c": pd.Timestamp("2024-01-02"), "d": [float("inf")], "e": pd.NaT})
    assert out == {"a": None, "b": 3, "c": "2024-01-02", "d": [None], "e": None}


@pytest.fixture
def server(demo_run):
    cfg, out, _ = demo_run
    httpd = make_server(cfg, "127.0.0.1", 0, demo=True)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), e.read()


def test_server_endpoints(server):
    code, ctype, body = get(server + "/api/run")
    assert code == 200 and json.loads(body)["serving_mode"] == "demo"
    code, _, body = get(server + "/api/stock/699001.SH")
    assert code == 200 and json.loads(body)["symbol"] == "699001.SH"
    assert get(server + "/api/stock/sh699001")[0] == 200          # 其他写法也认
    assert get(server + "/api/stock/../../etc")[0] == 400
    assert get(server + "/api/stock/600519.SH")[0] == 404
    code, ctype, body = get(server + "/")
    assert code == 200 and "text/html" in ctype and "策略可视化".encode() in body
    assert b'href="/favicon.svg"' in body  # 不写的话浏览器去要 /favicon.ico，每次记一条 404
    for f, t in (("/app.js", "application/javascript"), ("/style.css", "text/css"), ("/favicon.svg", "image/svg+xml"),
                 ("/vendor/lightweight-charts-4.2.3.js", "application/javascript")):
        code, ctype, _ = get(server + f)
        assert code == 200 and ctype.startswith(t)
    code, _, body = get(server + "/api/rules")
    data = json.loads(body)
    # parsed 给规则页比对「改了还没重跑」
    assert code == 200 and data["parsed"]["pipeline"] and "valuation" in data["text"]


@pytest.mark.parametrize("path", ["/../config/settings.yaml", "/%2e%2e/config/rules.yaml", "/..%2f..%2fREADME.md", "/vendor/../../avr/server.py"])
def test_server_blocks_traversal(server, path):
    assert get(server + path)[0] == 404


def test_reason_card_validation(tmp_path):
    good = "---\nsymbol: 600519\nverdict: temporary\nconfidence: high\nupdated: 2026-12-01\nsources:\n  - title: 年报\n    url: https://a.com/x\n    date: 2026-03-30\n---\n正文\n"
    card, errs = parse_card(good, "a.md")
    assert not errs and card["symbol"] == "600519.SH"
    bad = good.replace("verdict: temporary", "verdict: maybe").replace("https://a.com/x", "javascript:alert(1)")
    card, errs = parse_card(bad, "b.md")
    assert card is None and len(errs) == 2
    nosrc = "---\nsymbol: 600519\nverdict: unclear\nupdated: 2026-12-01\nsources: []\n---\n正文\n"
    assert parse_card(nosrc)[0] is None
    (tmp_path / "600519.SH.md").write_text(good, encoding="utf-8")
    (tmp_path / "_queue.md").write_text("忽略", encoding="utf-8")
    cards, probs = load_cards(tmp_path)
    assert list(cards) == ["600519.SH"] and probs == []


def test_live_run_with_no_data_writes_nothing(cfg, tmp_path):
    # 断网时一只都取不到：直接报错，不写 run.json（否则看板会显示一屏「数据不足」，盖掉演示或旧结果）
    import pytest
    out = tmp_path / "o"
    with pytest.raises(RuntimeError, match="网络"):
        pipeline.run(cfg, chain=SourceChain(["demo"]), as_of=END, out_dir=out, reasons_dir=tmp_path / "r",
                     symbols=["600519", "00700"], mode="live", log=lambda m: None)
    assert not (out / "run.json").exists()
