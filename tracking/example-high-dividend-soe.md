---
title: 示例主题：高股息央企还能不能继续提高分红
kind: theme
symbols: ["601088", "00883", "00941", "600900"]
status: active
scan: off
example: true
hypotheses:
  - id: H1
    text: 这几家公司下一个年度的派息率不低于上一年
    verify: 各公司年度分红公告里的派息率
    wrong_if: 两家以上公司派息率下降
    status: open
  - id: H2
    text: 自由现金流足够覆盖分红，不靠借钱分红
    verify: 年报里的经营现金流减资本开支，对比现金分红总额
    wrong_if: 某家公司连续两年自由现金流小于分红总额
    status: open
evidence: []
---
这是一份示例主题，说明一个跟踪可以关联多只股票。假设和判断标准都只是举例，不是研究结论。

主题跟踪适合「一类公司共同的逻辑」：同一条证据（比如国资委关于分红的政策）可能同时影响好几家。
