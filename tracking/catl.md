---
title: 示例：宁德时代，对二线的溢价和成本优势、海外份额、动力储能以外的增长
kind: stock
symbols: ["300750"]
status: active
scan: off            # 示例不自动扫描；你自己的跟踪改成 daily 或 weekly
last_scanned: 2026-12-08
example: true        # 看板上标「示例」。你自己写的跟踪不用这一行
hypotheses:
  - id: H1
    text: "售价溢价：宁德时代的电池售价比二线电池厂（中创新航、亿纬锂能、国轩高科、欣旺达等）高，并能保持"
    verify: "年报、半年报里动力加储能电池收入除以电池销量，得到每 Wh 单价，和二线厂用同样算法得到的数比；补充看行业报价报道里宁德和二线厂的报价差"
    wrong_if: "同口径每 Wh 单价和二线厂的差距连续两个报告期缩小；或公开报道显示宁德把报价降到和二线厂相同来保份额"
    status: open
  - id: H2
    text: "成本或盈利优势：宁德时代电池业务的毛利率和单位净利高于二线电池厂，并能保持"
    verify: "半年报、年报里动力电池和储能电池的分部毛利率，和二线厂同口径分部毛利率比；季度单 Wh 净利（卖方测算）和二线厂比"
    wrong_if: "宁德动力电池毛利率和二线厂平均值的差距缩到 2 个百分点以内，或连续两个报告期差距缩小"
    status: open
  - id: H3
    text: "海外份额：宁德时代在中国以外市场的份额提高，海外工厂按计划投产"
    verify: "SNE Research 中国以外市场装车份额和全球份额；年报、半年报境外收入占比和境外毛利率；德国、匈牙利、西班牙、印尼工厂的投产和爬坡进度"
    wrong_if: "SNE 中国以外市场份额连续两个统计期同比下降；或海外工厂再次被当地监管叫停、投产时间再推迟"
    status: open
  - id: H4
    text: "动力和储能以外的增长：年报分产品表里电池材料及回收、电池矿产资源、其他业务三行合计收入增长；钠电、换电、船舶、飞行器、商用车等新应用有可核实的落地"
    verify: "每个报告期分产品表里这三行的收入、同比和合计占比；钠电出货量、换电站数量、船舶和 eVTOL 订单等公开进展"
    wrong_if: "三行合计收入占比连续两个年度下降；或到 2027 年中仍没有公开的钠电 GWh 级出货数据（公司目标是 2026 年底实现 GWh 级出货）"
    status: open
evidence:
  - date: 2026-03-10
    hypothesis: H1
    direction: neutral
    title: "宁德时代 2025 年年度报告（公司官网）"
    url: "https://www.catl.com/uploads/1/file/public/202603/20260310105829_c5p2l3q9ll.pdf"
    note: "动力电池系统收入 3165.06 亿元、储能电池系统 624.40 亿元，电池销量 661GWh。按此算每 Wh 收入约 0.573 元，2024 年约 0.653 元（AI 按年报数字自算）。这是宁德自身的基数，还没有二线厂同口径的数。"
    by: ai
    source: search
  - date: 2026-09-22
    hypothesis: H1
    direction: support
    title: "IT之家（新浪科技转载）《宁德时代回应储能电芯调价称常规调整，587Ah电芯首次公开挂牌0.415元/Wh起》"
    url: "https://finance.sina.com.cn/tech/digi/2026-09-22/doc-inisscmp5666426.shtml"
    note: "宁德商城 314Ah 储能电芯起售价 0.403 元/Wh，行业 314Ah 均价约 0.365 元/Wh，挂牌价高约 10%（AI 自算）。"
    by: ai
    source: search
  - date: 2026-10-08
    hypothesis: H1
    direction: neutral
    title: "世纪新能源网《宁德时代挂出电芯，也挂出了全行业的焦虑》"
    url: "https://m.ne21.com/news/show-231291.html"
    note: "2026 年 5 月宁德以 0.355 元/Wh 中标国宁新储 4GWh 储能电芯，比自家商城价低约 12%。大单招标价和挂牌价差得多，挂牌价的溢价不一定是成交价的溢价。"
    by: ai
    source: search
  - date: 2026-10-13
    hypothesis: H1
    direction: support
    title: "差评君微博（新浪转载）#车企正想摆脱宁德时代#"
    url: "https://www.sina.cn/weibo/detail/5353599854185314.html"
    note: "称宁德动力电池价格约 0.585 元/Wh，主流二线品牌报价 0.52 元/Wh 甚至更低，差约 12.5%（AI 自算）。来源是自媒体，没写数据出处，可靠性低。"
    by: ai
    source: search
  - date: 2026-10-21
    hypothesis: H1
    direction: neutral
    title: "海豚投研（36氪）《电动车熟透、“去宁”运动来了，宁王这次真废了？》"
    url: "https://eu.36kr.com/zh/p/4034392564159363"
    note: "海豚投研测算宁德三季度单 Wh 收入约 0.57 元，和二季度基本持平。文中没有二线厂的对比数。"
    by: ai
    source: search
  - date: 2026-10-27
    hypothesis: H1
    direction: support
    title: "界面新闻·数读智车（新浪财经转载）《宁德时代，正在被车企定价》"
    url: "https://finance.sina.com.cn/jjxw/2026-10-27/doc-iniwrqsz1513672.shtml"
    note: "行业估算宁德电芯价格比二线厂高约 5%，区间 3%~15%。按单车 80 度电算，单车差约 1800 元。"
    by: ai
    source: search
  - date: 2026-09-17
    hypothesis: H1
    direction: against
    title: "华夏能源网（新浪科技转载）《天下苦“宁王”久矣？车企集体掀桌子，宁德时代市值暴跌8000亿！》"
    url: "https://finance.sina.com.cn/tech/roll/2026-09-17/doc-iniscekf3585986.shtml"
    note: "理想 L8 改款全系换成欣旺达电芯；小米龙甲电池由中创新航和欣旺达供应，宁德缺席；小鹏 MONA 系列由中创新航独家供应。说明部分车企不愿为溢价买单。"
    by: ai
    source: search
  - date: 2026-09-01
    hypothesis: H2
    direction: support
    title: "新浪财经《交银国际：维持中创新航(03931)“买入”评级 目标价40.25港元》"
    url: "https://finance.sina.com.cn/stock/hkstock/hkgg/2026-09-01/doc-iniqiaua3716001.shtml"
    note: "中创新航 2026 年上半年毛利率 16.7%，同比降 0.8 个百分点。宁德同期综合毛利率 23.93%。"
    by: ai
    source: search
  - date: 2026-09-03
    hypothesis: H2
    direction: support
    title: "经济观察网《8家动力电池企业2026半年报：利润碾压整车，但毛利率集体下滑》"
    url: "http://m.eeo.com.cn/2026/0903/1022706.shtml"
    note: "2026 年上半年动力电池毛利率：宁德 20.63%，亿纬锂能 16.19%，国轩高科 14.02%，欣旺达 18.36%。三家二线厂平均约 16.2%，宁德高约 4.4 个百分点（AI 自算）。"
    by: ai
    source: search
  - date: 2026-10-21
    hypothesis: H2
    direction: against
    title: "华尔街见闻（新浪财经转载）《营收狂奔、利润失速，宁德时代怎么了？》"
    url: "https://finance.sina.com.cn/roll/2026-10-21/doc-inivxvuy4838211.shtml"
    note: "高盛测算宁德三季度单 Wh 净利 0.082 元，二季度 0.097 元，去年三季度 0.112 元。单位盈利在下降。"
    by: ai
    source: search
  - date: 2026-10-24
    hypothesis: H2
    direction: support
    title: "一财有看投（腾讯新闻）《【亿纬锂能】2026年三季报分析：动力快速起量，盈利能力稳健修复》"
    url: "https://news.qq.com/rain/a/20261024A005KW00"
    note: "亿纬三季度毛利率 14.69%，动储电池单 Wh 净利推算在 0.025~0.03 元。宁德同期约 0.082 元（高盛测算），仍高出两倍多。"
    by: ai
    source: search
  - date: 2026-11-05
    hypothesis: H2
    direction: against
    title: "绿能进化论（新浪财经转载）《欣旺达港股IPO黄了，利润快亏没了，把电池厂“分给”车企，赌对了吗？》"
    url: "https://finance.sina.com.cn/stock/marketresearch/2026-11-05/doc-inixrunh9604942.shtml"
    note: "欣旺达上半年电动汽车电池毛利率 18.36%，同比提高 8.59 个百分点；宁德动力电池毛利率同期同比降 1.78 个百分点。两家差距在缩小。"
    by: ai
    source: search
  - date: 2026-03-10
    hypothesis: H3
    direction: neutral
    title: "宁德时代 2025 年年度报告（公司官网）"
    url: "https://www.catl.com/uploads/1/file/public/202603/20260310105829_c5p2l3q9ll.pdf"
    note: "2025 年境外收入 1296.41 亿元，占营收 30.60%，同比增 17.50%；境外毛利率 31.44%，境内 24.00%。作为基数。"
    by: ai
    source: search
  - date: 2026-07-25
    hypothesis: H3
    direction: neutral
    title: "时代在线（搜狐）《日均狂赚2.39亿！宁德时代拿下史上最强中报，抛出最高400亿回购》"
    url: "https://www.sohu.com/a/1054727989_790382"
    note: "2026 年上半年境外营收 871.29 亿元，同比增 42.35%，毛利率 29.97%；境内营收同比增 61.28%。境外增速低于境内。"
    by: ai
    source: search
  - date: 2026-09-02
    hypothesis: H3
    direction: against
    title: "中国能源产业发展网《刚被罚完又停工！宁德时代匈牙利工厂怎么了？》"
    url: "https://www.ccedia.com/finance_detail/23269.html"
    note: "匈牙利监管 8 月 19 日拒绝电芯生产大楼二期使用许可，8 月 25 日对电芯厂房三处区域下停工令；此前因废弃物管理违规被罚 1000 万福林。"
    by: ai
    source: search
  - date: 2026-09-29
    hypothesis: H3
    direction: support
    title: "中国基金报（东方财富网）《中国企业海外最大电池生产基地投产，将为欧洲知名汽车制造商提供产品》"
    url: "https://finance.eastmoney.com/a/202609293886477774.html"
    note: "宁德匈牙利德布勒森电芯工厂近日正式启动生产，规划产能 100GWh，总投资 73.4 亿欧元。"
    by: ai
    source: search
  - date: 2026-10-21
    hypothesis: H3
    direction: support
    title: "海豚投研（36氪）《电动车熟透、“去宁”运动来了，宁王这次真废了？》"
    url: "https://eu.36kr.com/zh/p/4034392564159363"
    note: "年初至今宁德欧洲装车量同比增 32%，中、美、欧以外地区同比增 158%。"
    by: ai
    source: search
  - date: 2026-11-24
    hypothesis: H3
    direction: neutral
    title: "快科技（新浪科技转载）《日韩英集体抗议也没用！欧盟混动配额落地 中国200天只放行19.18万辆》"
    url: "https://finance.sina.com.cn/tech/roll/2026-11-24/doc-inizvuzi4818635.shtml"
    note: "欧盟对 9 座及以下油电混动和插混乘用车实施临时保障措施，12 月 1 日起最长 200 天，中国配额 19.18 万辆。报道没有说明对宁德的影响。"
    by: ai
    source: search
  - date: 2026-12-06
    hypothesis: H3
    direction: support
    title: "汽车商业评论（新浪转载）《中国以外市场近 500GWh 电池，宁德时代的 160GWh 装进了多少车》"
    url: "https://www.sina.cn/weibo/detail/5373116613132828.html"
    note: "SNE Research：2026 年 1~10 月中国以外市场装车约 488.3GWh；宁德 160.5GWh，同比增 44.6%，份额从 29.2% 升到 32.9%，排第一。"
    by: ai
    source: search
  - date: 2026-03-10
    hypothesis: H4
    direction: against
    title: "宁德时代 2025 年年度报告（公司官网）"
    url: "https://www.catl.com/uploads/1/file/public/202603/20260310105829_c5p2l3q9ll.pdf"
    note: "2025 年电池材料及回收 218.61 亿元（-23.83%），电池矿产资源 59.78 亿元（+8.83%），其他业务 169.17 亿元（-3.27%）。三行合计 447.56 亿元，比 2024 年降约 13.4%，占营收从 14.28% 降到 10.56%（AI 按年报自算）。"
    by: ai
    source: search
  - date: 2026-06-23
    hypothesis: H4
    direction: neutral
    title: "中国基金报《钠电池商业化迎来重要消息，宁德时代预计2026年底实现GWh级出货量》"
    url: "https://www.chnfund.com/article/ARee653bc7-7f32-e7f4-aa93-3a2205a8ade5"
    note: "宁德计划 2026 年 9 月在国内开始交付首批钠离子电池方案，2026 年底实现 GWh 级出货，2027 年 6 月开始全球交付。这是目标，没找到已兑现的报道。"
    by: ai
    source: search
  - date: 2026-07-25
    hypothesis: H4
    direction: support
    title: "时代在线（搜狐）《日均狂赚2.39亿！宁德时代拿下史上最强中报，抛出最高400亿回购》"
    url: "https://www.sohu.com/a/1054727989_790382"
    note: "2026 年上半年电池材料及回收、矿产资源合计收入 188.11 亿元，同比增 67.23%，毛利率 27.04%，同比提高 5.81 个百分点。报道没有给其他业务一行。"
    by: ai
    source: search
  - date: 2026-09-29
    hypothesis: H4
    direction: support
    title: "新浪财经《宁德时代巧克力换电站超2520座 覆盖31省200城》"
    url: "https://finance.sina.com.cn/stock/estate/integration/2026-09-29/doc-initnfqc7839997.shtml"
    note: "巧克力换电站累计超 2520 座，覆盖 31 省 200 城；年报写 2025 年底超 1000 座。年底目标超 3000 座。站数在涨，但年报没有单独披露换电收入。"
    by: ai
    source: search
  - date: 2026-11-13
    hypothesis: H4
    direction: neutral
    title: "财新网《宁德时代月内连签两家eVTOL企业 电池厂商加速布局低空领域》"
    url: "https://www.caixin.com/2026-11-13/102504599.html"
    note: "11 月 2 日和 12 日分别与蓝色向量、亿维特签独家 eVTOL 电池合作，合作 eVTOL 企业共三家。还在早期，没有收入数字。"
    by: ai
    source: search
---
这份跟踪的三个关键点是你给的话题。假设的方向（“保持”“提高”“增长”），以及每条的 verify 和 wrong_if，都是 AI 起草的初稿，请你改。证据是 AI 在 2026-12-08 上网找的，链接都打开核对过。

想法：你给了三个关键点。第一是宁德对二线电池厂的优势，拆成售价溢价（H1）和成本或盈利优势（H2）。第二是海外份额（H3）。第三是动力和储能以外的增长（H4）。

H4 里“动力、储能以外”的定义：2025 年年报“营业收入构成”分产品表里，除动力电池系统、储能电池系统以外的三行，即电池材料及回收、电池矿产资源、其他业务（出处：宁德时代 2025 年年度报告第 24~25 页）。2025 年三行合计 447.56 亿元，占营收 10.56%。钠电、换电、船舶、飞行器、商用车这些新应用单列跟踪，因为年报没有把它们单独列成收入行。

目前的情况：
- H1：行业报道估算宁德动力电芯比二线厂贵 5%~12.5%，储能电芯挂牌价比行业均价高约 10%。但大单招标价比挂牌价低约 12%。理想、小米、小鹏都把部分车型换到了二线厂。还没有二线厂同口径的每 Wh 单价。
- H2：上半年宁德动力电池毛利率比三家二线厂平均高约 4.4 个百分点。三季度单 Wh 净利约是亿纬的两倍多。但宁德单 Wh 净利连续下降，欣旺达毛利率在快速提高，差距在缩小。
- H3：SNE 数据显示 1~10 月宁德中国以外份额从 29.2% 升到 32.9%。匈牙利工厂 9 月投产，但投产前被当地监管下过停工令。上半年境外收入增速低于境内。
- H4：2025 年三行合计收入下降，占比从 14.28% 降到 10.56%。2026 年上半年材料回收和矿产合计同比增 67%。换电站数量从 1000 座涨到 2520 座。钠电和 eVTOL 还在目标和签约阶段。
- 四条假设都没碰到 wrong_if。

下一步要查什么：
- H1：二线厂没有统一披露销量。中创新航、亿纬锂能的收入里含储能、消费电池，用装车量做分母会算错。要找各家年报或半年报里的电池销量，再算同口径每 Wh 单价。
- H2：2026 年报出来后对比全年分部毛利率；看宁德四季度单 Wh 净利，消费税完整计入后能不能稳住。
- H3：西班牙萨拉戈萨工厂和印尼项目的 2026 年进度，这次没找到打开得了的新报道；德国工厂最新情况也没查到。查 SNE 全球份额 2026 年全年数据的原始发布。
- H4：2026 年半年报全文里“其他业务”一行的数；钠电 2026 年底有没有真的达到 GWh 级出货；换电业务有没有单独的收入数。
