"""数据快照：随项目附带一份完整股票池的真实结果和下载好的 AKShare 数据。

用户装好后不用等第一次下载（完整股票池约 35 分钟），看板直接显示快照里的结果，
页面顶部标出快照日期。之后用户自己运行 run，就会用新数据覆盖结果；
快照里没过期的缓存会接着用，过期的重新下载（估值和行情按 settings.yaml 的 cache_hours 过期；年报等新年报该出了才重下）。

  python -m avr snapshot          装入快照（已有结果时不覆盖，加 --force 覆盖）
  python -m avr snapshot --make   维护者用：把当前 data/cache 和 data/out 打包成快照

快照文件：snapshot/data-snapshot.zip，里面是 manifest.json、cache/、out/。
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional

from .config import Config

MANIFEST = "manifest.json"
PUBLIC_SOURCES = ("akshare",)  # 可以随项目公开的数据源


def snapshot_path(cfg: Config) -> Path:
    return cfg.root / "snapshot" / "data-snapshot.zip"


def make(cfg: Config) -> Dict[str, Any]:
    """把 data/cache 和 data/out 打包。只接受用真实数据跑的完整股票池结果。"""
    out, cache = cfg.data_dir / "out", cfg.data_dir / "cache"
    run_file = out / "run.json"
    if not run_file.exists():
        raise RuntimeError("data/out 里还没有结果，先运行 run 跑完整股票池")
    run = json.loads(run_file.read_text(encoding="utf-8"))
    if run.get("mode") != "live" or run.get("scope") != "universe":
        raise RuntimeError(f"快照要用完整股票池的真实结果（现在是 mode={run.get('mode')}，scope={run.get('scope')}），先运行 run")
    # 快照会公开到 GitHub：只收免费的 AKShare 数据。用过付费数据源（Tushare 等）或自己放的 CSV 的结果不打包
    others = sorted(set(run.get("sources_used") or {}) - set(PUBLIC_SOURCES))
    if others:
        raise RuntimeError(f"这次结果用到了 {', '.join(others)} 的数据，不能打包进公开快照。"
                           f"从 settings.yaml 的 sources 里去掉它们，重新 run 后再打包")
    manifest = {"as_of": run.get("as_of"), "generated_at": run.get("generated_at"), "scope": run.get("scope"),
                "universe_size": run.get("universe_size"), "finalists": len(run.get("finalists") or []),
                "version": run.get("version")}
    dest = snapshot_path(cfg)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
        for base, prefix in ((cache, "cache"), (out, "out")):
            for f in sorted(base.rglob("*.json")):
                if prefix == "cache" and not f.name.startswith(tuple(f"{n}__" for n in PUBLIC_SOURCES)):
                    continue  # 别的数据源下载的原始数据留在本机
                zf.write(f, f"{prefix}/{f.relative_to(base).as_posix()}")
    tmp.replace(dest)
    manifest["size_mb"] = round(dest.stat().st_size / 1e6, 1)
    return manifest


def read_manifest(cfg: Config) -> Optional[Dict[str, Any]]:
    path = snapshot_path(cfg)
    if not path.exists():
        return None
    with zipfile.ZipFile(path) as zf:
        return json.loads(zf.read(MANIFEST).decode("utf-8"))


def restore(cfg: Config, force: bool = False) -> Optional[Dict[str, Any]]:
    """装入快照。返回快照说明；没有快照或已有结果（且没加 force）时返回 None。

    结果（out/）整份换成快照的；缓存（cache/）只补本地没有的文件，不覆盖用户自己下载的更新数据。
    """
    path = snapshot_path(cfg)
    out = cfg.data_dir / "out"
    if not path.exists() or ((out / "run.json").exists() and not force):
        return None
    if force:  # 换掉旧结果，免得旧的个股文件混进来
        for f in list(out.glob("*.json")) + list((out / "stocks").glob("*.json")):
            f.unlink()
    data_dir = cfg.data_dir.resolve()
    with zipfile.ZipFile(path) as zf:
        manifest = json.loads(zf.read(MANIFEST).decode("utf-8"))
        for info in zf.infolist():
            name = info.filename
            if info.is_dir() or name == MANIFEST or not name.startswith(("cache/", "out/")):
                continue
            target = (cfg.data_dir / name).resolve()
            try:
                target.relative_to(data_dir)  # 防止压缩包里的路径跳出 data/
            except ValueError:
                continue
            if name.startswith("cache/") and target.exists():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(info))
    # 在结果里记下这是快照，看板顶部据此提示日期；用户自己 run 之后这个标记自然消失
    run_file = out / "run.json"
    run = json.loads(run_file.read_text(encoding="utf-8"))
    run["snapshot"] = manifest
    run_file.write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")
    return manifest
