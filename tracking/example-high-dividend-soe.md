---
title: 示例主题：高股息央企还能不能继续提高分红
kind: theme
symbols: ["601088", "00883", "00941", "600900"]
status: active
scan: off
last_scanned: 2026-12-06
example: true
hypotheses:
  - id: H1
    short: 派息率不降
    text: 这几家公司下一个年度的派息率不低于上一年
    verify: 各公司年度分红公告里的派息率
    wrong_if: 两家以上公司派息率下降
    status: open
  - id: H2
    short: 现金流覆盖分红
    text: 自由现金流足够覆盖分红，不靠借钱分红
    verify: 年报里的经营现金流减资本开支，对比现金分红总额
    wrong_if: 某家公司连续两年自由现金流小于分红总额
    status: open
evidence:
  - date: 2025-03-20
    hypothesis: H1
    direction: neutral
    title: 中国移动 2024 年全年业绩新闻稿（公司官网）
    url: https://www.chinamobileltd.com/sc/media/press/p250320.pdf
    note: 比较的基数：2024 年派息率 73%，全年股息 5.09 港元/股；公司承诺三年内把派息率逐步提到 75% 以上。
    by: ai
  - date: 2025-03-29
    hypothesis: H1
    direction: neutral
    title: 中国日报网 中国海油 2024 年业绩报道
    url: https://cn.chinadaily.com.cn/a/202503/29/WS67e7ca47a31008317a2af546.html
    note: 比较的基数：中海油 2024 年派息率 44.7%；2025 年是 45%，略有上升。
    by: ai
  - date: 2026-03-26
    hypothesis: H1
    direction: support
    title: 中国移动 2025 年业绩新闻稿（新浪财经转载）
    url: https://finance.sina.com.cn/enterprise/central/2026-03-26/doc-inhsikau2774545.shtml
    note: 2025 年派息率 75%（2024 年 73%），全年股息 5.27 港元/股；公司说 2026 年派息率「稳中有升」。
    by: ai
  - date: 2026-03-26
    hypothesis: H2
    direction: against
    title: 腾讯新闻（读创财经）《5年来首现净利增速下滑！中国移动2025年净赚1371亿元，经营现金流大降26%》
    url: https://news.qq.com/rain/a/20260326A086W600
    note: 中国移动 2025 年自由现金流 820.41 亿元，同比 -45.9%；按 75% 派息率估算分红约 1028 亿元，比自由现金流多约 200 亿元。2024 年自由现金流 1517 亿元够付，所以目前只有一年不够。
    by: ai
  - date: 2026-03-31
    hypothesis: H1
    direction: support
    title: 中国神华 2025 年度利润分配方案公告（临 2026-021，公司官网）
    url: http://www.shenhuachina.com/zgshww/2026a/202603/61b53de657b14b6d845d1c1da3940c09/files/2380eb478cc5461c9c7d18292a049d8c.pdf
    note: 2025 年度分红 418.11 亿元，占归母净利润的 79.1%；按同表数字算，2024 年约 76.5%。派息率上升，但分红总额下降。
    by: ai
  - date: 2026-03-31
    hypothesis: H2
    direction: against
    title: 中国神华 2025 年度报告
    url: https://stockmc.xueqiu.com/202603/601088_20260331_8EXD.pdf
    note: 经营现金流 750.59 亿元，资本开支 446.86 亿元，相减约 303.7 亿元，低于 2025 年度分红 418.11 亿元。2026 年资本开支计划降到 380.23 亿元。2024 年还没核对。
    by: ai
  - date: 2026-04-30
    hypothesis: H1
    direction: against
    title: 长江电力 2025 年度利润分配方案公告（公告编号 2026-015，巨潮资讯）
    url: https://static.cninfo.com.cn/finalpage/2026-04-30/1225262173.PDF
    note: 2025 年度派息率 70.92%；按同表数字算，2024 年约 71.01%。降了约 0.09 个百分点，幅度很小，分红总额仍然增加。
    by: ai
  - date: 2026-04-30
    hypothesis: H2
    direction: support
    title: 长江电力 2025 年年度报告（巨潮资讯）
    url: https://static.cninfo.com.cn/finalpage/2026-04-30/1225262036.PDF
    note: 经营现金流约 605.6 亿元，长期资产投资约 184.9 亿元，相减约 420.7 亿元，高于 2025 年度分红 244.68 亿元。
    by: ai
  - date: 2026-08-14
    hypothesis: H2
    direction: neutral
    title: 中国移动 2026 年中期业绩新闻稿（新浪财经转载）
    url: https://finance.sina.com.cn/enterprise/central/2026-08-14/doc-ininfvzx9537231.shtml
    note: 上半年自由现金流 539 亿元，同比 +111.6%；中期派息总额约 544 亿元，和自由现金流基本持平。
    by: ai
---
这是一份示例主题，说明一个跟踪可以关联多只股票。假设和判断标准都只是举例，不是研究结论；证据是 AI 在 2026-12-06 按假设找的，链接都可以打开核对。

主题跟踪适合「一类公司共同的逻辑」：同一条证据（比如国资委关于分红的政策）可能同时影响好几家。

目前的情况（2025 年对比 2024 年）：
- H1：神华、中国移动、中海油的派息率上升，长江电力微降 0.09 个百分点。只有一家下降，没到「两家以上下降」。
- H2：神华和中国移动 2025 年自由现金流都小于分红，各是第一年。明年年报如果还是这样，就碰到「想错了」的条件。

下一步：2027 年 3~4 月年报出来后，核对 2026 年全年派息率和自由现金流；顺便补上神华 2024 年的自由现金流。
