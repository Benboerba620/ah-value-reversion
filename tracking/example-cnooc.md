---
title: 示例：中国海洋石油，油价和分红能不能撑住
kind: stock
symbols: ["00883"]
status: active
scan: off            # 示例不自动扫描；你自己的跟踪改成 daily 或 weekly
last_scanned: 2026-12-06
example: true        # 看板上标「示例」。你自己写的跟踪不用这一行
hypotheses:
  - id: H1
    short: 油价和利润
    text: 油价中枢没有大幅下移，公司利润能维持在近几年的水平
    verify: 每季度看布伦特油价均价和公司季报里的实现油价、净利润
    wrong_if: 布伦特季度均价连续两个季度明显低于公司做预算时的假设，且公司下调全年利润或资本开支
    status: open
  - id: H2
    short: 产量达标
    text: 产量按公司年初给的目标增长
    verify: 季报和年报里的油气净产量，对照年初公布的产量目标
    wrong_if: 年度产量低于目标区间下限
    status: open
  - id: H3
    short: 派息率承诺
    text: 分红比例不低于公司此前公布的承诺（2025~2027 年全年派息率不低于 45%）
    verify: 中期和年度分红公告里的派息率
    wrong_if: 派息率低于承诺，或公司改变分红政策的表述
    status: open
evidence:
  - date: 2025-01-22
    hypothesis: H3
    direction: neutral
    title: 中国金融信息网《中国海油：2025年至2027年全年股息支付率拟不低于45%》
    url: https://www.cnfin.com/yw-lb/detail/20250122/4178464_1.html
    note: 承诺的出处：2025~2027 年全年股息支付率拟不低于 45%；同篇给出 2026 年净产量目标 780~800 百万桶油当量。
    by: ai
  - date: 2026-03-26
    hypothesis: H3
    direction: support
    title: 证券时报网《增储上产再攀高峰 穿越周期显韧性 中国海油2025年交出高质量发展答卷》
    url: https://stcn.com/article/detail/3701347.html
    note: 2025 年派息率 45%，全年股息 1.28 港元/股；归母净利润 1221 亿元；净产量 777.3 百万桶油当量，同比 +7%。
    by: ai
  - date: 2026-08-27
    hypothesis: H3
    direction: support
    title: 中国海洋石油 2026 年中期业绩演示材料（公司官网）
    url: https://www.cnoocltd.com/tzzgx/yjhtjcl/yj/material/2026Mid-yearReviewCN.pdf
    note: 中期股息 0.94 港元/股，同比 +28.8%，派息率 45.2%；上半年归母净利润 858 亿元，同比 +23.4%；资本支出预算 1120~1220 亿元。
    by: ai
  - date: 2026-10-31
    hypothesis: H1
    direction: support
    title: 中国海洋石油 2026 年第三季度报告（上交所公告 2026-029）
    url: https://stockmc.xueqiu.com/202610/600938_20261031_CHGZ.pdf
    note: 前三季度布伦特均价 88.86 美元/桶，同比 +27.1%；实现油价 86.32 美元/桶；归母净利润 1191.2 亿元，同比 +16.8%；资本支出约 899 亿元，没有下调。
    by: ai
  - date: 2026-10-31
    hypothesis: H1
    direction: neutral
    title: 中国海洋石油 2026 年第三季度报告（新浪财经公告页）
    url: https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?stockid=600938&id=12684727
    note: 三季度单季归母净利润 333.00 亿元，同比只 +2.7%，明显慢于油价涨幅；前三季度资产减值损失 72.43 亿元（上年同期 0.65 亿元）。
    by: ai
  - date: 2026-10-31
    hypothesis: H2
    direction: support
    title: 中国海洋石油 2026 年第三季度报告（上交所公告 2026-029）
    url: https://stockmc.xueqiu.com/202610/600938_20261031_CHGZ.pdf
    note: 前三季度净产量 593.7 百万桶油当量，同比 +2.7%；全年目标 780~800，四季度只要做到约 186~206（按原文数字推算），和三季度 194.9 相当。
    by: ai
---
这是一份示例，用来说明「跟踪」怎么写。假设和判断标准都只是举例，不是研究结论；证据是 AI 在 2026-12-06 按假设找的，链接都可以打开核对。

想法：这家公司的利润主要看油价、产量和分红三件事。不管现在估值高低，三件事都没变坏，公司的赚钱能力就没变；哪件先变坏，估值就会先往哪边走。

目前的情况：三条假设都还没碰到「想错了」的条件。要留意的是三季度单季利润增速只有 2.7%，比油价涨幅慢很多，主要是资产减值。

下一步：
- 公司没有公开做预算时用的油价，H1 的「想错了」条件没法直接对照。想清楚自己能接受的最低油价是多少，改写进 H1。
- 2027 年 3 月年报出来后，核对 2026 年全年产量和派息率。
