"""接入 Hub 模式：装在 Hub 工作区里自动认出；单独用时一切照旧；hub_workspace 写错要报出来。"""
from pathlib import Path
from types import SimpleNamespace

from avr.hub import locate, own_topics


def _hub(path: Path) -> Path:
    (path / "workspace").mkdir(parents=True)
    (path / "workspace" / "workspace-config.md").write_text("# hub\n", encoding="utf-8")
    return path


def test_standalone_is_not_hub(tmp_path):
    cfg = SimpleNamespace(root=tmp_path / "ah-value-reversion", settings={})
    assert locate(cfg) == (None, "")


def test_inside_hub_workspace_is_detected(tmp_path):
    ws = _hub(tmp_path / "ws")
    root = ws / "tools" / "value-reversion"
    root.mkdir(parents=True)
    hub, problem = locate(SimpleNamespace(root=root, settings={}))
    assert hub == ws.resolve() and problem == ""


def test_tools_folder_without_hub_is_not_hub(tmp_path):
    root = tmp_path / "x" / "tools" / "value-reversion"
    root.mkdir(parents=True)
    assert locate(SimpleNamespace(root=root, settings={})) == (None, "")


def test_explicit_hub_workspace(tmp_path):
    ws = _hub(tmp_path / "ws")
    root = tmp_path / "elsewhere"
    root.mkdir()
    assert locate(SimpleNamespace(root=root, settings={"hub_workspace": str(ws)}))[0] == ws
    hub, problem = locate(SimpleNamespace(root=root, settings={"hub_workspace": str(tmp_path / "nope")}))
    assert hub is None and "不是 Hub 工作区" in problem


def test_own_topics_skips_examples():
    assert [t["id"] for t in own_topics([{"id": "a", "example": True}, {"id": "b", "example": False}])] == ["b"]


def test_settings_accepts_optional_hub_workspace(tmp_path):
    import shutil

    from avr import config

    cdir = tmp_path / "config"
    shutil.copytree(config.CONFIG_DIR, cdir)
    text = (cdir / "settings.yaml").read_text(encoding="utf-8")
    (cdir / "settings.yaml").write_text(text + "\nhub_workspace: ~/ws\n", encoding="utf-8")
    assert config.load(cdir).settings["hub_workspace"] == "~/ws"
