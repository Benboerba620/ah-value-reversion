# 原因卡

每只通过筛选的股票一张卡：`reasons/<代码>.md`，例如 `reasons/600519.SH.md`。

- 程序每次运行后，把还没有卡（或卡已超过 90 天）的股票写进 `reasons/_queue.md`。
- 让你的 AI 打开 `_queue.md` 照做：上网查清楚为什么便宜，按格式写卡，每条依据带标题、链接和发布日期。
- 格式见 `avr/reasons.py` 开头；写完跑 `python -m avr check` 检查。
- 演示用的虚构卡在 `demo/reasons/`。
