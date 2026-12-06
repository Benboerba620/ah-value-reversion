import copy
import json
import zipfile

import pytest

from avr import snapshot
from avr.config import Config
from conftest import ROOT


def _cfg(base, root):
    return Config(rules=copy.deepcopy(base.rules), settings=copy.deepcopy(base.settings), root=root, config_dir=base.config_dir)


def _write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def made(cfg, tmp_path):
    d = cfg.data_dir
    _write(d / "out" / "run.json", {"mode": "live", "scope": "universe", "as_of": "2026-12-06", "universe_size": 3, "finalists": ["A"]})
    _write(d / "out" / "stocks" / "A.json", {"symbol": "A"})
    _write(d / "cache" / "price" / "akshare__A.json", {"saved_at": 1, "data": "snap"})
    m = snapshot.make(cfg)
    return cfg, m


def test_make_and_restore(made, tmp_path):
    cfg, m = made
    assert m["as_of"] == "2026-12-06" and m["finalists"] == 1
    new = _cfg(cfg, tmp_path / "user")
    (new.root / "snapshot").mkdir(parents=True)
    snapshot.snapshot_path(cfg).replace(snapshot.snapshot_path(new))
    got = snapshot.restore(new)
    assert got["universe_size"] == 3
    run = json.loads((new.data_dir / "out" / "run.json").read_text(encoding="utf-8"))
    assert run["snapshot"]["as_of"] == "2026-12-06"
    assert (new.data_dir / "out" / "stocks" / "A.json").exists()
    assert (new.data_dir / "cache" / "price" / "akshare__A.json").exists()


def test_restore_keeps_existing_results_and_newer_cache(made):
    cfg, _ = made
    _write(cfg.data_dir / "out" / "run.json", {"mode": "live", "scope": "sample"})
    assert snapshot.restore(cfg) is None  # 已有结果，不覆盖
    assert json.loads((cfg.data_dir / "out" / "run.json").read_text(encoding="utf-8"))["scope"] == "sample"
    _write(cfg.data_dir / "cache" / "price" / "akshare__A.json", {"saved_at": 2, "data": "mine"})
    _write(cfg.data_dir / "out" / "stocks" / "OLD.json", {})
    assert snapshot.restore(cfg, force=True)
    assert json.loads((cfg.data_dir / "out" / "run.json").read_text(encoding="utf-8"))["scope"] == "universe"
    assert not (cfg.data_dir / "out" / "stocks" / "OLD.json").exists()
    # 用户自己下载的缓存不被快照里的旧数据覆盖
    assert json.loads((cfg.data_dir / "cache" / "price" / "akshare__A.json").read_text(encoding="utf-8"))["data"] == "mine"


def test_make_refuses_sample_or_demo(cfg):
    _write(cfg.data_dir / "out" / "run.json", {"mode": "live", "scope": "sample"})
    with pytest.raises(RuntimeError):
        snapshot.make(cfg)


def test_restore_ignores_paths_outside_data(cfg):
    path = snapshot.snapshot_path(cfg)
    path.parent.mkdir(parents=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"as_of": "x"}))
        zf.writestr("out/run.json", json.dumps({"mode": "live"}))
        zf.writestr("cache/../../evil.json", "{}")
    snapshot.restore(cfg)
    assert not (cfg.root / "evil.json").exists()


def test_bundled_snapshot_is_full_universe():
    path = ROOT / "snapshot" / "data-snapshot.zip"
    if not path.exists():
        pytest.skip("没有附带快照")
    with zipfile.ZipFile(path) as zf:
        m = json.loads(zf.read("manifest.json"))
        names = set(zf.namelist())
    assert m["scope"] == "universe" and m["universe_size"] > 100
    assert "out/run.json" in names and any(n.startswith("cache/financials/") for n in names)
