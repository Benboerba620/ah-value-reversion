# 给 AI 代理的说明（Claude Code / Codex / Cursor 等通用）

这是「策略可视化」项目（英文名 strategy-visualizer）：一个 A 股和港股「价值回归」策略的演示看板。用户多半不写代码，会用大白话让你改规则、加数据源、查原因。按下面做。

## 先知道这几件事

- 运行环境：Python 3.9+，在仓库根目录执行命令。还没安装的，按 `INSTALL-FOR-AI.md` 装。
- 用一键安装装的，依赖在项目里的 `.venv`：下面的 `python` 一律换成 `.venv/bin/python`（Windows：`.venv\Scripts\python.exe`）。用户自己敲命令时，告诉他用 `./avr.sh <命令>`（Windows：`.\avr.bat <命令>`），效果和 `python -m avr <命令>` 一样。
- 入口只有一个：`python -m avr <命令>`。
  - `run` 用真实数据跑（`--sample` 只跑 settings.yaml 里的 20 家典型公司，`--limit 20` 只跑前 20 只，`--symbols 600519 00700` 只跑指定股票）
  - `daily` 每天更新：跑完整股票池并列出今天的跟踪，结果追加进 `data/daily.log`；`--schedule` 设成每个工作日 18:30 自动跑（Mac launchd / Linux crontab / Windows 任务计划程序，`--at 19:00` 改时间），`--unschedule` 取消
  - `snapshot` 装入项目自带的数据快照（`snapshot/data-snapshot.zip`，完整股票池的真实结果）；`--force` 覆盖现有结果
  - `demo` 没网时用虚构数据生成演示结果
  - `track` 列出今天该扫描的跟踪，写进 `tracking/_scan.md`
  - `serve` 打开看板（`--demo` 看演示，`--open` 自动开浏览器）
  - `check` 检查配置、原因卡和跟踪
  - `probe <代码>` 看某只股票从各数据源取到了什么
- 改完任何东西都跑：`python -m avr check` 和 `python -m pytest -q`（测试要先装 `requirements-dev.txt`）。两个都通过才算改完。
- 一个数只写在一个地方：所有门槛都在 `config/rules.yaml`，数据和运行设置在 `config/settings.yaml`。不要在代码里另写一个门槛数字。

## 用户要改规则

例：「把估值门槛改成 20% 分位」「现金流只要求 3 年为正」「网格每跌 10% 加一格」。

1. 改 `config/rules.yaml` 里对应的那一项。每一项上方都有中文注释说明含义。
2. 跑 `python -m avr check`。写错了它会说是哪一项、哪里不对，规则或数据源文件加载不了也会指出来。
3. 跑 `python -m avr run`（有缓存，通常几十秒），告诉用户漏斗里每一步的数量变成了多少。

`avr/config.py` 的 `RULES_SCHEMA` 只规定每一项的类型和取值范围，不放具体数值。新增一项参数时，要同时在 YAML 里加这一项、在 `RULES_SCHEMA` 里加它的类型。

## 用户要换股票池

例：「股票池换成中证500」「只看 600104、601088、00883」。

1. 改 `config/settings.yaml` 的 `universe`：指数写 `type: index` 和中证指数代码（文件里有常用代码），自己列股票写 `type: list` 和 `symbols`（A 股 6 位、港股 5 位）。多个股票池合在一起去重。
2. 跑 `python -m avr check`，再跑 `python -m avr run`。先告诉用户大概要多久：几只股票约 1 分钟；没有缓存的大指数第一次要下载年报，要十几分钟到半小时以上（`universe` 上方注释里有参考时间）。
3. 跑完的结果会替换掉看板上的快照结果。用户想回到自带快照，跑 `python -m avr snapshot --force`。
4. 只支持 A 股和港股代码。用户给美股或别的市场，告诉他现在不支持，不要硬塞进去。

## 用户要加一条新的筛选规则

例：「再加一步：股息率要大于 3%」。

1. 复制 `avr/rules/TEMPLATE.py` 为 `avr/rules/<名字>.py`，按文件里的说明写 `evaluate(ctx, symbol)`。
2. 需要参数就在 `config/rules.yaml` 顶层加一段同名参数，规则里用 `ctx.params("<名字>")` 读取。
3. 把 `<名字>` 加进 `config/rules.yaml` 的 `pipeline`，放在想要的位置。
4. 在 `tests/` 里加一个测试，至少覆盖「过」「没过」「数据缺失」三种情况。
5. 跑 `check`、`pytest`、`run --limit 20`。

规则拿数据只用 `ctx.fetch(...)`，不要在规则里直接调接口：这样数据会走缓存和数据源切换。

## 用户要加一个数据源

例：「我有 tushare 的 token」「我有一份自己整理的估值 Excel」。

- **Tushare**：已内置（`avr/sources/tushare_source.py`，A 股逐日估值和行情）。按文件开头的步骤启用：token 写进项目根目录 `.env`（一行 `TUSHARE_TOKEN=...`，已在 .gitignore；不要只写进 ~/.zshrc，`daily --schedule` 的自动任务读不到），`sources` 改成 `[csv, tushare, akshare]`，再 `probe 600036 --no-cache` 看估值后面是不是 `[tushare]`。

- **有现成文件（Excel/CSV）**：不用写代码。存成 CSV 放进 `data/custom/`，文件名和列名见 `avr/sources/csv_source.py` 开头。`csv` 已经排在 `settings.yaml` 的 `sources` 第一位，放进去就会优先用。
- **有接口**：复制 `avr/sources/TEMPLATE.py` 为 `avr/sources/<名字>_source.py`，只实现能提供的方法，返回格式按 `avr/sources/base.py` 开头的「数据约定」。把 `<名字>` 加进 `settings.yaml` 的 `sources`。密钥从环境变量读，不写进代码和配置文件。
- 写完用 `python -m avr probe 600519 --no-cache` 看每项数据是谁给的、对不对；再给格式转换函数写一个测试（参考 `tests/test_sources.py` 里 AKShare 的写法：用 `tests/fixtures/` 里的真实样本）。

## 用户要你查「为什么便宜」（原因卡）

1. 打开 `reasons/_queue.md`，那里是名单和做法。
2. 每只股票上网查最近一年的公告、财报、新闻。判断原因是暂时性（`temporary`）、结构性（`structural`）还是看不清（`unclear`）。
3. 按 `avr/reasons.py` 开头的格式写 `reasons/<代码>.md`，例如 `reasons/600519.SH.md`。
4. 硬性要求：
   - 每条依据都要有标题、真实可打开的链接、发布日期。找不到出处的说法不写。
   - 不编造数字、日期、链接。拿不准就写 `unclear`，并写清还缺什么信息。
   - 正文写三件事：市场在担心什么；为什么判断是暂时性或结构性；什么情况说明判断错了。
5. 写完跑 `python -m avr check`，再跑 `python -m avr run` 让看板更新。

## 用户要开跟踪、写假设（跟踪）

**先看是不是接入了 Hub**：跑 `python -m avr check`，输出里有「接入 Hub：<路径>」就是接入了（判断方法见 `avr/hub.py` 开头）。接入了 Hub 时，**不要在 `tracking/` 新开跟踪**：假设按 Hub 的规则写进 Hub 工作区的 `hypothesis/`（模板和字段见 Hub 的 `system/integrations/hypothesis-tracker.md` 和 `system/integrations/object-model.md`），顶部 `linked_entities` 写股票代码，例如 `600104.SH`、`00700.HK`。`tracking/` 里已有的旧跟踪不动，用户要搬再按 Hub 模板重写。下面这一节只适用于没接入 Hub、单独使用的情况。

原因卡是你的初步扫描；跟踪是用户自己的持续研究。一份跟踪是 `tracking/<名字>.md`，格式见 `avr/tracking.py` 开头，`tracking/example-*.md` 是示例。

- **开跟踪**：和用户一起定假设。每条假设写三件事：`text` 假设是什么、`verify` 怎么验证（看哪个数据、哪份报告）、`wrong_if` 什么情况说明想错了。先提 2~4 条给用户挑，用户点头再写进文件。假设要能被事实检验，不写「公司很好」这种验证不了的话。
- **找证据**：按每条假设的 `verify` 上网查。找到的记进 `evidence`：日期、对应假设、`direction`（support / against / neutral）、标题、真实可打开的链接、一句话说明，`by: ai`。没有出处的不写；不编造数字、日期、链接。
- **不替用户下结论**：不要自己改假设的 `status`。证据碰到 `wrong_if` 时，在回复里单独告诉用户，由用户决定改不改。
- **每天自动扫描**：用户想要时，把 `scan` 改成 `daily` 或 `weekly`，再帮用户设一个定时任务（Mac/Linux 用 cron 或你所在工具的定时功能，Windows 用「任务计划程序」）：先跑 `python -m avr track`，再让 AI 按 `tracking/_scan.md` 去查，查完把 `last_scanned` 改成当天。设之前告诉用户这会定期消耗 AI 用量。
- 写完跑 `python -m avr check`。看板的「跟踪」页每次打开现读文件，不用重跑 `run`。

## 目录

```
install.sh / install.ps1 一键安装；avr.sh / avr.bat / avr.command 装好后的快捷入口
docs/commands.md        命令参考；docs/gen_demo_gif.py 生成 README 动图（看板改版后重跑）
config/rules.yaml       所有门槛（用户最常改的文件）
config/settings.yaml    股票池、数据源顺序、缓存、端口
avr/pipeline.py         完整流程：股票池 → 逐步筛选 → 回放 → 写结果
avr/rules/              每个筛选步骤一个文件
avr/analytics.py        估值分位、现金流指标、ROIC 的计算
avr/strategy.py         网格回放和「如果今天开始」的计划
avr/sources/            数据源（akshare / csv / demo / TEMPLATE）
avr/reasons.py          原因卡的格式和检查
avr/server.py, web/     看板网页（只读）
reasons/                真实数据的原因卡；demo/reasons/ 是演示用的虚构卡
tracking/               用户的跟踪（假设和证据）；avr/tracking.py 是格式和检查
data/                   缓存和结果（不进 git，删掉会重新生成）
snapshot/               项目自带的数据快照；发新版本前先 run 跑完整股票池，再 snapshot --make 重新打包
tests/                  测试；tests/fixtures/ 是真实接口返回的小样本
```

## 不要做的事

- 不要为了让测试通过去改测试的预期值，除非用户确认规则本来就变了。
- 不要把 `data/` 下的缓存或结果提交进 git。付费数据源（Tushare 等）下载的数据不能进快照，`snapshot --make` 会拒绝用到它们的结果，只打包 AKShare 缓存。
- 回放里的每一天只能用当天以前的数据（估值、年报都一样）。改回放代码时保持这一点，`tests/test_analytics.py` 和 `tests/test_strategy.py` 里有对应的检查。
