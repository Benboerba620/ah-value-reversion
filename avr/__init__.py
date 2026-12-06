"""A/H 股价值回归看板（ah-value-reversion）。"""
import os

# AKShare 下载财报时用 tqdm 打印进度条，多线程下会刷屏。
# tqdm 在导入时读取这个环境变量，所以要在任何数据源导入之前设置。
os.environ.setdefault("TQDM_DISABLE", "1")

__version__ = "0.1.0"
