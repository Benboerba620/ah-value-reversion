/* 价值回归看板前端：读 /api/*，不改任何数据。所有外部文字都经过 esc() 转义。 */
(function () {
  "use strict";
  const app = document.getElementById("app");
  const LC = window.LightweightCharts;
  let RUN = null;
  let charts = [];

  // ---------- 小工具 ----------
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function num(v, d) { return v == null || isNaN(v) ? "—" : Number(v).toFixed(d == null ? 2 : d); }
  function pct(v, d) { return v == null || isNaN(v) ? "—" : (Number(v) * 100).toFixed(d == null ? 1 : d) + "%"; }
  function signed(v) {
    if (v == null || isNaN(v)) return "—";
    const s = (v * 100).toFixed(1) + "%";
    return `<span class="${v > 0 ? "up" : v < 0 ? "down" : ""}">${v > 0 ? "+" : ""}${esc(s)}</span>`;
  }
  function money(v) {
    if (v == null || isNaN(v)) return "—";
    const a = Math.abs(v);
    if (a >= 1e8) return (v / 1e8).toFixed(1) + " 亿";
    if (a >= 1e4) return (v / 1e4).toFixed(1) + " 万";
    return Number(v).toFixed(0);
  }
  function safeUrl(u) { return /^https?:\/\//i.test(u || "") ? u : null; }
  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  async function getJSON(url) {
    const r = await fetch(url, { cache: "no-store" });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.error || ("HTTP " + r.status));
    return body;
  }
  function clearCharts() { charts.forEach((c) => { try { c.remove(); } catch (e) { /* 已移除 */ } }); charts = []; }
  function statusTag(rec) {
    if (rec.status === "passed") return '<span class="tag tag--good">通过</span>';
    if (rec.status === "missing") return '<span class="tag tag--muted">数据不足</span>';
    if (rec.status === "error") return '<span class="tag tag--bad">规则出错</span>';
    return '<span class="tag tag--warn">未通过</span>';
  }
  function verdictTag(r) {
    if (!r) return '<span class="tag tag--muted">未查</span>';
    const cls = r.verdict === "temporary" ? "tag--good" : r.verdict === "structural" ? "tag--bad" : "tag--warn";
    return `<span class="tag ${cls}">${esc(r.verdict_text)}${r.stale ? "（过期）" : ""}</span>`;
  }
  function stepTitle(name) {
    const f = (RUN.funnel || []).find((x) => x.step === name);
    return f ? f.title : name;
  }
  function header(title, sub) {
    const demo = RUN && RUN.serving_mode === "demo";
    const chips = RUN ? [
      demo ? '<span class="chip chip--demo">演示数据（虚构公司）</span>' : '<span class="chip">真实数据</span>',
      `<span class="chip">参考日期 ${esc(RUN.as_of)}</span>`,
      `<span class="chip">生成于 ${esc(RUN.generated_at)}</span>`,
      `<span class="chip">数据源 ${esc(Object.keys(RUN.sources_used || {}).join("、") || "—")}</span>`,
    ].join("") : "";
    return `<div class="topbar"><div><h1>${esc(title)}</h1>${sub ? `<div class="sub">${sub}</div>` : ""}</div><div class="chips">${chips}</div></div>`;
  }
  function setNav(page) {
    document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.page === page));
  }
  function baseChart(el, height) {
    const chart = LC.createChart(el, {
      autoSize: true,
      height: height,
      layout: { background: { color: "transparent" }, textColor: css("--text-secondary"), fontFamily: css("--font") },
      grid: { vertLines: { color: css("--gridline") }, horzLines: { color: css("--gridline") } },
      rightPriceScale: { borderColor: css("--border") },
      // 五年约 1200 根 K 线，默认最小间距会让 fitContent 显示不全，早期的买卖点就看不到
      timeScale: { borderColor: css("--border"), minBarSpacing: 0.05 },
      localization: { locale: "zh-CN" },
    });
    charts.push(chart);
    return chart;
  }

  // ---------- 总览 ----------
  function renderFunnel() {
    const total = RUN.universe_size || 1;
    const rows = [{ title: "股票池", passed: RUN.universe_size, entered: RUN.universe_size, missing: 0, failed: 0 }].concat(RUN.funnel || []);
    return rows.map((f, i) => {
      const w = Math.max(0.5, (f.passed / total) * 100);
      const extra = i === 0 ? `${f.passed} 只` :
        `${f.entered} → <b>${f.passed}</b> 只通过 · ${f.failed} 只没过${f.missing ? ` · ${f.missing} 只数据不足` : ""}`;
      return `<div class="funnel__row"><div class="funnel__label">${i === 0 ? "" : i + ". "}${esc(f.title)}</div>
        <div class="funnel__bar"><div class="funnel__fill" style="width:${w}%;opacity:${1 - i * 0.15}"></div></div>
        <div class="funnel__nums">${extra}</div></div>`;
    }).join("");
  }

  function finalistRows() {
    const by = {};
    (RUN.stocks || []).forEach((s) => { by[s.symbol] = s; });
    return (RUN.finalists || []).map((sym) => by[sym]).filter(Boolean);
  }

  function renderHome() {
    setNav("home");
    const fin = finalistRows();
    const rows = fin.map((s) => {
      const cf = (s.steps.cashflow || {}).metrics || {};
      const rp = s.replay;
      return `<tr class="click" data-sym="${esc(s.symbol)}">
        <td class="num">${s.rank}</td>
        <td><b>${esc(s.name)}</b><br><span class="muted">${esc(s.symbol)}</span></td>
        <td>${esc(s.industry || "—")}</td>
        <td class="num">${num(s.percentile, 1)}%</td>
        <td class="num">${num(cf.fcf_to_profit, 2)}</td>
        <td>${verdictTag(s.reason)}</td>
        <td class="num"><b>${num(s.score, 0)}</b>${s.recommend ? ' <span class="tag tag--good">建议深挖</span>' : ""}</td>
        <td class="num">${rp ? signed(rp.total_return_on_budget) + ' <span class="muted">/ 持有 ' + signed(rp.buy_and_hold) + "</span>" : "—"}</td>
        <td>${s.holding ? '<span class="tag tag--warn">回放持仓中</span>' : ""}</td></tr>`;
    }).join("");
    app.innerHTML = header("总览", "估值信号 → 行业适用 → 现金流筛选 → AI 查原因 → 网格回放和监控") +
      `<div class="notice">这是一套均值回归策略的演示：找出估值处于自身历史低位、现金流健康的公司，让 AI 查清便宜的原因，再用网格分批买入的规则回放过去几年的表现。<b>不是投资建议。</b></div>
      <div class="panel"><h2>筛选漏斗</h2><p class="hint">每一步只看上一步留下来的股票。点左侧「全部股票」可看每只被哪一步筛掉、为什么。</p><div class="funnel">${renderFunnel()}</div></div>
      <div class="panel"><h2>通过全部筛选的股票（${fin.length} 只）</h2>
      <p class="hint">按打分排序：估值越低、自由现金流占利润越高、AI 判断原因越偏暂时性，分越高。回放收益按「全部格子的预算」计算，后面是同期一直持有的涨跌。点一行看详情。</p>
      ${fin.length ? `<div class="table-wrap"><table><thead><tr><th class="num">#</th><th>公司</th><th>行业</th><th class="num">估值分位</th><th class="num">自由现金流÷利润</th><th>原因判断</th><th class="num">打分</th><th class="num">回放收益</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` :
        '<div class="empty">这次没有股票通过全部筛选。可以到「规则」页看门槛，或换一个股票池。</div>'}
      ${RUN.reason_queue ? `<p class="hint" style="margin-top:12px">有 ${RUN.reason_queue} 只还没有原因卡（或已过期）。让你的 AI 打开 <code>reasons/_queue.md</code> 照做即可。</p>` : ""}
      </div>`;
    app.querySelectorAll("tr.click").forEach((tr) => tr.addEventListener("click", () => { location.hash = "#/stock/" + encodeURIComponent(tr.dataset.sym); }));
  }

  // ---------- 全部股票 ----------
  function renderAll() {
    setNav("all");
    app.innerHTML = header("全部股票", `股票池共 ${RUN.universe_size} 只，看每只停在哪一步、为什么`) +
      `<div class="panel"><div class="filters"><input id="q" placeholder="搜代码或名称"><span class="seg" id="st">
        <button data-v="" class="on">全部</button><button data-v="passed">通过</button><button data-v="failed">未通过</button><button data-v="missing">数据不足</button></span></div>
        <div class="table-wrap"><table><thead><tr><th>公司</th><th>市场</th><th>状态</th><th>停在哪一步</th><th>说明</th></tr></thead><tbody id="rows"></tbody></table></div></div>`;
    let status = "";
    const draw = () => {
      const q = (document.getElementById("q").value || "").trim().toLowerCase();
      const list = (RUN.stocks || []).filter((s) => (!status || s.status === status || (status === "missing" && s.status === "error")) &&
        (!q || s.symbol.toLowerCase().includes(q) || (s.name || "").toLowerCase().includes(q)));
      document.getElementById("rows").innerHTML = list.slice(0, 800).map((s) => {
        const step = s.stopped_at ? s.steps[s.stopped_at] : s.steps[(RUN.rules.pipeline || []).slice(-1)[0]];
        const clickable = s.status === "passed";
        return `<tr class="${clickable ? "click" : ""}" data-sym="${esc(s.symbol)}"><td><b>${esc(s.name)}</b> <span class="muted">${esc(s.symbol)}</span></td>
          <td>${s.market === "HK" ? "港股" : "A 股"}</td><td>${statusTag(s)}</td><td>${s.stopped_at ? esc(stepTitle(s.stopped_at)) : "—"}</td>
          <td>${esc(step ? step.summary : "")}</td></tr>`;
      }).join("") || '<tr><td colspan="5" class="empty">没有匹配的股票</td></tr>';
      app.querySelectorAll("#rows tr.click").forEach((tr) => tr.addEventListener("click", () => { location.hash = "#/stock/" + encodeURIComponent(tr.dataset.sym); }));
    };
    document.getElementById("q").addEventListener("input", draw);
    document.querySelectorAll("#st button").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll("#st button").forEach((x) => x.classList.remove("on"));
      b.classList.add("on"); status = b.dataset.v; draw();
    }));
    draw();
  }

  // ---------- 个股详情 ----------
  function corridorChart(el, path) {
    const chart = baseChart(el, 320);
    const mk = (color, width, style) => chart.addLineSeries({ color: color, lineWidth: width, lineStyle: style || 0, priceLineVisible: false, lastValueVisible: false });
    const v = mk(css("--cat-1"), 2), med = mk(css("--muted"), 1, 2), lo = mk(css("--good"), 1, 1), hi = mk(css("--critical"), 1, 1);
    const pick = (k) => path.filter((r) => r[k] != null).map((r) => ({ time: r.date, value: r[k] }));
    v.setData(pick("value")); med.setData(pick("median")); lo.setData(pick("p10")); hi.setData(pick("p90"));
    chart.timeScale().fitContent();
  }

  function replayChart(el, d) {
    const chart = baseChart(el, 360);
    const up = css("--critical"), down = css("--good");
    const s = chart.addCandlestickSeries({ upColor: up, downColor: down, borderUpColor: up, borderDownColor: down, wickUpColor: up, wickDownColor: down });
    s.setData((d.price || []).map((r) => ({ time: r.date, open: r.open, high: r.high, low: r.low, close: r.close })));
    const rp = d.replay || {};
    const markers = (rp.trades || []).map((t) => t.side === "buy" ?
      { time: t.date, position: "belowBar", color: css("--cat-1"), shape: "arrowUp", text: "买" } :
      { time: t.date, position: "aboveBar", color: css("--cat-2"), shape: "arrowDown", text: "卖" });
    markers.sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0));
    s.setMarkers(markers);
    const plan = d.plan;
    if (plan && !(rp.open_position)) {
      plan.levels.forEach((p, i) => s.createPriceLine({ price: p, color: css("--cat-1"), lineWidth: 1, lineStyle: 2, axisLabelVisible: i === 0, title: i === 0 ? "计划首格" : "第" + (i + 1) + "格" }));
      if (plan.stop_line_if_full) s.createPriceLine({ price: plan.stop_line_if_full, color: css("--critical"), lineWidth: 1, lineStyle: 1, title: "止损线（买满后）" });
    } else if (rp.open_position) {
      const op = rp.open_position;
      s.createPriceLine({ price: op.avg_cost, color: css("--cat-5"), lineWidth: 1, lineStyle: 2, title: "持仓均价" });
      if (op.next_add_price) s.createPriceLine({ price: op.next_add_price, color: css("--cat-1"), lineWidth: 1, lineStyle: 2, title: "下一格" });
    }
    if (plan && plan.target_price_at_median) s.createPriceLine({ price: plan.target_price_at_median, color: css("--cat-3"), lineWidth: 1, lineStyle: 2, title: "估值回中位数" });
    chart.timeScale().fitContent();
  }

  async function renderStock(sym) {
    setNav("");
    let d;
    try { d = await getJSON("/api/stock/" + encodeURIComponent(sym)); } catch (e) {
      const rec = (RUN.stocks || []).find((s) => s.symbol === sym);
      app.innerHTML = header(rec ? rec.name : sym, esc(sym)) + `<a class="back" href="#/all">← 全部股票</a><div class="panel">` +
        (rec ? `<p>这只股票没有通过全部筛选，所以没有做回放。</p><table><tbody>${Object.entries(rec.steps).map(([k, v]) =>
          `<tr><td>${esc(stepTitle(k))}</td><td>${v.passed === true ? "过" : v.passed === false ? "没过" : "数据不足"}</td><td>${esc(v.summary)}</td></tr>`).join("")}</tbody></table>` :
          `<p>${esc(e.message)}</p>`) + "</div>";
      return;
    }
    const rp = d.replay || {};
    const sm = rp.summary || {};
    const used = d.metrics_used || [];
    const metrics = Object.keys(d.valuation_paths || {});
    const names = { pb: "PB 市净率", pe_ttm: "PE 市盈率（TTM）" };
    const views = ((d.steps.valuation || {}).metrics || {}).views || {};
    const cf = (d.steps.cashflow || {}).metrics || {};
    const card = d.reason_card;
    const stepRows = Object.entries(d.steps).map(([k, v]) =>
      `<tr><td>${esc(stepTitle(k))}</td><td>${v.passed ? '<span class="tag tag--good">过</span>' : '<span class="tag tag--muted">—</span>'}</td><td>${esc(v.summary)}</td></tr>`).join("");
    const yearRows = (cf.years || []).map((y) => `<tr><td>${y.fiscal_year}</td><td class="num">${money(y.ocf)}</td><td class="num">${money(y.capex)}</td>
      <td class="num">${money(y.fcf)}</td><td class="num">${money(y.net_profit)}</td></tr>`).join("");
    const monRows = (d.monitor || []).map((m) => `<tr><td>${esc(m.item)}</td><td class="num">${esc(m.value)}</td><td>${esc(m.threshold)}</td>
      <td>${m.ok ? '<span class="tag tag--good">正常</span>' : '<span class="tag tag--bad">注意</span>'}</td></tr>`).join("");
    const tradeRows = (rp.campaigns || []).map((c) => `<tr><td>${esc(c.start)} → ${esc(c.end)}</td><td class="num">${c.lots}</td><td class="num">${num(c.avg_cost)}</td>
      <td class="num">${num(c.exit_price)}</td><td class="num">${signed(c.return_on_invested)}</td><td class="num">${signed(c.return_on_budget)}</td><td class="num">${c.days}</td><td>${esc(c.exit_reason)}</td></tr>`).join("");
    const op = rp.open_position;
    const plan = d.plan;
    const cardHtml = card ? `<p>${verdictTag({ verdict: card.verdict, verdict_text: card.verdict_text, stale: card.stale })}
        <span class="muted">把握：${esc({ low: "低", medium: "中", high: "高" }[card.confidence] || card.confidence)} · 写于 ${esc(card.updated)}</span></p>
        <div class="card-body">${esc(card.body)}</div><h2 style="margin-top:14px">依据</h2><ul class="sources">${card.sources.map((s) => {
          const u = safeUrl(s.url);
          return `<li>${u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(s.title)}</a>` : esc(s.title)} <span class="muted">${esc(s.date)}</span></li>`;
        }).join("")}</ul>` :
      `<p class="muted">还没有原因卡。让你的 AI 打开 <code>reasons/_queue.md</code>，按里面的做法上网查清楚，写成 <code>reasons/${esc(d.symbol)}.md</code>，再重跑 <code>python -m avr run</code>。</p>`;

    app.innerHTML = header(d.name, `${esc(d.symbol)} · ${esc(d.industry || "")} · 打分 ${num(d.score, 0)}`) +
      `<a class="back" href="#/">← 总览</a>
      <div class="grid">
        <div class="panel"><h2>估值走廊</h2><p class="hint">蓝线是估值；三条虚线是每个时点「只用当时以前的数据」算出的 10% 分位（绿）、中位数（灰）、90% 分位（红）。${used.length === 1 && metrics.length > 1 ? "这只按规则只看 " + esc(names[used[0]] || used[0]) + "。" : ""}</p>
          <div class="seg" id="mseg">${metrics.map((m, i) => `<button data-m="${esc(m)}" class="${i === 0 ? "on" : ""}">${esc(names[m] || m)}</button>`).join("")}</div>
          <div class="chart" id="c1"></div>
          <div class="stats">${metrics.map((m) => { const v = views[m] || {}; return `<div class="stat"><div class="stat__k">${esc(names[m] || m)}</div><div class="stat__v">${v.ok ? num(v.value) + ' <span class="muted" style="font-size:12px">' + num(v.percentile, 0) + "% 分位</span>" : '<span class="muted" style="font-size:13px">' + esc(v.note || "—") + "</span>"}</div></div>`; }).join("")}</div>
        </div>
        <div class="panel"><h2>网格回放（近 ${esc(RUN.rules.grid.replay_years)} 年）</h2><p class="hint">箭头是回放里的买卖点。${op ? "目前回放中持有，虚线是持仓均价和下一格。" : "虚线是「如果今天开始」的计划格子和止损线。"}青色虚线：估值回到中位数时的大致价格（假设账面或盈利不变）。</p>
          ${rp.ok ? '<div class="chart" id="c2"></div>' : `<div class="empty">${esc(rp.note || "没有回放")}</div>`}
          <div class="stats">
            <div class="stat"><div class="stat__k">回放收益（按全部预算）</div><div class="stat__v">${signed(sm.total_return_on_budget)}</div></div>
            <div class="stat"><div class="stat__k">同期一直持有</div><div class="stat__v">${signed(sm.buy_and_hold)}</div></div>
            <div class="stat"><div class="stat__k">最大回撤</div><div class="stat__v">${signed(sm.max_drawdown)}</div></div>
            <div class="stat"><div class="stat__k">完成几轮 / 赚钱几轮</div><div class="stat__v">${sm.campaigns == null ? "—" : sm.campaigns + " / " + sm.wins}</div></div>
          </div>
        </div>
        <div class="panel"><h2>监控清单</h2><p class="hint">基本面指标按最新年报计算；任何一项变成「注意」，按规则停止加格。</p>
          <table><thead><tr><th>项目</th><th class="num">现在</th><th>规则</th><th></th></tr></thead><tbody>${monRows || '<tr><td colspan="4" class="empty">—</td></tr>'}</tbody></table>
          ${plan ? `<h2 style="margin-top:16px">如果今天开始</h2><p class="hint">现价 ${num(plan.price_now)}（${esc(plan.price_date)}）。每跌 ${esc(RUN.rules.grid.step_pct)}% 加一格，最多 ${esc(RUN.rules.grid.max_lots)} 格。</p>
            <table><tbody><tr><td>各格价格</td><td>${plan.levels.map((x) => num(x)).join(" → ")}</td></tr>
            <tr><td>买满后平均成本</td><td>${num(plan.avg_cost_if_full)}</td></tr>
            <tr><td>止损线（买满后）</td><td>${plan.stop_line_if_full ? num(plan.stop_line_if_full) : "未设止损"}</td></tr>
            <tr><td>估值回到中位数的大致价格</td><td>${plan.target_price_at_median ? num(plan.target_price_at_median) : "—"}</td></tr></tbody></table>` : ""}
        </div>
        <div class="panel"><h2>AI 查的原因</h2>${cardHtml}</div>
        <div class="panel"><h2>现金流（最近 ${esc(RUN.rules.cashflow.years)} 个财年）</h2>
          <table><thead><tr><th>财年</th><th class="num">经营现金流</th><th class="num">资本开支</th><th class="num">自由现金流</th><th class="num">归母净利润</th></tr></thead><tbody>${yearRows || '<tr><td colspan="5" class="empty">—</td></tr>'}</tbody></table></div>
        <div class="panel"><h2>每一步的判断</h2><table><tbody>${stepRows}</tbody></table></div>
        <div class="panel panel--wide"><h2>回放中每一轮</h2><p class="hint">「每轮收益」按实际投入算；「占预算」按全部格子的预算算。</p>
          <div class="table-wrap"><table><thead><tr><th>起止</th><th class="num">格数</th><th class="num">平均成本</th><th class="num">卖出价</th><th class="num">每轮收益</th><th class="num">占预算</th><th class="num">天数</th><th>卖出原因</th></tr></thead>
          <tbody>${tradeRows || '<tr><td colspan="8" class="empty">回放期间没有完成的一轮</td></tr>'}${op ? `<tr><td>${esc(op.start)} → 至今</td><td class="num">${op.lots}</td><td class="num">${num(op.avg_cost)}</td><td class="num">现价 ${num(op.last_price)}</td><td class="num">${signed(op.return_on_invested)}</td><td class="num">${signed(op.return_on_budget)}</td><td></td><td>持有中${op.halted ? "（已停止加格）" : ""}</td></tr>` : ""}</tbody></table></div></div>
      </div>`;

    const c1 = document.getElementById("c1");
    const drawCorridor = (m) => { clearCharts(); corridorChart(c1, d.valuation_paths[m] || []); if (rp.ok) replayChart(document.getElementById("c2"), d); };
    if (metrics.length) drawCorridor(used[0] && d.valuation_paths[used[0]] ? used[0] : metrics[0]);
    else if (rp.ok) replayChart(document.getElementById("c2"), d);
    document.querySelectorAll("#mseg button").forEach((b) => {
      if (used.length && b.dataset.m === used[0]) { document.querySelectorAll("#mseg button").forEach((x) => x.classList.remove("on")); b.classList.add("on"); }
      b.addEventListener("click", () => {
        document.querySelectorAll("#mseg button").forEach((x) => x.classList.remove("on"));
        b.classList.add("on"); drawCorridor(b.dataset.m);
      });
    });
  }

  // ---------- 原因卡 ----------
  async function renderReasons() {
    setNav("reasons");
    const fin = finalistRows();
    const rows = fin.map((s) => `<tr class="click" data-sym="${esc(s.symbol)}"><td><b>${esc(s.name)}</b> <span class="muted">${esc(s.symbol)}</span></td>
      <td>${verdictTag(s.reason)}</td><td>${s.reason ? esc(s.reason.updated) : "—"}</td></tr>`).join("");
    const probs = (RUN.card_problems || []).map((p) => `<li>${esc(p)}</li>`).join("");
    app.innerHTML = header("原因卡", "AI 上网查清「为什么便宜」，判断是暂时性还是结构性") +
      `<div class="panel"><h2>怎么让 AI 查</h2><p>每次运行后，程序会把还没有原因卡的股票写进 <code>reasons/_queue.md</code>。对你的 AI（Claude Code、Codex 等）说：</p>
      <pre class="code">打开 reasons/_queue.md，按里面的做法把名单上的股票逐只查完，写成原因卡，然后运行 python -m avr check 和 python -m avr run。</pre>
      <p class="hint">每张卡必须写出处（标题、链接、发布日期）；格式见 avr/reasons.py 开头。</p></div>
      ${probs ? `<div class="panel"><h2>格式有问题的卡</h2><ul>${probs}</ul></div>` : ""}
      <div class="panel"><h2>通过筛选的股票</h2><table><thead><tr><th>公司</th><th>判断</th><th>写于</th></tr></thead><tbody>${rows || '<tr><td colspan="3" class="empty">没有</td></tr>'}</tbody></table></div>`;
    app.querySelectorAll("tr.click").forEach((tr) => tr.addEventListener("click", () => { location.hash = "#/stock/" + encodeURIComponent(tr.dataset.sym); }));
  }

  // ---------- 规则 ----------
  async function renderRules() {
    setNav("rules");
    let r = { text: "", settings: "" };
    try { r = await getJSON("/api/rules"); } catch (e) { /* 显示空 */ }
    const live = JSON.stringify(RUN.rules, null, 2);
    app.innerHTML = header("规则", "所有门槛都在 config/rules.yaml，数据设置在 config/settings.yaml") +
      `<div class="panel"><h2>怎么改</h2><p>直接告诉你的 AI 想怎么改，例如：</p>
      <pre class="code">把估值门槛从 10% 分位改成 20%，现金流只要求 3 年为正，网格每跌 10% 加一格。改完检查并重跑。</pre>
      <p class="hint">AI 会按项目里的 AGENTS.md 改 config/rules.yaml，然后运行 python -m avr check 和 python -m avr run。网页本身不能改规则，避免误操作。</p></div>
      <div class="grid"><div class="panel"><h2>config/rules.yaml（文件现状）</h2><pre class="code">${esc(r.text)}</pre></div>
      <div class="panel"><h2>这次结果用的规则</h2><p class="hint">如果和左边不同，说明改了规则还没重跑。</p><pre class="code">${esc(live)}</pre></div></div>`;
  }

  function renderAbout() {
    setNav("about");
    app.innerHTML = header("说明", "") + `<div class="panel"><h2>这个看板做什么</h2>
      <p>一套 A 股和港股的「价值回归」策略演示，分五步：</p><ol>
      <li><b>估值信号</b>：当前 PB 或 PE 在自身过去 10 年里的分位够低。周期股只看 PB，因为盈利在谷底时 PE 反而高。</li>
      <li><b>行业适用</b>：排除金融（银行、保险、券商、交易所等）和地产，它们的现金流和负债结构跟普通公司不同，第 3 步的规则不适用。</li>
      <li><b>现金流</b>：经营现金流、自由现金流连续为正，利润有现金支撑，负债不重。用来挡住「便宜是因为真的不行了」的价值陷阱。</li>
      <li><b>AI 查原因</b>：由你自己的 AI 上网查，判断便宜的原因是暂时性还是结构性，写成带出处的原因卡。</li>
      <li><b>网格回放和监控</b>：按规则回放过去几年：信号出现买第一格，每跌一段加一格，估值回到中位数卖出，基本面变坏停止加格。</li></ol>
      <h2>回放怎么避免「事后诸葛亮」</h2><p>每一天只用当天以前的估值历史算分位，只用当天已经公布的年报判断现金流，信号在收盘后才知道、下一个交易日开盘才成交。</p>
      <h2>局限</h2><ul><li>免费数据可能有缺漏和误差；估值历史约 10 年，每周一个点左右。</li>
      <li>回放用前复权价格（已含分红再投入），不计交易费用和停牌；股票池用的是现在的成分股（会高估历史表现）。</li>
      <li>这是方法演示，不是投资建议。</li></ul>
      <h2>数据来源</h2><p>默认用 <a href="https://github.com/akfamily/akshare" target="_blank" rel="noopener noreferrer">AKShare</a>（中证指数官网成分股、百度股市通估值、新浪行情、东方财富财报、巨潮行业）。图表用 TradingView Lightweight Charts。</p></div>`;
  }

  // ---------- 路由 ----------
  async function route() {
    clearCharts();
    const h = location.hash || "#/";
    try {
      if (!RUN) RUN = await getJSON("/api/run");
    } catch (e) {
      app.innerHTML = `<div class="panel"><h2>还没有结果</h2><p>${esc(e.message)}</p></div>`;
      return;
    }
    window.scrollTo(0, 0);
    if (h.startsWith("#/stock/")) return renderStock(decodeURIComponent(h.slice(8)));
    if (h === "#/all") return renderAll();
    if (h === "#/reasons") return renderReasons();
    if (h === "#/rules") return renderRules();
    if (h === "#/about") return renderAbout();
    return renderHome();
  }
  window.addEventListener("hashchange", route);
  route();
})();
