<div align="center">

# A/H 股价值回归看板

**找出估值跌到自身历史低位、现金流还健康的 A 股和港股，用 PE–ROIC 四象限和 PB 十年区间看清谁又便宜又能赚钱，让 AI 查清「为什么便宜」，再写下自己的假设持续跟踪。**

免费数据（非实时）· 不用注册 · 不用写代码，跟你的 AI 说人话就能装、能改

[![CI](https://github.com/Benboerba620/ah-value-reversion/actions/workflows/ci.yml/badge.svg)](https://github.com/Benboerba620/ah-value-reversion/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[新手手册](#新手手册) · [它怎么工作](#它怎么工作) · [常见问题](#常见问题) · [命令参考](docs/commands.md)

![新手指引：对 AI 说一句话 → 看板自动打开，PE–ROIC 四象限 → 每只股票走到哪一步 → 个股的估值走廊和 10 年区间 → AI 写原因卡 → 写下假设持续跟踪 → 跟 AI 说怎么改规则](docs/demo.gif)

<sub>看板画面是项目自带数据快照的截图（350 只真实数据，2026-12-06），第一帧对话是示意。动图由 <a href="docs/gen_demo_gif.py">docs/gen_demo_gif.py</a> 生成。</sub>

</div>

> ⚠️ 这是一套均值回归策略的**方法演示**，不是投资建议。免费数据可能有缺漏和误差，回放结果不代表未来。
>
> 📡 **数据不是实时的。** 默认数据源是免费的 [AKShare](https://github.com/akfamily/akshare)：行情是每天收盘价，估值历史大约每周一个点，年报按公布时间更新。需要更及时或更稳定的数据，可以自己购买数据服务（见[数据从哪来](#数据从哪来)）：A 股推荐 [Tushare](https://tushare.pro)（几百元一年，项目已内置，设好 token 就能用，A 股估值变成每个交易日一个点），港股、美股等海外市场推荐 [Longbridge 长桥](https://open.longbridge.com)（免费注册）。

---

## 新手手册

你需要一个能在电脑上运行命令的 AI，比如 Claude Code、Codex、Cursor。Windows 和 Mac 都可以，电脑上不用提前装别的。

### 1. 安装：对 AI 说一句话

> 帮我安装 https://github.com/Benboerba620/ah-value-reversion

AI 会自己准备 Python 环境、下载项目、安装、检查，装入项目自带的数据快照，最后在浏览器里打开看板。第一次大约 3~6 分钟。中途如果电脑弹窗让你确认安装什么（比如 Mac 的「命令行开发者工具」），点同意就行。

没有这样的 AI 也能装：Windows 下载 ZIP 解压后双击 `install.bat`，或者用一行命令，见[命令参考](docs/commands.md)。

### 2. 先看自带的数据快照，看懂每一步

项目里自带一份**真实数据快照**（`snapshot/data-snapshot.zip`）：沪深300 + 港股通50 共 350 只，用 AKShare 免费数据跑好的完整结果。装好就能看，不用等下载。看板顶部会标出「数据快照」和日期。

看板有这几页：

| 页面 | 看什么 |
|---|---|
| 总览 · 筛选结果 | 关键数字、筛选漏斗、通过筛选的股票卡片 |
| 总览 · 估值地图 | **四象限图**（横轴可切换 PE 或 PB，纵轴 ROIC）：越往左越便宜，越往上越能赚钱，左上角是又便宜、回报又高的；**PB 十年区间**：每只股票现在的 PB 在自己 10 年最低到最高之间的位置 |
| 全部股票 | 每只走到第几步、卡在哪一步、为什么；估值分位和 ROIC 的小条 |
| 个股详情 | 估值走廊（10%~90% 分位的带子）和 10 年区间；ROIC 逐年；现金流；按规则回放过去 5 年的买卖点和每一轮赚亏；监控灯；「如果今天开始」的价位标尺 |
| 原因卡 | AI 查到的「为什么便宜」，每条都有出处 |
| 跟踪 | 你自己的研究：假设、怎么验证、什么情况说明想错了，证据按时间画在线上 |
| 规则 | 每一关的门槛，用大白话和示意图讲；每条下面有一句可以直接复制给 AI 的改法 |
| 说明 | 每一步的含义、ROIC 怎么算、局限 |

以后想再打开看板：Windows 双击项目文件夹里的 `avr.bat`，Mac 双击 `avr.command`，或者直接跟 AI 说「打开看板」。

### 3. 更新到最新数据

> 用最新数据重跑一遍

快照只在项目发新版本时更新，会过时，想看今天的估值就重跑。可以每天重跑：运行 `./avr.sh daily --schedule`，每个工作日 18:30 自动更新（Windows：`.\avr.bat daily --schedule`）。快照里的数据会接着用：年报下载后一直存着，只重新下载估值和行情，约 5 分钟。每年年报季（4~5 月）新年报出来后，第一次重跑会补下新年报，约 35 分钟。同一天再跑约 10 秒。

只想快速看几家：说「只跑 20 家典型公司」（茅台、美的、神华、中海油、腾讯、阿里巴巴等，名单在 `config/settings.yaml` 的 `sample`），约 1~3 分钟。想换股票池，比如中证500，也直接跟 AI 说。

### 4. 让 AI 查「为什么便宜」

> 把通过筛选、还没有原因卡的股票逐只查清楚为什么便宜，写成原因卡

AI 会上网查公告、财报和新闻，判断便宜的原因是**暂时性**的（比如一次性亏损、行业短期低谷）、**结构性**的（比如需求永久萎缩），还是**看不清**。每条依据都要写标题、链接和日期，找不到出处的不写。查完看板会更新，判断为暂时性的排序会靠前。

### 5. 写下自己的假设，持续跟踪

原因卡是 AI 的初步扫描。想继续研究某只股票或某个主题，开一份「跟踪」：

> 帮我给美的开一个跟踪，先提三条值得验证的假设，每条写清怎么验证、什么情况说明想错了

> 开一个主题跟踪：高股息央企能不能继续提高分红，关联神华、中海油、长江电力

之后让 AI 找证据，它会把公告、财报、新闻记进去，标明支持还是反对，看板上按时间画出来。假设成不成立由你定，AI 只记证据、遇到「想错了」的情况单独提醒你。想每天自动扫描：

> 把美的的跟踪改成每天扫描，再帮我设一个每天收盘后运行的定时任务

`tracking/` 里有两份示例（中海油、高股息央企），照着写就行。

### 6. 按你的想法改规则

规则都可以改，不用懂代码，直接说：

| 你想做的 | 对 AI 说 |
|---|---|
| 放宽估值门槛 | 「把估值门槛改成 20% 分位，改完重跑。」 |
| 调现金流要求 | 「现金流只要求近 3 年为正。」 |
| 调网格 | 「每跌 10% 加一格，最多 4 格，止损改成 25%。」 |
| 加一步筛选 | 「再加一步：股息率大于 3% 的才留下。」 |
| 接自己的数据 | 「我有 tushare 的 token，帮我启用项目里的 tushare 数据源。」 |
| 用自己的表格 | 「我有一份估值历史的 Excel，帮我接进来。」 |

AI 会按项目里写给它的说明（[AGENTS.md](AGENTS.md)）去改。改错了程序会用中文指出是哪一项、哪里不对，AI 会自己修。

---

## 它怎么工作

一句话：免费数据进来，经过几步筛选，结果画在看板上；你的 AI 负责查原因和改规则。

```mermaid
flowchart LR
  A["📥 免费数据<br/>估值历史、行情、年报"] --> B["🔎 筛选<br/>估值低 → 行业 → 现金流"]
  B --> C["📊 看板<br/>四象限、区间、回放、跟踪"]
  C --> D["🤖 你的 AI<br/>查原因、改规则"]
  D -. 写原因卡、跟踪 / 改门槛 .-> B
  classDef blue fill:#dbeafe,stroke:#1e40af,color:#1e40af
  classDef yellow fill:#fef3c7,stroke:#92400e,color:#92400e
  classDef green fill:#dcfce7,stroke:#166534,color:#166534
  classDef purple fill:#f3e8ff,stroke:#6b21a8,color:#6b21a8
  class A blue
  class B yellow
  class C green
  class D purple
```

完整流程：

```mermaid
flowchart TB
  P["股票池<br/>默认沪深300 + 港股通50"] --> V
  V{"① 估值够低吗？<br/>PB 或 PE 在自身近 10 年里 ≤ 10% 分位<br/>周期股只看 PB"} -->|是| S
  S{"② 行业适用吗？<br/>排除金融、地产"} -->|是| C
  C{"③ 现金流过关吗？<br/>近 5 年经营现金流都为正<br/>自由现金流至少 4 年为正、负债不过高"} -->|是| R
  R["④ 原因卡<br/>AI 上网查「为什么便宜」<br/>暂时性 / 结构性 / 看不清"] --> G
  G["⑤ 网格回放和监控<br/>信号出现买第一格，每跌 8% 加一格<br/>估值回到中位数卖出，基本面变坏停止加格"] --> W["📊 看板"]
  V -->|否| X["筛掉，并写明原因"]
  S -->|否| X
  C -->|否| X
  D["数据源<br/>先找你放的表格，没有再用 AKShare 免费接口<br/>下载过的存在本地"] -.-> V
  F["规则文件<br/>所有门槛都在这里，AI 帮你改"] -.-> V
  classDef blue fill:#dbeafe,stroke:#1e40af,color:#1e40af
  classDef yellow fill:#fef3c7,stroke:#92400e,color:#92400e,font-weight:bold
  classDef green fill:#dcfce7,stroke:#166534,color:#166534
  classDef purple fill:#f3e8ff,stroke:#6b21a8,color:#6b21a8
  classDef red fill:#fee2e2,stroke:#991b1b,color:#991b1b
  class P,D,F blue
  class V,S,C yellow
  class R purple
  class G,W green
  class X red
```

回放怎么避免「事后诸葛亮」：每一天只用当天以前的估值历史算分位，只用当天已经公布的年报判断现金流，收盘后出信号、下一个交易日开盘成交。

### 数据从哪来

默认全部用 [AKShare](https://github.com/akfamily/akshare)（免费、MIT 许可、不用注册）：

| 数据 | 来源 |
|---|---|
| 股票池 | 中证指数官网成分股 |
| 10 年 PB / PE 历史 | 百度股市通（大约每周一个点） |
| 日线行情（前复权） | 新浪财经 |
| 年报（现金流、利润、负债、股东权益，算 ROIC 也用它） | 东方财富 |
| 行业 | A 股巨潮资讯（中证行业分类），港股东方财富 |

**这些都不是实时数据。** 免费接口有延迟，偶尔限流或改格式；最新的 PB、PE 可能是几天前的点。用来看「估值在自己历史里的位置」够用，不适合盯盘和交易。

**想要更及时或更稳定的数据，可以自己购买：**

| 市场 | 推荐 | 费用 | 对 AI 说 |
|---|---|---|---|
| A 股 | [Tushare](https://tushare.pro) | 几百元一年 | 已内置。「我有 tushare 的 token，帮我启用项目里的 tushare 数据源。」 |
| 港股、美股等海外市场 | [Longbridge 长桥 OpenAPI](https://open.longbridge.com) | 免费注册 | 「我注册了长桥 OpenAPI，加一个长桥数据源，港股行情优先用它。」 |

Tushare 数据源已经写好（`avr/sources/tushare_source.py`）：提供 A 股逐日的 PE、PB 和前复权行情，港股、年报、行业仍由 AKShare 提供。启用方法写在那个文件开头：在项目根目录的 `.env` 文件里写一行 `TUSHARE_TOKEN=你的token`（不会提交到 git），再把 `config/settings.yaml` 的 `sources` 改成 `[csv, tushare, akshare]`。估值接口需要 Tushare 账户积分达到一定档位，以官网为准；权限不够时自动换回 AKShare。Tushare 也不是盘中实时数据，是每个交易日收盘后的数据。

其他数据服务由 AI 照 `avr/sources/TEMPLATE.py` 写一个新数据源，排在 AKShare 前面；新数据源取不到的数据仍然由 AKShare 补上。密钥放在环境变量里，不写进文件。也可以把自己整理的 Excel 存成 CSV 放进 `data/custom/`，不用写代码。

---

## 接进别的系统

**还没有自己的投研系统**：可以装 [AI Workspace Hub](https://github.com/Benboerba620/ai-workspace-hub)。它的安装步骤会把本项目装进工作区的 `tools/value-reversion/`，网页看板的「信号」页直接显示这里的筛选结果，点一只股票看它的持仓、假设和研究，也能跳回本看板看详情。装在 Hub 里时，假设写在 Hub 的 `hypothesis/`，本看板的「跟踪」页改成指向 Hub。

**已经有自己的投研系统**：本项目单独装好就行，你的系统按下面任一种方式读结果。对你的 AI 说「把 ah-value-reversion 的筛选结果接进我的系统」，它会照这里做。

| 方式 | 读什么 | 适合 |
|---|---|---|
| 读文件 | `data/out/run.json`：漏斗、通过的股票（`finalists`）、每只股票的估值分位、PE、PB、ROIC、综合分和排名；单只股票的完整结果在 `data/out/stocks/<代码>.json` | 不想多开一个服务 |
| 读接口 | 先运行 `./avr.sh serve`，再读 `http://127.0.0.1:8765/api/run` 和 `/api/stock/<代码>` | 系统本身是网页或跑在别的程序里 |

两种方式拿到的内容一样，都是只读的。股票代码写法是 `600036.SH`、`00700.HK`（港股 5 位）。想每天拿到新结果，用 `./avr.sh daily --schedule` 设成每个工作日自动更新。

---

## 常见问题

**装不上怎么办？**
把屏幕上的报错原样发给你的 AI，它会按 [INSTALL-FOR-AI.md](INSTALL-FOR-AI.md) 里的常见情况处理。最常见的是连不上 GitHub（网络问题，挂代理或手动下载 ZIP）和电脑没有 Python（Windows 会自动装；Mac 按弹窗装苹果的开发工具）。

**会不会动我电脑上的其他东西？**
不会。所有东西都装在项目文件夹里，包括独立的 Python 环境。卸载就是删掉这个文件夹。

**它会帮我自动交易吗？**
不会。它只筛选、回放、展示，不连接任何券商账户。

**ROIC 怎么算？**
（税前利润 + 利息支出）×（1 − 有效税率）÷（股东权益合计 + 有息负债），用最新一份已经公布的年报。银行、保险、券商不算。ROIC 只用来画图，不参与筛选和打分。

**没网的时候能看吗？**
能。没网时安装会改为生成 12 家虚构公司的演示结果；也可以跟 AI 说「打开演示看板」。

**数据多久更新一次？能每天刷新吗？**
能。项目自带的快照只在发新版本时更新；你自己每次运行 `run` 都会取最新数据，估值和行情存 20 小时，所以每天跑一次约 5 分钟。年报下载后一直存着，只有新一年的年报该出了才重新下载，一年大约一次，那次约 35 分钟。想每天自动更新，运行 `./avr.sh daily --schedule`（Windows：`.\avr.bat daily --schedule`），每个工作日 18:30 自动跑，结果记在 `data/daily.log`；电脑要开着，Mac 睡着时错过的醒来后补跑。取消：`daily --unschedule`。

**数据是实时的吗？**
不是。默认用免费的 AKShare，行情是每天收盘价，估值历史大约每周一个点。A 股推荐 Tushare（几百元一年，项目已内置，估值变成每个交易日一个点），港股、美股推荐 Longbridge 长桥（免费注册），做法见[数据从哪来](#数据从哪来)。

**结果靠谱吗？**
它是方法演示。已知的局限：

- 免费接口偶尔改格式或限流，某项数据可能临时取不到。
- 估值历史最多约 10 年；回放用前复权价格（含分红再投入），不计交易费用和停牌。
- 很多公司账面价值逐年累积，PB 十年来整体下移，所以 PB 分位偏低的股票偏多（2026 年 12 月实测沪深300 + 港股通50 里约三分之一在 10% 分位以下）。后面的现金流和原因卡两步就是用来筛掉这类「看起来便宜」的。
- 股票池用的是**现在**的指数成分股，已退市、被调出的公司不在里面，回放会高估历史表现。
- 港股年报没有公告日，按财年结束后 120 天才能用来估算。

**我想自己敲命令 / 改代码。**
见[命令参考](docs/commands.md)和写给 AI 的 [AGENTS.md](AGENTS.md)（目录结构、规则和数据源的模板都在里面）。

---

## 致谢

- [AKShare](https://github.com/akfamily/akshare)：免费金融数据接口
- [TradingView Lightweight Charts](https://github.com/tradingview/lightweight-charts)：图表（Apache 2.0）

MIT License
