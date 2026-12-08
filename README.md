<div align="center">

# 📊 策略可视化 · visual-stock

**把一套股票投资策略的「选股 → 细筛 → 买卖 → 回放」画在本地网页看板上**

内置「价值回归」案例：在 A 股和港股里，找出估值跌到自身历史低位、现金流和赚钱能力依然健康的公司

**不用写代码，装和改都跟 AI 说一句话 · 免费数据 · 不用注册 · 本地运行**

[![GitHub stars](https://img.shields.io/github/stars/Benboerba620/visual-stock?style=social)](https://github.com/Benboerba620/visual-stock/stargazers)
[![Release](https://img.shields.io/github/v/release/Benboerba620/visual-stock?color=256bd6&label=版本)](https://github.com/Benboerba620/visual-stock/releases)
[![CI](https://github.com/Benboerba620/visual-stock/actions/workflows/ci.yml/badge.svg)](https://github.com/Benboerba620/visual-stock/actions/workflows/ci.yml)
[![Platform](https://img.shields.io/badge/支持系统-Windows%20%7C%20macOS-1e293b)](#1-一句话安装)
[![Data](https://img.shields.io/badge/数据源-AKShare%20免费-15803d)](docs/advanced.md#数据从哪来)
[![License: MIT](https://img.shields.io/badge/License-MIT-green)](LICENSE)

[✨ 核心亮点](#为什么做这个) · [🗺️ 一张图看懂](#一张图看懂怎么工作) · [🚀 一句话安装](#1-一句话安装) · [🖥️ 看板预览](#2-看板上有什么) · [💬 平时怎么用](#3-平时怎么用对-ai-说人话就行) · [❓ 常见问题](#常见问题)

<p>⭐ <b>觉得「把策略画出来、用人话改规则」这个思路有用？欢迎顺手在右上角点个 Star</b><br/><sub>方便以后随时找回来，也能让更多不写代码的研究员和投资人看到它</sub></p>

<a id="demo"></a>
<a href="#demo">
  <img src="docs/demo.gif" width="860" alt="动态演示：一句话安装 → 350 只股票筛选漏斗 → 四象限估值地图 → 个股体检 → AI 原因卡、假设跟踪与 5 年网格回放 → 说人话改规则" />
</a>

<sub>第 1 幕为终端交互示意，其余 5 幕均为本地看板真实截图 · 由 <a href="docs/gen_demo_gif.py">docs/gen_demo_gif.py</a> 自动生成</sub>

</div>

> [!WARNING]
> 这是投资策略的**方法演示与可视化工具**，不构成任何投资建议，也不连接任何券商账户。默认数据来自免费公开接口的每日收盘数据，非盘中实时行情，可能存在延迟或误差。

---

## 为什么做这个

<table>
  <tr>
    <td width="50%" valign="top">
      <h3>🗣️ 零代码，说人话就能装、能改</h3>
      <p>不需要懂 Python 或量化代码。装项目、换股票池、调估值门槛、甚至从头设计自己的策略，直接用大白话告诉你的 AI（Claude Code / Codex / Cursor）就行。</p>
    </td>
    <td width="50%" valign="top">
      <h3>⚡ 开箱即看 350 只真实结果</h3>
      <p>自带「沪深300 + 港股通50」共 <b>350 只</b>股票的真实数据快照，装好打开网页就能直接看漏斗、估值地图和过去 5 年的买卖回放，不用苦等下载。</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <h3>🧭 粗筛靠程序，拍板永远归你</h3>
      <p>客观门槛（估值分位、行业、现金流、ROIC）交给程序批量过滤；主观判断（为什么便宜、壁垒变强还是变弱）由 AI 查资料、建假设，最终由你定状态。</p>
    </td>
    <td width="50%" valign="top">
      <h3>🔒 免费数据，全部跑在自己电脑上</h3>
      <p>默认使用免费开源的 AKShare，不用注册、不用买 API Key。所有数据和研究记录都在本地文件夹里，不想用了删掉文件夹即可。</p>
    </td>
  </tr>
</table>

---

## 一张图看懂怎么工作

```mermaid
flowchart LR
    A["📥 免费数据 / 股票池<br/>沪深300 + 港股通50<br/>共 350 只"] --> B["⚙️ 4 关客观粗筛<br/>估值 · 行业 · 现金流 · ROIC<br/>实测留 28 只"]
    B --> C["🧠 AI 细筛 + 你拍板<br/>查原因 · 提假设 · 盯证据<br/>观察池 → 研究中 → 确认可买"]
    C --> D["📊 本地可视化看板<br/>估值地图 · 10年走廊<br/>5年网格回放 · 每日提醒"]

    style A fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a
    style B fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#78350f
    style C fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    style D fill:#f3e8ff,stroke:#7c3aed,stroke-width:2px,color:#4c1d95
```

### 内置「价值回归」筛选漏斗（2026-12-07 快照实测）

| 关卡 | 筛选条件（每个数字都能对 AI 说一句话改） | 通过数量 | 占比 |
|---|---|---:|---|
| 起始股票池 | 沪深300（300 只）+ 港股通50（50 只） | **350 只** | `████████████████████` 100% |
| ① 估值够低 | PE 或 PB 处于自身 10 年最便宜的 **10% 分位**以内（周期股只看 PB） | **136 只** | `████████░░░░░░░░░░░░` 39% |
| ② 行业适用 | 排除银行、保险、券商、地产（现金流口径不同） | **107 只** | `██████░░░░░░░░░░░░░░` 31% |
| ③ 现金流过关 | 近 5 年经营现金流全为正，利润 6 成以上变成自由现金流，净负债可控 | **36 只** | `██░░░░░░░░░░░░░░░░░░` 10% |
| ④ 赚钱稳定 | 最近 5 个财年至少 4 年 **ROIC ≥ 8%** | **28 只** | `█▌░░░░░░░░░░░░░░░░░░` 8% |

> 通过粗筛后进入**细筛三步**：AI 查「为什么便宜」写原因卡 → 你决定给哪只开跟踪、写下要验证的假设 → 你把状态标成「研究中」或「确认可买」（对应 2% / 5% / 10% 三档参考仓位）。

<details>
<summary>🖼️ <b>展开长图：一套策略的五个部分（选股 · 买入 · 仓位 · 应对 · 风控，适合保存或转发）</b></summary>

<br/>

<div align="center">
  <img src="docs/strategy-five-parts.png" width="540" alt="一套策略的五个部分：选股、买入、仓位、应对、风控" />
</div>

</details>

---

## 1. 一句话安装

你需要一个能在电脑上干活的 AI 工具（**Claude Code**、**Codex**、**Cursor** 都可以，Windows 和 Mac 都支持）。

复制下面这句话发给它（点代码框右上角即可一键复制）：

```text
帮我安装 https://github.com/Benboerba620/visual-stock
```

- ⏱️ 第一次安装大约 **3~6 分钟**。中途如果电脑弹窗问要不要安装开发工具或 Python，点同意即可。
- 🎉 装好后浏览器会自动打开本地看板，里面已经有 350 只股票的真实快照结果，立刻可看。

> [!TIP]
> **装好后，建议立刻给看板加个浏览器书签**
>
> 看板地址固定为 **`http://127.0.0.1:8765/`**（Windows 按 `Ctrl + D`，Mac 按 `⌘ + D`）。

<details>
<summary>🔄 <b>下次书签打不开？3 种方式随时重新打开看板</b></summary>

<br/>

书签显示「无法访问此网站」，说明本地看板服务没在运行。任选一种方式启动即可：

- **Mac**：双击项目文件夹里的 `avr.command`
- **Windows**：双击项目文件夹里的 `avr.bat`
- **任意系统**：直接对你的 AI 说「打开看板」

双击后会弹出一个命令行窗口，浏览器也会自动打开网页。**浏览期间别关这个窗口**，关了看板就停了，下次再双击即可。

忘记项目装在哪了？直接问你的 AI：「visual-stock 装在哪」。

</details>

---

## 2. 看板上有什么

| 页面 | 一句话看懂 | 核心亮点 |
|---|---|---|
| 📋 **总览** | 350 只怎么一层层筛出 28 只 | 关键数字卡、分段漏斗、通过筛选的股票卡片；开启每日检查后，顶部自动提醒重点股票的新动态 |
| 🗺️ **总览 · 估值地图** | 一张四象限图看谁「又便宜又赚钱」 | 越往左越便宜（可切 PE / PB），越往上赚钱效率越高（ROIC）；点任意圆点直达个股页 |
| 📑 **全部股票** | 350 只走到哪一步、卡在哪 | 一目了然看到每只股票的 4 关进度条、当前估值分位和 ROIC |
| 🔍 **个股页** | 深度体检任意一只股票 | 10 年估值走廊、ROIC 逐年柱状图、5 年现金流对比、AI 原因卡与证据时间线、过去 5 年按规则买卖回放 |
| 🧪 **研究** | 管理你的细筛进度 | 按「观察池 / 研究中 / 确认可买」三列管理股票，集中查看假设和证据 |
| 📐 **规则** | 看懂规则 + 复制一句话就能改 | 按「选股、买入、仓位、应对、风控」五部分图解门槛，每条下面附带可直接发给 AI 的改法 |

每页右上角有两个按钮：「刷新数据」取今天的行情和估值重跑一遍；「隐藏说明」把图表上方的灰色说明文字收起来，用熟了就关掉，浏览器会记住。左下角「新手手册」是一页带链接的上手指南：第一次用看哪几页、常用操作复制给 AI 的话、出问题怎么办、怎么再打开看板。

---

## 3. 平时怎么用：对 AI 说人话就行

### 📡 更新数据与日常盯盘

| 你想做什么 | 直接对 AI 说 |
|---|---|
| 换成今天最新数据 | 点看板右上角「刷新数据」，或对 AI 说 `用最新数据重跑一遍`（约 5 分钟） |
| 每天收盘后自动更新 | `帮我设成每个工作日收盘后自动更新` |
| 每天盯着确认可买的要点 | `每天帮我看看确认可买的那几只，要点有没有变化`（会消耗一定 AI 额度，开启前 AI 会先确认） |

### 🧠 查原因、做研究、定状态

| 你想做什么 | 直接对 AI 说 |
|---|---|
| 查清为什么便宜 | `把还没有原因卡的股票查清楚为什么便宜` |
| 给某只股票建跟踪假设 | `帮我给美的开一个跟踪，先提三条值得验证的假设` |
| 标记自己的研究结论 | `把美的改成研究中` 或 `把神华改成确认可买` |

### 🛠️ 改规则、换股票池、做回测

| 你想做什么 | 直接对 AI 说 |
|---|---|
| 调整单个门槛 | `把估值门槛放宽到 20% 分位` / `止损改成 25%` |
| 更换股票池 | `股票池换成中证500` |
| 从头设计自己的策略 | `帮我设计一套自己的策略`（AI 会按五部分一轮轮问清，你确认后再改） |
| 看全池历史表现 | `跑一遍回测` |

---

## 最近更新

- **`v0.3.0`**（2026-12-07）：规则按「选股、买入、仓位、应对、风控」五部分重组；新增 ROIC 稳定一关、细筛三档状态与仓位、右侧买入选项、单边 0.15% 交易成本、全池 `backtest` 命令、研究页与确认可买每日要点检查。
- **`v0.2.4`**（2026-12-07）：支持接入 [AI Workspace Hub](https://github.com/Benboerba620/ai-workspace-hub)，也可通过 `run.json` 或本地只读接口接进你自己的投研系统。
- **`v0.2.1`**（2026-12-06）：内置 350 只股票真实数据快照，安装即看完整结果，不用等待 35 分钟初始下载。

完整变更记录见 [CHANGELOG.md](CHANGELOG.md)。

---

## 常见问题

<details>
<summary><b>装不上怎么办？</b></summary>

<br/>

把屏幕上的报错原样发给你的 AI，它会帮你排查。最常见的原因是当前网络连不上 GitHub。国内不开代理时，github.com 一般能连，但一行命令安装用到的 raw.githubusercontent.com 时好时坏；卡住了就让 AI 改用 git 下载，见 [INSTALL-FOR-AI.md](INSTALL-FOR-AI.md)。

</details>

<details>
<summary><b>会不会动我电脑上的其他东西？</b></summary>

<br/>

不会。依赖装在项目文件夹自带的独立环境（`.venv`）里，所有文件都在同一个项目文件夹中，不想用了直接删掉整个文件夹即可。如果设过每天自动更新，先对 AI 说「取消自动更新」再删，因为定时任务记在系统里，不在文件夹里。

</details>

<details>
<summary><b>会帮我自动交易吗？</b></summary>

<br/>

不会。本项目只做筛选、历史回放和研究可视化，不连接任何券商账户。

</details>

<details>
<summary><b>数据是实时的吗？想换更稳的数据源怎么办？</b></summary>

<br/>

默认的 AKShare 是免费公开接口，提供每日收盘价和约周频的估值数据。如果你想要更稳定或逐日估值数据，可以自购数据源（例如 A 股的 Tushare 已内置），对 AI 说 `我有 tushare 的 token，帮我启用`；港股/美股也支持接入 Longbridge 长桥或本地 CSV，详见 [进阶说明](docs/advanced.md#数据从哪来)。

</details>

<details>
<summary><b>回放结果靠谱吗？有哪些局限？</b></summary>

<br/>

它是方法演示。回放是一只一只股票按规则模拟过去 5 年的买卖（不是组合回测），而且股票池使用的是今天的成分股（存在幸存者偏差），结果往往会比真实历史好看。详细局限见 [进阶说明](docs/advanced.md#局限)。

</details>

---

## 延伸阅读

- 📖 [进阶说明（docs/advanced.md）](docs/advanced.md)：工作原理、数据来源、每日自动更新、接入自己系统、已知局限
- ⌨️ [命令参考（docs/commands.md）](docs/commands.md)：习惯自己敲终端命令的完整参考
- 🤖 [AGENTS.md](AGENTS.md)：写给 AI 代理的完整规则与改法说明书

---

<div align="center">

### ⭐ 如果这个项目对你有帮助

如果觉得把投资策略可视化、用 AI 辅助筛选和研究很有意思，欢迎支持一下：

**点一下右上角的 ⭐ Star** · **转发给也在用 AI 做投研的朋友** · **[提 Issue 交流你的策略想法](https://github.com/Benboerba620/visual-stock/issues)**

你的每一个 Star 都会让我更有动力继续维护和增加新的策略模板！

<br/>

<sub>
同系列开源项目：<a href="https://github.com/Benboerba620/ai-workspace-hub">AI Workspace Hub（AI 投研工作台）</a> · <a href="https://github.com/Benboerba620/ai-signal">AI Signal（AI 一线信号日报）</a> · <a href="https://github.com/Benboerba620">更多工具 @Benboerba620</a>
</sub>

<br/>

<sub>
致谢：<a href="https://github.com/akfamily/akshare">AKShare</a>（免费数据）· <a href="https://github.com/tradingview/lightweight-charts">TradingView Lightweight Charts</a>（图表）· MIT License
</sub>

</div>
