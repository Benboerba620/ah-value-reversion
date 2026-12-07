"""接入 AI Workspace Hub 的模式。

价值回归装在 Hub 工作区里时（Hub 安装说明 Step 6.5 把它放在 <工作区>/tools/value-reversion），
假设只写在 Hub 的 hypothesis/，不写这里的 tracking/。规则正本：Hub 的 system/integrations/object-model.md「公司视图和信号」。

怎么判断接入了 Hub：
1. settings.yaml 里写了 hub_workspace: <Hub 工作区路径>（价值回归装在别处、用 HUB_AVR_DIR 指过去时写这一项）；
2. 没写时，本项目在 <某文件夹>/tools/value-reversion，且 <某文件夹>/workspace/workspace-config.md 存在。
单独使用时两条都不满足，一切照旧。
"""
from pathlib import Path
from typing import Optional, Tuple

HUB_URL = "http://127.0.0.1:3000/"


def _is_hub(path: Path) -> bool:
    return (path / "workspace" / "workspace-config.md").is_file()


def locate(cfg) -> Tuple[Optional[Path], str]:
    """返回 (Hub 工作区路径或 None, 问题说明)。问题说明非空表示 hub_workspace 写了但不对。"""
    explicit = cfg.settings.get("hub_workspace")
    if explicit:
        path = Path(str(explicit)).expanduser()
        if not path.is_absolute():
            path = (cfg.root / path).resolve()
        if _is_hub(path):
            return path, ""
        return None, f"settings.hub_workspace = {explicit!r} 不是 Hub 工作区（找不到 workspace/workspace-config.md）"
    root = Path(cfg.root).resolve()
    if root.name == "value-reversion" and root.parent.name == "tools" and _is_hub(root.parent.parent):
        return root.parent.parent, ""
    return None, ""


def own_topics(topics) -> list:
    """tracking/ 里用户自己写的跟踪（不算示例）。"""
    return [t for t in topics if not t.get("example")]
