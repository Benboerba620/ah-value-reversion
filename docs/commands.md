# 命令参考（给想自己敲命令的人）

不想敲命令的话，这些事都可以直接用大白话交给你的 AI，见 [README](../README.md)。

## 不用 AI 的安装

Windows：开始菜单搜「PowerShell」打开，粘贴回车：

```powershell
irm https://raw.githubusercontent.com/Benboerba620/visual-stock/main/install.ps1 | iex
```

或者在 GitHub 页面点绿色「Code」→「Download ZIP」，解压后双击 `install.bat`。

国内不开代理时，上面这行命令可能卡住：它要先从 raw.githubusercontent.com 下载脚本，这个地址国内时好时坏。卡住了按 Ctrl+C 停掉，改用下载 ZIP 的办法；装了 git 的，也可以 `git clone https://github.com/Benboerba620/visual-stock.git` 后双击里面的 `install.bat`。

Mac / Linux：打开「终端」，粘贴回车：

```bash
curl -fsSL https://raw.githubusercontent.com/Benboerba620/visual-stock/main/install.sh | bash
```

安装脚本做的事：没有 Python 时帮你装（Windows 用系统自带的 winget；Mac 会提示你装）→ 下载项目到当前文件夹下的 `visual-stock` → 建独立的 Python 环境 `.venv`（不影响电脑上的其他软件）→ 装依赖（默认源失败自动换清华镜像）→ 检查 → 装入项目自带的数据快照（350 只的真实结果；快照缺失时现取 20 家典型公司，再取不到才生成虚构公司的演示结果）→ 打开看板。不想最后自动打开看板：Mac 加 `--no-serve`，Windows 先运行 `$env:AVR_NO_SERVE = "1"`。

## 日常命令

在项目文件夹里运行。Windows 用 `.\avr.bat`，Mac / Linux 用 `./avr.sh`；自己建 Python 环境的，换成 `python -m avr`。

| 想做的 | 命令（以 Mac 为例） |
|---|---|
| 打开看板（有真实结果看真实的，没有就看演示） | `./avr.sh`（Windows 双击 `avr.bat`，Mac 也可以双击 `avr.command`） |
| 用最新数据重跑完整股票池（快照里没过期的数据接着用：约 5 分钟；每年新年报出来后第一次要补下年报，约 35 分钟；同一天再跑约 10 秒） | `./avr.sh run` |
| 每天更新一次（完整股票池 + 列出今天的跟踪，结果追加进 `data/daily.log`） | `./avr.sh daily` |
| 设成每个工作日 18:30 自动更新（`--at 19:00` 改时间；Mac 睡着错过的醒来补跑，电脑关机不跑） | `./avr.sh daily --schedule` |
| 取消自动更新 | `./avr.sh daily --unschedule` |
| 只跑 20 家典型公司（名单在 `config/settings.yaml` 的 `sample`） | `./avr.sh run --sample` |
| 换回项目自带的数据快照 | `./avr.sh snapshot --force` |
| 先试股票池前 20 只 | `./avr.sh run --limit 20` |
| 没网时看虚构公司演示 | `./avr.sh demo`，再 `./avr.sh serve --demo --open` |
| 列出今天该扫描的跟踪（写进 `tracking/_scan.md`；开了每天检查时，确认可买的股票每天都列） | `./avr.sh track` |
| 只跑指定股票 | `./avr.sh run --symbols 600519 00700` |
| 改完规则后检查 | `./avr.sh check` |
| 全股票池回测：每一只都按规则回放，结果写进 `data/out/backtest.csv`（第一次要下载每只的行情，比较慢） | `./avr.sh backtest`（试跑加 `--limit 20`） |
| 看某只股票从各数据源取到了什么 | `./avr.sh probe 600519`（加 `--no-cache` 不用缓存） |
| 换端口 | `./avr.sh serve --port 8766` |
| 跑测试 | `.venv/bin/python -m pip install -r requirements-dev.txt`，然后 `.venv/bin/python -m pytest -q` |

## 文件在哪

| 文件 | 管什么 |
|---|---|
| `config/rules.yaml` | 所有筛选和网格的门槛，每项上面有中文注释 |
| `config/decisions.yaml` | 细筛：你标的「研究中」「确认可买」，决定建议仓位 |
| `config/settings.yaml` | 股票池（中证指数代码）、数据源顺序、缓存时间、端口 |
| `data/custom/` | 放你自己的 CSV 数据，格式见 `avr/sources/csv_source.py` 开头 |
| `data/cache/` | 下载缓存，删掉会重新下载 |
| `reasons/` | AI 写的原因卡；`demo/reasons/` 是演示用的虚构卡 |
| `tracking/` | 你的跟踪（假设和证据），格式见 `avr/tracking.py` 开头；`example-*.md` 是示例 |
| `avr/rules/TEMPLATE.py` | 新筛选规则的模板 |
| `avr/sources/TEMPLATE.py` | 新数据源的模板；数据格式约定在 `avr/sources/base.py` 开头 |
| `AGENTS.md` | 写给 AI 的做法说明 |

## 卸载

设过每天自动更新的，先运行 `daily --unschedule` 取消（定时任务记在系统里，不在项目文件夹里）。然后删掉整个项目文件夹。安装脚本没有改动系统里的其他东西（Windows 上如果是它用 winget 装的 Python，可以在「设置 → 应用」里卸载）。
