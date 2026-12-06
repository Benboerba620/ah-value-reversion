<div align="center">

# A/H 股价值回归看板

**找出估值跌到自身历史低位、现金流还健康的 A 股和港股，让 AI 查清「为什么便宜」，再按网格分批买入的规则回放过去几年的表现。**

免费数据 · 不用注册 · 不用写代码，跟你的 AI 说人话就能装、能改

[![CI](https://github.com/Benboerba620/ah-value-reversion/actions/workflows/ci.yml/badge.svg)](https://github.com/Benboerba620/ah-value-reversion/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[新手手册](#新手手册) · [它怎么工作](#它怎么工作) · [常见问题](#常见问题) · [命令参考](docs/commands.md)

![新手指引：对 AI 说一句话 → 看板自动打开 → 看每只股票卡在哪一步 → 个股的估值走廊和网格回放 → AI 写原因卡 → 跟 AI 说怎么改规则](docs/demo.gif)

<sub>看板画面是演示数据（12 家虚构公司）的真实截图，第一帧对话是示意。动图由 <a href="docs/gen_demo_gif.py">docs/gen_demo_gif.py</a> 生成。</sub>

</div>

> ⚠️ 这是一套均值回归策略的**方法演示**，不是投资建议。免费数据可能有缺漏和误差，回放结果不代表未来。

---

## 新手手册

你需要一个能在电脑上运行命令的 AI，比如 Claude Code、Codex、Cursor。Windows 和 Mac 都可以，电脑上不用提前装别的。

### 1. 安装：对 AI 说一句话

> 帮我安装 https://github.com/Benboerba620/ah-value-reversion

AI 会自己准备 Python 环境、下载项目、安装、检查，最后在浏览器里打开看板。第一次大约 2~5 分钟。中途如果电脑弹窗让你确认安装什么（比如 Mac 的「命令行开发者工具」），点同意就行。

没有这样的 AI 也能装：Windows 下载 ZIP 解压后双击 `install.bat`，或者用一行命令，见[命令参考](docs/commands.md)。

### 2. 先看演示，看懂每一步

装好后看到的是 12 家**虚构公司**。每家对应一种情况：便宜且现金流好、便宜但现金流差、周期股、银行、上市不满 5 年……用来看清每一步筛掉了谁、为什么。

看板有这几页：

| 页面 | 看什么 |
|---|---|
| 总览 | 股票池经过每一步还剩多少只；最后留下的按打分排序 |
| 全部股票 | 每只股票过了哪几步、卡在哪一步、原因是什么 |
| 个股详情 | 估值在自身历史里的位置；按规则回放过去 5 年的买卖点；现在该盯什么 |
| 原因卡 | AI 查到的「为什么便宜」，每条都有出处 |
| 规则 | 现在用的全部门槛 |
| 说明 | 每一步的含义和局限 |

以后想再打开看板：Windows 双击项目文件夹里的 `avr.bat`，Mac 双击 `avr.command`，或者直接跟 AI 说「打开看板」。

### 3. 换成真实的 A 股和港股

> 用真实数据先跑 20 只试试

大约 1 分钟。没问题再说：

> 跑完整股票池

默认是沪深300 + 港股通50 共 350 只，第一次要下载数据，约 15~20 分钟；之后有缓存，约 1 分钟。想换股票池，比如中证500，也直接跟 AI 说。

### 4. 让 AI 查「为什么便宜」

> 把通过筛选、还没有原因卡的股票逐只查清楚为什么便宜，写成原因卡

AI 会上网查公告、财报和新闻，判断便宜的原因是**暂时性**的（比如一次性亏损、行业短期低谷）、**结构性**的（比如需求永久萎缩），还是**看不清**。每条依据都要写标题、链接和日期，找不到出处的不写。查完看板会更新，判断为暂时性的排序会靠前。

### 5. 按你的想法改规则

规则都可以改，不用懂代码，直接说：

| 你想做的 | 对 AI 说 |
|---|---|
| 放宽估值门槛 | 「把估值门槛改成 20% 分位，改完重跑。」 |
| 调现金流要求 | 「现金流只要求近 3 年为正。」 |
| 调网格 | 「每跌 10% 加一格，最多 4 格，止损改成 25%。」 |
| 加一步筛选 | 「再加一步：股息率大于 3% 的才留下。」 |
| 接自己的数据 | 「我有 tushare 的 token，加一个 tushare 数据源，估值优先用它。」 |
| 用自己的表格 | 「我有一份估值历史的 Excel，帮我接进来。」 |

AI 会按项目里写给它的说明（[AGENTS.md](AGENTS.md)）去改。改错了程序会用中文指出是哪一项、哪里不对，AI 会自己修。

---

## 它怎么工作

一句话：免费数据进来，经过几步筛选，结果画在看板上；你的 AI 负责查原因和改规则。

```mermaid
flowchart LR
  A["📥 免费数据<br/>估值历史、行情、年报"] --> B["🔎 筛选<br/>估值低 → 行业 → 现金流"]
  B --> C["📊 看板<br/>结果、回放、监控"]
  C --> D["🤖 你的 AI<br/>查原因、改规则"]
  D -. 写原因卡 / 改门槛 .-> B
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
| 年报（现金流、利润、负债） | 东方财富 |
| 行业 | A 股巨潮资讯（中证行业分类），港股东方财富 |

---

## 常见问题

**装不上怎么办？**
把屏幕上的报错原样发给你的 AI，它会按 [INSTALL-FOR-AI.md](INSTALL-FOR-AI.md) 里的常见情况处理。最常见的是连不上 GitHub（网络问题，挂代理或手动下载 ZIP）和电脑没有 Python（Windows 会自动装；Mac 按弹窗装苹果的开发工具）。

**会不会动我电脑上的其他东西？**
不会。所有东西都装在项目文件夹里，包括独立的 Python 环境。卸载就是删掉这个文件夹。

**它会帮我自动交易吗？**
不会。它只筛选、回放、展示，不连接任何券商账户。

**数据多久更新一次？**
每次跑都会取最新数据；估值和行情缓存 20 小时，年报缓存 7 天。想每天自动更新，可以让 AI 帮你设一个每天收盘后运行的定时任务。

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
