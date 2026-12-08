# 安装说明（写给 AI 代理）

用户对你说「帮我安装 https://github.com/Benboerba620/visual-stock」时，按下面做。用户多半不写代码，过程中用大白话告诉他在做什么，不要让他自己敲命令，除非某一步必须他本人操作（例如系统弹窗要点「安装」）。

## 1. 问一句装在哪

默认装在当前文件夹下的 `visual-stock/`。用户没意见就直接装，不要再问别的。

## 2. 运行一键安装脚本，不让它最后自动打开看板

安装脚本会自己找或装 Python、下载项目、建独立环境 `.venv`、装依赖、检查配置，再装入项目自带的数据快照（350 只的真实结果，几秒钟；快照缺失时改为现取 20 家典型公司，再取不到才生成虚构公司的演示结果）。它最后会启动看板网页并一直占着终端，所以给它加上「不打开看板」：

先把项目下载下来，再在项目文件夹里运行安装脚本。国内不开代理时，github.com 一般能直连，但一行命令安装用到的 raw.githubusercontent.com 时好时坏，可能卡住不动，所以按下面的顺序来。

**有 git（先运行 `git --version` 看看）：**

Windows（PowerShell）：

```powershell
git clone --depth 1 https://github.com/Benboerba620/visual-stock.git
cd visual-stock
$env:AVR_NO_SERVE = "1"
.\install.bat
```

macOS / Linux：

```bash
git clone --depth 1 https://github.com/Benboerba620/visual-stock.git
cd visual-stock && bash install.sh --no-serve
```

**没有 git（Windows 默认没有）：** 下载压缩包，解压后运行安装脚本。

```powershell
$env:AVR_NO_SERVE = "1"
Invoke-WebRequest -UseBasicParsing https://codeload.github.com/Benboerba620/visual-stock/zip/refs/heads/main -OutFile visual-stock.zip -TimeoutSec 300
Expand-Archive visual-stock.zip . ; Rename-Item visual-stock-main visual-stock ; Remove-Item visual-stock.zip
.\visual-stock\install.bat
```

macOS / Linux 没有 git 时：`curl -fL --retry 3 https://codeload.github.com/Benboerba620/visual-stock/tar.gz/refs/heads/main | tar xz && mv visual-stock-main visual-stock && cd visual-stock && bash install.sh --no-serve`。

**一行命令安装**（上面两种都不行时再用；开着代理时最省事）：

```powershell
$env:AVR_NO_SERVE = "1"
irm https://raw.githubusercontent.com/Benboerba620/visual-stock/main/install.ps1 | iex
```

```bash
curl -fsSL https://raw.githubusercontent.com/Benboerba620/visual-stock/main/install.sh | bash -s -- --no-serve
```

下载卡住超过 1 分钟就停掉重试一次；还不行再问用户有没有代理。

脚本最后打印「装好了」就是成功。失败时它会用中文说是哪一步、怎么办。常见情况：

| 现象 | 处理 |
|---|---|
| Mac 弹窗要装「命令行开发者工具」 | 请用户点「安装」，装完你再运行一次脚本 |
| Windows 没有 Python，也没有 winget | 请用户到 python.org 装 Python 3.12，勾选「Add python.exe to PATH」，然后新开一个 PowerShell 再运行 |
| 下载 GitHub 失败 | 网络问题。按上面的顺序换一种下载方法再试；都不行，问用户有没有代理 |
| pip 装依赖失败 | 脚本会自动换清华镜像重试一次；还失败就把报错原文给用户看，并查 `requirements.txt` 里哪个包装不上 |

不要用 `sudo pip`，也不要把依赖装进系统 Python。

## 3. 在后台打开看板，把地址给用户

在项目文件夹里，用后台方式启动（不要阻塞你自己的会话）：

- Windows：`.venv\Scripts\python.exe -X utf8 -m avr serve --open`（`-X utf8` 让中文输出一律用 UTF-8，否则中文 Windows 上你读到的可能是乱码）
- macOS / Linux：`.venv/bin/python -m avr serve --open`

地址是 <http://127.0.0.1:8765/>。不要自己换端口。端口被占时 `serve` 会说明是谁占着：同一个项目的看板会直接打开；别的看板就关掉它再开；只有别的软件占着时才按提示换端口。

## 4. 告诉用户接下来能做什么

用几句大白话说清，不讲技术细节：

- 现在看到的是项目自带的数据快照：沪深300 + 港股通50 共 350 只的真实结果，看板顶部标着快照日期。总览「估值地图」的四象限里，左上角是又便宜、回报又高的。如果脚本打印了「真实数据没取到」，看到的是 12 家虚构公司，网络好了让你跑 `run`。
- 想更新到最新数据：让你跑 `run`。快照里没过期的数据接着用，约 5 分钟。可以每天跑，也可以帮他设成每天收盘后自动运行。
- 数据不是实时的：默认用免费的 AKShare，行情是每天收盘价，估值大约每周一个点。每天自动更新：`daily --schedule`。A 股要逐日估值可以用 Tushare（几百元一年，已内置，启用方法见 `avr/sources/tushare_source.py` 开头）；港股、美股推荐 Longbridge 长桥（免费注册），照 `avr/sources/TEMPLATE.py` 接进来。
- 想持续研究某只股票：让你开一份跟踪，写下假设，你帮他找证据。
- 建议他现在给看板加个书签（地址 <http://127.0.0.1:8765/>，Windows 按 Ctrl+D，Mac 按 ⌘+D）。书签打不开说明看板没在运行：Windows 双击项目文件夹里的 `avr.bat`，Mac 双击 `avr.command`，或者跟你说「打开看板」。双击弹出的窗口看的时候别关，关了看板就停了。告诉他项目文件夹的完整路径。
- 想改规则、加数据源、查「为什么便宜」，直接用大白话跟你说。做法见项目里的 `AGENTS.md`。

装好之后的所有操作都按 `AGENTS.md` 做。
