"""策略可视化：A/H 股价值回归策略演示看板（visual-stock）。"""
import os
import sys
import warnings
from pathlib import Path

# AKShare 下载财报时用 tqdm 打印进度条，多线程下会刷屏。
# tqdm 在导入时读取这个环境变量，所以要在任何数据源导入之前设置。
os.environ.setdefault("TQDM_DISABLE", "1")

# macOS 自带的 Python 3.9 用 LibreSSL，urllib3 2.x 每次都会打一条英文警告。不影响联网，屏蔽掉免得吓到新用户。
warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")

__version__ = "0.3.0"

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


class TextEncodingError(ValueError):
    """用户手改的文本文件读不出来（不是 UTF-8，也不是中文 Windows 常见的 UTF-16、GBK）。"""


def text_encoding(path) -> str:
    """猜一个文本文件的编码：utf-8（含带 BOM 的）、utf-16、gb18030。都不像时抛 TextEncodingError。

    中文 Windows 上常见：记事本和 AI 一般存 UTF-8；PowerShell 5.1 的 `>` 和 Out-File 存 UTF-16，
    Set-Content 新建文件时存 GBK（系统的 ANSI 代码页）。GB18030 是 GBK 的扩展，能读 GBK。
    """
    data = Path(path).read_bytes()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return "utf-16"
    try:
        data.decode("utf-8-sig")
        return "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        data.decode("gb18030")
        return "gb18030"
    except UnicodeDecodeError:
        raise TextEncodingError(f"{Path(path).name} 不是 UTF-8 编码，读不出来。用记事本打开它，「另存为」时编码选 UTF-8。") from None


def read_user_text(path) -> str:
    """读用户或 AI 会手改的文件（配置、细筛状态、跟踪、原因卡）。不是 UTF-8 也尽量读出来，见 text_encoding。"""
    enc = text_encoding(path)
    return Path(path).read_bytes().decode("utf-8-sig" if enc == "utf-8" else enc)


def load_yaml(text: str):
    """读 YAML。和 yaml.safe_load 一样，只是 000333、00700 这类带前导零的数字保持原样的文字。

    YAML 默认把 000333 当八进制数（= 219），00700 当 448，股票代码不加引号就会悄悄变成别的股票。
    """
    import yaml

    return yaml.load(text, Loader=_code_loader())


def _code_loader():
    import re

    import yaml

    global _CODE_LOADER
    if _CODE_LOADER is None:
        class CodeLoader(yaml.SafeLoader):
            pass

        int_tag = "tag:yaml.org,2002:int"
        CodeLoader.yaml_implicit_resolvers = {
            k: [(tag, rx) for tag, rx in v if tag != int_tag] for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()}
        CodeLoader.add_implicit_resolver(int_tag, re.compile(r"^[-+]?(?:0|[1-9][0-9_]*)$"), list("-+0123456789"))
        _CODE_LOADER = CodeLoader
    return _CODE_LOADER


_CODE_LOADER = None
