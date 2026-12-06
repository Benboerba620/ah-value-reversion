# 更新记录

## 未发布

### 新增
- 一键安装：Windows `install.ps1`（PowerShell 一行命令，或下载 ZIP 后双击 `install.bat`），Mac / Linux `install.sh`（终端一行命令）。没有 Python 时 Windows 用 winget 装 3.12；依赖装进项目里的 `.venv`；默认源装不上自动换清华镜像。
  之所以这样改：干净的 Mac 只有 `python3`、`pip3`，照 README 敲 `pip install` 第一步就报错；多数用户是 Windows，没装 Python。
- `INSTALL-FOR-AI.md`：用户说「帮我安装 <仓库地址>」时 AI 照着做。
- 装好后的快捷入口 `avr.bat`（Windows，双击打开看板）、`avr.command`（Mac，双击打开看板）、`avr.sh`（Mac / Linux 终端）。
- README 首页新手指引动图 `docs/demo.gif`（看板真实截图，`docs/gen_demo_gif.py` 生成）和两张架构图。

### 文档
- README 改写成大白话的新手手册：安装、看演示、换真实数据、查原因、改规则，每步都是「对 AI 说什么」；命令集中到 `docs/commands.md`。
- 看板里的操作提示改成对 AI 说的话，不再出现命令。

### 改进
- 程序提示的命令跟着安装方式变：一键安装的显示 `./avr.sh …` 或 `.\avr.bat …`，自己装环境的显示 `python -m avr …`。
- 屏蔽 macOS 自带 Python 上 urllib3 的英文 OpenSSL 警告（不影响联网）。

### 修复
- 新版 pandas（Python 3.15 环境）生成结果时对日期列四舍五入报警告；CI 里本项目代码的警告改为直接算失败。
- CI 加上：Ubuntu、macOS、Windows 上真跑一键安装；Windows 分别测双击、`irm | iex`、没有 git 时下载压缩包三条路；测试矩阵加 Windows + Python 3.13。

## 0.1.0 - 2026-12-06

### 新增
- 五步漏斗：估值信号 → 行业适用 → 现金流 → AI 原因卡 → 网格回放和监控。
- 数据源：AKShare（默认）、本地 CSV、虚构演示数据；新数据源模板 `avr/sources/TEMPLATE.py`。
- 规则全部放在 `config/rules.yaml`，配置写错时给出中文说明；新规则模板 `avr/rules/TEMPLATE.py`。
- 看板网页：总览漏斗、全部股票、个股详情（估值走廊、网格回放、监控清单、原因卡）、规则、说明。
- `AGENTS.md`：写给 AI 代理的改规则、加数据源、查原因的做法。
