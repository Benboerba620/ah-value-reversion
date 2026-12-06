# 更新记录

## 未发布

### 新增
- 一键安装：Windows `install.ps1`（PowerShell 一行命令，或下载 ZIP 后双击 `install.bat`），Mac / Linux `install.sh`（终端一行命令）。没有 Python 时 Windows 用 winget 装 3.12；依赖装进项目里的 `.venv`；默认源装不上自动换清华镜像。
  之所以这样改：干净的 Mac 只有 `python3`、`pip3`，照 README 敲 `pip install` 第一步就报错；多数用户是 Windows，没装 Python。
- `INSTALL-FOR-AI.md`：用户说「帮我安装 <仓库地址>」时 AI 照着做。
- 装好后的快捷入口 `avr.bat`（Windows，双击打开看板）、`avr.command`（Mac，双击打开看板）、`avr.sh`（Mac / Linux 终端）。
- README 首页新手指引动图 `docs/demo.gif`（看板真实截图，`docs/gen_demo_gif.py` 生成）和两张架构图。
- 看板可视化改版（设计稿由 Gemini 出，按现有配色移植）：
  - 总览：PE–ROIC 四象限散点图（分界线在 `config/rules.yaml` 的 `charts`）、PB 在自身 10 年里的区间图、关键数字卡、分段漏斗、通过筛选的股票改成卡片（分位条、回放和持有对比条、打分圆环）。
  - 全部股票：每只走到第几步的进度条、估值分位小条、ROIC 小条。
  - 个股：估值走廊画出 10%~90% 分位带、竖向 10 年区间、ROIC 逐年柱状图、现金流分组柱状图、每轮回放收益条、监控灯、「如果今天开始」价位标尺、每一步的状态条。
- ROIC（只用来画图，不参与筛选）：年报数据约定新增可选列 `pretax_profit`、`interest_expense`、`income_tax`、`equity`，AKShare 的 A 股和港股解析都已补上；所有股票都取年报，所以完整股票池第一次运行从约 15~20 分钟变成约 35 分钟。
- 默认看真实数据：安装时用真实数据跑 `config/settings.yaml` 里 `sample` 的 20 家典型公司（茅台、美的、神华、中海油、腾讯、阿里巴巴等），约 2~3 分钟；取不到数据才改为生成虚构公司的演示结果。新命令 `run --sample`。
- 「跟踪」：`tracking/<名字>.md` 记自己的假设（怎么验证、什么情况说明想错了）和证据，看板新增「跟踪」页画证据时间线、证据天平和关联股票的 PB 区间；`python -m avr track` 列出今天该扫描的跟踪，写进 `tracking/_scan.md` 给 AI 照做，配合定时任务可以每天自动扫描。附两份示例。

### 文档
- README 改写成大白话的新手手册：安装、看演示、换真实数据、查原因、改规则，每步都是「对 AI 说什么」；命令集中到 `docs/commands.md`。
- 看板里的操作提示改成对 AI 说的话，不再出现命令。

### 改进
- 程序提示的命令跟着安装方式变：一键安装的显示 `./avr.sh …` 或 `.\avr.bat …`，自己装环境的显示 `python -m avr …`。
- 屏蔽 macOS 自带 Python 上 urllib3 的英文 OpenSSL 警告（不影响联网）。

### 修复
- 断网时运行一只股票都取不到数据：直接报错、不写结果，安装脚本改为生成虚构演示；以前会写出一屏「数据不足」盖掉演示。
- 缓存加了格式版本：年报新增字段后，旧缓存自动作废重新下载，不会出现 ROIC 一直空着。
- 港股公司资料给的是全称，名称去掉「有限公司」，全角字母转半角（如「万  科Ａ」→「万科A」）。
- 新版 pandas（Python 3.15 环境）生成结果时对日期列四舍五入报警告；CI 里本项目代码的警告改为直接算失败。
- CI 加上：Ubuntu、macOS、Windows 上真跑一键安装；Windows 分别测双击、`irm | iex`、没有 git 时下载压缩包三条路；测试矩阵加 Windows + Python 3.13。

## 0.1.0 - 2026-12-06

### 新增
- 五步漏斗：估值信号 → 行业适用 → 现金流 → AI 原因卡 → 网格回放和监控。
- 数据源：AKShare（默认）、本地 CSV、虚构演示数据；新数据源模板 `avr/sources/TEMPLATE.py`。
- 规则全部放在 `config/rules.yaml`，配置写错时给出中文说明；新规则模板 `avr/rules/TEMPLATE.py`。
- 看板网页：总览漏斗、全部股票、个股详情（估值走廊、网格回放、监控清单、原因卡）、规则、说明。
- `AGENTS.md`：写给 AI 代理的改规则、加数据源、查原因的做法。
