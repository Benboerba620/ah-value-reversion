<div align="center">

# A/H 股价值回归看板

**找出估值处于自身历史低位、现金流健康的 A 股和港股，让 AI 查清「为什么便宜」，再用网格分批买入的规则回放过去几年的表现。**

免费数据 · 不用注册 · 规则全在一个配置文件里 · 你的 AI 能直接帮你改

[![CI](https://github.com/Benboerba620/ah-value-reversion/actions/workflows/ci.yml/badge.svg)](https://github.com/Benboerba620/ah-value-reversion/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

</div>

> ⚠️ 这是一套均值回归策略的**方法演示**，不是投资建议。免费数据可能有缺漏和误差，回放结果不代表未来。

---

## 它做什么

五步，像一个漏斗：

| 步骤 | 做什么 | 默认规则（都能改） |
|---|---|---|
| 1. 估值信号 | 当前 PB 或 PE 在自身过去 10 年里处于多低的位置 | 分位 ≤ 10%；周期股只看 PB；历史不足 5 年的不看 |
| 2. 行业适用 | 排除现金流规则不适用的行业 | 排除金融（银行、保险、券商、交易所等）和地产 |
| 3. 现金流 | 挡住「便宜是因为真不行了」的价值陷阱 | 近 5 年经营现金流年年为正；自由现金流至少 4 年为正；累计自由现金流 ÷ 累计净利润 ≥ 0.6；净负债 ÷ 经营现金流 ≤ 3 倍 |
| 4. AI 查原因 | 你的 AI 上网查清便宜的原因，判断是暂时性还是结构性，写成带出处的「原因卡」 | 每条依据必须有标题、链接、发布日期 |
| 5. 网格回放和监控 | 按规则回放过去 5 年：信号出现买第一格，每跌一段加一格，估值回到中位数卖出，基本面变坏停止加格 | 每跌 8% 加一格，最多 5 格；分位回到 50% 卖出；止损 30% |

回放怎么避免「事后诸葛亮」：每一天只用当天以前的估值历史算分位；只用当天已经公布的年报判断现金流；收盘后才出信号，下一个交易日开盘成交。

## 安装（三选一）

**方法 1：让你的 AI 装。** 对 Claude Code、Codex、Cursor 等说：

> 帮我安装 https://github.com/Benboerba620/ah-value-reversion

AI 会按 [INSTALL-FOR-AI.md](INSTALL-FOR-AI.md) 装好、检查，再把看板打开给你。

**方法 2：一行命令。**

Windows：开始菜单搜「PowerShell」打开，粘贴回车：

```powershell
irm https://raw.githubusercontent.com/Benboerba620/ah-value-reversion/main/install.ps1 | iex
```

Mac：打开「终端」，粘贴回车：

```bash
curl -fsSL https://raw.githubusercontent.com/Benboerba620/ah-value-reversion/main/install.sh | bash
```

**方法 3：下载压缩包（Windows）。** 本页右上角绿色「Code」→「Download ZIP」，解压后双击 `install.bat`。

三种方法做的是同一件事：没有 Python 时帮你装（Windows 用系统自带的 winget；Mac 会提示你装）→ 下载项目 → 在项目文件夹里建一个独立的 Python 环境（`.venv`，不影响电脑上的其他软件）→ 装依赖 → 检查 → 用 12 家**虚构公司**生成演示结果 → 浏览器打开 <http://127.0.0.1:8765/>。第一次约 2~5 分钟，项目装在你运行命令时所在的文件夹下的 `ah-value-reversion` 里。卸载：删掉这个文件夹。

演示数据每家公司对应一种情况（便宜且现金流好、便宜但现金流差、周期股、银行、新股……），方便看清每一步在做什么。

## 用真实数据跑

在项目文件夹里：

| 想做的 | Windows | Mac / Linux |
|---|---|---|
| 打开看板 | 双击 `avr.bat` | `./avr.sh` |
| 先试 20 只 | `.\avr.bat run --limit 20` | `./avr.sh run --limit 20` |
| 跑完整股票池（沪深300 + 港股通50，第一次约 15~20 分钟） | `.\avr.bat run` | `./avr.sh run` |
| 只跑指定股票 | `.\avr.bat run --symbols 600519 00700` | `./avr.sh run --symbols 600519 00700` |
| 改完规则后检查 | `.\avr.bat check` | `./avr.sh check` |

- 数据会缓存在 `data/cache/`，再跑会快很多。删掉这个文件夹就会重新下载。
- 换股票池：改 `config/settings.yaml` 的 `universe`（中证指数代码，例如 `000905` 中证500、`930930` 港股综合）。
- 自己装 Python 环境的，`avr.bat` / `avr.sh` 换成 `python -m avr` 即可，下文也这样写。

## 让你的 AI 帮你

项目里有 `AGENTS.md`（`CLAUDE.md` 指向它），Claude Code、Codex、Cursor 等打开项目就能读到做法。你只要说人话：

| 你想做的 | 对 AI 说 |
|---|---|
| 查「为什么便宜」 | 「打开 reasons/_queue.md，把名单上的股票逐只查完，写成原因卡。」 |
| 改规则 | 「把估值门槛改成 20% 分位，现金流只要求 3 年为正，改完检查并重跑。」 |
| 加一步筛选 | 「再加一步：股息率大于 3% 的才留下。」 |
| 接自己的数据 | 「我有 tushare 的 token，加一个 tushare 数据源，估值优先用它。」 |
| 用自己的表格 | 「我有一份估值历史的 Excel，帮我放进 data/custom/ 让程序用上。」 |

AI 改完会跑检查和测试；配置写错时会直接告诉你是哪一项、哪里不对。

## 数据从哪来

默认全部用 [AKShare](https://github.com/akfamily/akshare)（免费、MIT 许可、不用注册）：

| 数据 | 来源 |
|---|---|
| 股票池 | 中证指数官网成分股 |
| 10 年 PB / PE 历史 | 百度股市通（大约每周一个点） |
| 日线行情（前复权） | 新浪财经 |
| 年报（现金流、利润、负债） | 东方财富 |
| 行业 | A 股巨潮资讯（中证行业分类），港股东方财富 |

数据源按 `config/settings.yaml` 的 `sources` 顺序尝试，前一个取不到就换下一个。联网数据源的结果会缓存，本地 CSV 每次直接读，改了马上生效。加新数据源有两种方式：

- **放文件**：CSV 放进 `data/custom/`，格式见 `avr/sources/csv_source.py` 开头。
- **写接口**：复制 `avr/sources/TEMPLATE.py`，格式约定见 `avr/sources/base.py`。

`./avr.sh probe 600519`（Windows：`.\avr.bat probe 600519`）可以看到每项数据是哪个数据源给的。

## 局限

- 免费接口偶尔改格式或限流。哪个接口坏了，只要改 `avr/sources/akshare_source.py` 里对应的函数。
- 估值历史最多约 10 年。回放用前复权价格（涨跌里已含分红再投入），不计交易费用和停牌。
- 很多公司账面价值逐年累积、PB 十年来整体下移，所以 PB 分位偏低的股票会比较多（2026 年 12 月实测沪深300+港股通50 里约三分之一 PB 在 10% 分位以下）。后面的现金流和 AI 原因两步就是用来筛掉这类「看起来便宜」的。
- 股票池用的是**现在**的指数成分股，回放会高估历史表现（已退市、被调出的公司不在里面）。
- 港股年报没有公告日，按财年结束后 120 天才可用估算（可在 `rules.yaml` 改）。

## 目录

```
config/      rules.yaml（所有门槛）· settings.yaml（股票池、数据源、端口）
avr/         程序：pipeline 流程 · rules 筛选规则 · sources 数据源 · strategy 网格回放
web/         看板网页（只读）
reasons/     原因卡；demo/reasons/ 是演示用的虚构卡
tests/       测试（.venv 里运行 python -m pytest -q，先 pip install -r requirements-dev.txt）
```

## 致谢

- [AKShare](https://github.com/akfamily/akshare)：免费金融数据接口
- [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts)：图表（Apache 2.0）

MIT License
