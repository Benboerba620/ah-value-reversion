"""策略可视化：A/H 股价值回归策略演示看板（strategy-visualizer）。"""
import os
import sys
import warnings
from pathlib import Path

# AKShare 下载财报时用 tqdm 打印进度条，多线程下会刷屏。
# tqdm 在导入时读取这个环境变量，所以要在任何数据源导入之前设置。
os.environ.setdefault("TQDM_DISABLE", "1")

# macOS 自带的 Python 3.9 用 LibreSSL，urllib3 2.x 每次都会打一条英文警告。不影响联网，屏蔽掉免得吓到新用户。
warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")

__version__ = "0.2.4"

_ROOT = Path(__file__).resolve().parents[1]


def command(rest: str = "") -> str:
    """提示用户时该写的命令。用一键安装（项目里的 .venv）运行时写 ./avr.sh 或 .\\avr.bat，否则写 python -m avr。"""
    try:
        in_venv = Path(sys.prefix).resolve() == (_ROOT / ".venv").resolve()
    except OSError:
        in_venv = False
    if in_venv:
        base = ".\\avr.bat" if os.name == "nt" else "./avr.sh"
    else:
        base = "python -m avr"
    return f"{base} {rest}".strip()
