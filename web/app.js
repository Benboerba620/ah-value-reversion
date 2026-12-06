/* 价值回归看板前端：读 /api/*，不改任何数据。所有外部文字都经过 esc() 转义。
   图：时间序列用 Lightweight Charts；四象限、区间、柱状图是手写 SVG（不引入新的库）。 */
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
  function isNum(v) { return v != null && !isNaN(v) && isFinite(v); }
  function num(v, d) { return isNum(v) ? Number(v).toFixed(d == null ? 2 : d) : "—"; }
  function signed(v) {
    if (!isNum(v)) return "—";
    const s = (v * 100).toFixed(1) + "%";
    return `<span class="${v > 0 ? "up" : v < 0 ? "down" : ""}">${v > 0 ? "+" : ""}${esc(s)}</span>`;
  }
  function signedText(v) { return isNum(v) ? (v > 0 ? "+" : "") + (v * 100).toFixed(1) + "%" : "—"; }
  function yi(v) { return isNum(v) ? (v / 1e8).toFixed(Math.abs(v) >= 1e10 ? 0 : 1) + " 亿" : "—"; }
  function safeUrl(u) { return /^https?:\/\//i.test(u || "") ? u : null; }
  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  async function getJSON(url) {
    const r = await fetch(url, { cache: "no-store" });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.error || ("HTTP " + r.status));
    return body;
  }
  function clearCharts() { charts.forEach((c) => { try { c.remove(); } catch (e) { /* 已移除 */ } }); charts = []; }
  function go(sym) { location.hash = "#/stock/" + encodeURIComponent(sym); }
  function view(s, m) { return (((s.steps || {}).valuation || {}).metrics || {}).views ? s.steps.valuation.metrics.views[m] || {} : {}; }
  function roicOf(s) { return s.roic && isNum(s.roic.roic) ? s.roic.roic : null; }
  function verdictTag(r) {
    if (!r) return '<span class="tag tag--muted">未查原因</span>';
    const cls = r.verdict === "temporary" ? "tag--good" : r.verdict === "structural" ? "tag--bad" : "tag--warn";
    return `<span class="tag ${cls}">${esc(r.verdict_text)}${r.stale ? "（过期）" : ""}</span>`;
  }
  function stepTitle(name) {
    const f = (RUN.funnel || []).find((x) => x.step === name);
    return f ? f.title : name;
  }
  function setNav(page) { document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.page === page)); }
  function header(title, sub) {
    const demo = RUN && RUN.serving_mode === "demo";
    const scope = { sample: `典型公司 ${RUN ? RUN.universe_size : ""} 只`, symbols: "指定的股票", universe: "完整股票池" }[RUN && RUN.scope] || "";
    const chips = RUN ? [
      demo ? '<span class="chip chip--demo">演示数据（虚构公司）</span>' : '<span class="chip">真实数据</span>',
      scope && !demo ? `<span class="chip">${esc(scope)}</span>` : "",
      `<span class="chip">参考日期 ${esc(RUN.as_of)}</span>`,
      `<span class="chip">生成于 ${esc(RUN.generated_at)}</span>`,
    ].join("") : "";
    return `<div class="topbar"><div><h1>${esc(title)}</h1>${sub ? `<div class="sub">${sub}</div>` : ""}</div><div class="chips">${chips}</div></div>`;
  }
  function baseChart(el, height) {
    const chart = LC.createChart(el, {
      autoSize: true, height: height,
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

  // ---------- 悬停提示：图上的元素带 data-tip（已转义的 HTML）和 data-href ----------
  const tip = document.createElement("div");
  tip.className = "tooltip";
  document.body.appendChild(tip);
  document.addEventListener("mousemove", (e) => {
    const t = e.target.closest ? e.target.closest("[data-tip]") : null;
    if (!t) { tip.classList.remove("show"); return; }
    tip.innerHTML = t.getAttribute("data-tip");
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let x = e.clientX + 14, y = e.clientY + 14;
    if (x + w > window.innerWidth - 8) x = e.clientX - w - 14;
    if (y + h > window.innerHeight - 8) y = e.clientY - h - 14;
    tip.style.left = x + "px"; tip.style.top = y + "px";
    tip.classList.add("show");
  });
  document.addEventListener("click", (e) => {
    const t = e.target.closest ? e.target.closest("[data-href]") : null;
    if (t) { location.hash = t.getAttribute("data-href"); return; }
    const u = e.target.closest ? e.target.closest("[data-url]") : null;
    if (u && safeUrl(u.getAttribute("data-url"))) window.open(u.getAttribute("data-url"), "_blank", "noopener");
  });
  function tipHtml(title, rows, foot) {
    return esc(`<b>${esc(title)}</b>` + rows.map(([k, v]) => `<div><span class="k">${esc(k)}</span> ${esc(v)}</div>`).join("") +
      (foot ? `<div class="k" style="margin-top:4px">${esc(foot)}</div>` : ""));
  }

  // ---------- 股票分组：图上的颜色按「走到哪一步」 ----------
  const GROUPS = {
    pass: { label: "通过全部筛选", color: "--cat-1", r: 7 },
    later: { label: "估值够低，但没过行业或现金流", color: "--cat-2", r: 5 },
    dear: { label: "估值不够低", color: "--muted", r: 4 },
    na: { label: "数据不足", color: "--muted", r: 4, hollow: true },
  };
  function groupOf(s) {
    if (s.status === "passed") return "pass";
    if (s.status === "missing" || s.status === "error") return "na";
    return s.stopped_at === (RUN.rules.pipeline || [])[0] ? "dear" : "later";
  }
  function legendHtml(keys) {
    return keys.map((k) => {
      const g = GROUPS[k];
      return `<span class="legend-item"><i class="dot${g.hollow ? " dot--hollow" : ""}" style="background:var(${g.color})"></i>${esc(g.label)}</span>`;
    }).join("");
  }
  function stockTip(s, extra) {
    const pe = view(s, "pe_ttm"), pb = view(s, "pb");
    const rows = [["PE", isNum(pe.value) ? num(pe.value, 1) : "—"], ["ROIC", roicOf(s) != null ? num(roicOf(s), 1) + "%" : "算不出"],
      ["PB", isNum(pb.value) ? num(pb.value, 2) + (isNum(pb.percentile) ? `（近 ${num(pb.history_years, 0)} 年 ${num(pb.percentile, 0)}% 分位）` : "") : "—"],
      ["走到", s.status === "passed" ? "通过全部筛选" : `卡在「${stepTitle(s.stopped_at)}」`]].concat(extra || []);
    return tipHtml(`${s.name} ${s.symbol}`, rows, s.status === "passed" ? "点击看详情" : "点击看每一步的判断");
  }

  // ---------- PE–ROIC 四象限 ----------
  function quadrantSVG(stocks, opts) {
    const W = 900, H = 470, L = 54, R = 18, T = 18, B = 44, w = W - L - R, h = H - T - B;
    const pts = [], skipped = { pe: 0, roic: 0 };
    stocks.forEach((s) => {
      const pe = view(s, "pe_ttm").value, ro = roicOf(s);
      if (!isNum(pe) || pe <= 0) { skipped.pe++; return; }
      if (ro == null) { skipped.roic++; return; }
      pts.push({ s, pe, ro, g: groupOf(s) });
    });
    if (!pts.length) return { svg: '<div class="empty">没有同时有 PE 和 ROIC 的股票</div>', skipped, sweet: [] };
    const peLine = isNum(opts.peLine) ? opts.peLine : median(pts.map((p) => p.pe));
    const roLine = opts.roicLine;
    const X0 = 3, X1 = 80;
    const ys = pts.map((p) => p.ro);
    const Y0 = clamp(Math.floor(Math.min(0, Math.min.apply(null, ys)) / 5) * 5, -10, 0);
    const Y1 = clamp(Math.ceil(Math.max(roLine + 10, Math.max.apply(null, ys)) / 5) * 5, 20, 45);
    const xs = (v) => L + (Math.log(clamp(v, X0, X1)) - Math.log(X0)) / (Math.log(X1) - Math.log(X0)) * w;
    const yv = (v) => T + (1 - (clamp(v, Y0, Y1) - Y0) / (Y1 - Y0)) * h;
    const px = xs(peLine), py = yv(roLine);
    let o = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="PE 与 ROIC 四象限图">`;
    // 四块底色和标签
    o += `<rect x="${L}" y="${T}" width="${px - L}" height="${py - T}" fill="var(--quad-sweet-bg)" stroke="var(--quad-sweet-border)" stroke-dasharray="3 3"/>`;
    o += `<rect x="${L}" y="${py}" width="${px - L}" height="${T + h - py}" fill="var(--quad-trap-bg)"/>`;
    o += `<rect x="${px}" y="${py}" width="${L + w - px}" height="${T + h - py}" fill="var(--quad-bad-bg)"/>`;
    const ql = (x, y, anchor, t1, t2, color) => `<text x="${x}" y="${y}" text-anchor="${anchor}" font-size="13" font-weight="700" fill="var(${color})">${esc(t1)}</text>` +
      `<text x="${x}" y="${y + 15}" text-anchor="${anchor}" font-size="11" fill="var(--muted)">${esc(t2)}</text>`;
    o += ql(L + 10, T + 18, "start", "便宜且回报高", "最值得细看", "--good");
    o += ql(L + w - 10, T + 18, "end", "贵但回报高", "好公司，价格不低", "--text-secondary");
    o += ql(L + 10, T + h - 24, "start", "便宜但回报低", "小心价值陷阱", "--warning");
    o += ql(L + w - 46, T + h - 24, "end", "贵且回报低", "", "--muted");
    // 坐标轴
    [3, 5, 8, 10, 15, 20, 30, 50, 80].forEach((t) => {
      const x = xs(t);
      o += `<line x1="${x}" x2="${x}" y1="${T}" y2="${T + h}" stroke="var(--gridline)"/>` +
        `<text x="${x}" y="${T + h + 16}" text-anchor="middle" font-size="11" fill="var(--muted)">${t === 80 ? "≥80" : t}</text>`;
    });
    for (let t = Y0; t <= Y1; t += (Y1 - Y0 > 30 ? 10 : 5)) {
      const y = yv(t);
      o += `<line x1="${L}" x2="${L + w}" y1="${y}" y2="${y}" stroke="var(--gridline)"/>` +
        `<text x="${L - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="var(--muted)">${t}%</text>`;
    }
    if (Y0 < 0) o += `<line x1="${L}" x2="${L + w}" y1="${yv(0)}" y2="${yv(0)}" stroke="var(--baseline)"/>`;
    o += `<text x="${L + w / 2}" y="${H - 6}" text-anchor="middle" font-size="12" fill="var(--text-secondary)">PE（滚动市盈率，对数刻度）→ 越往右越贵</text>`;
    o += `<text transform="translate(14 ${T + h / 2}) rotate(-90)" text-anchor="middle" font-size="12" fill="var(--text-secondary)">ROIC（投入资本回报率）→ 越往上越好</text>`;
    // 分界线
    o += `<line x1="${px}" x2="${px}" y1="${T}" y2="${T + h}" stroke="var(--baseline)" stroke-width="1.5" stroke-dasharray="5 4"/>` +
      `<text x="${px + 4}" y="${T + h - 6}" font-size="11" fill="var(--muted)">PE ${num(peLine, 1)}${isNum(opts.peLine) ? "" : "（中位数）"}</text>`;
    o += `<line x1="${L}" x2="${L + w}" y1="${py}" y2="${py}" stroke="var(--baseline)" stroke-width="1.5" stroke-dasharray="5 4"/>` +
      `<text x="${L + w - 4}" y="${py - 5}" text-anchor="end" font-size="11" fill="var(--muted)">ROIC ${num(roLine, 0)}%</text>`;
    // 点：通过的最后画，压在最上面
    const order = { na: 0, dear: 1, later: 2, pass: 3 };
    pts.sort((a, b) => order[a.g] - order[b.g]);
    const labels = [];
    pts.forEach((p) => {
      const g = GROUPS[p.g], x = xs(p.pe), y = yv(p.ro);
      const out = p.pe > X1 || p.pe < X0 || p.ro > Y1 || p.ro < Y0;
      const color = `var(${g.color})`;
      const t = stockTip(p.s, out ? [["注意", "数值超出图的范围，画在边上"]] : []);
      const mark = out ? `<path d="M${x} ${y - g.r - 1}L${x + g.r + 1} ${y}L${x} ${y + g.r + 1}L${x - g.r - 1} ${y}Z" fill="${color}" stroke="var(--surface-1)" stroke-width="1.5"/>` :
        g.hollow ? `<circle cx="${x}" cy="${y}" r="${g.r}" fill="var(--surface-1)" stroke="${color}" stroke-width="1.5" stroke-dasharray="2 2"/>` :
          `<circle cx="${x}" cy="${y}" r="${g.r}" fill="${color}" fill-opacity="${p.g === "pass" ? 0.95 : 0.7}" stroke="var(--surface-1)" stroke-width="1.5"/>`;
      o += `<g class="pt" data-tip="${t}" data-href="#/stock/${esc(encodeURIComponent(p.s.symbol))}"><circle cx="${x}" cy="${y}" r="${Math.max(g.r + 5, 9)}" fill="transparent"/>${mark}</g>`;
      // 股票少（典型公司案例）时每只都标名字；多的时候只标通过筛选的，其余悬停看
      if (p.g === "pass") labels.push({ x, y, r: g.r, text: p.s.name, pri: 0 });
      else if (pts.length <= 30) labels.push({ x, y, r: g.r, text: p.s.name, pri: 1 });
    });
    // 名字标签：先标通过筛选的，再标左上象限的；和已有标签重叠就不标
    const placed = [];
    labels.sort((a, b) => a.pri - b.pri).slice(0, 30).forEach((lb) => {
      const tw = lb.text.length * 12 + 4, th = 14;
      const tries = [[lb.x + lb.r + 4, lb.y - th / 2], [lb.x - lb.r - 4 - tw, lb.y - th / 2], [lb.x - tw / 2, lb.y - lb.r - th - 2], [lb.x - tw / 2, lb.y + lb.r + 2]];
      for (const [bx, by] of tries) {
        if (bx < L || bx + tw > L + w || by < T || by + th > T + h) continue;
        if (placed.some((q) => bx < q.x + q.w && bx + tw > q.x && by < q.y + q.h && by + th > q.y)) continue;
        placed.push({ x: bx, y: by, w: tw, h: th });
        o += `<text class="halo" x="${bx + 2}" y="${by + 11}" font-size="12" font-weight="${lb.pri ? 500 : 650}" fill="var(--text-primary)" pointer-events="none">${esc(lb.text)}</text>`;
        break;
      }
    });
    o += "</svg>";
    const sweet = pts.filter((p) => p.pe <= peLine && p.ro >= roLine);
    return { svg: o, skipped, sweet, peLine };
  }
  function median(a) {
    const b = a.slice().sort((x, y) => x - y);
    return b.length ? (b.length % 2 ? b[(b.length - 1) / 2] : (b[b.length / 2 - 1] + b[b.length / 2]) / 2) : null;
  }

  // ---------- PB 历史区间（每行一只：近 10 年最低到最高，当前在哪）----------
  function pbRangeSVG(rows) {
    const W = 900, rowH = 26, T = 30, L = 190, Rw = 200, w = W - L - Rw - 10;
    const H = T + rows.length * rowH + 8;
    const xs = (v) => L + clamp(v, 0, 1) * w;
    let o = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="PB 历史区间图">`;
    [[0, "近 10 年最低"], [0.5, ""], [1, "最高"]].forEach(([t, lab]) => {
      const x = xs(t);
      o += `<line x1="${x}" x2="${x}" y1="${T - 6}" y2="${H - 6}" stroke="var(--gridline)"/>`;
      if (lab) o += `<text x="${x}" y="${T - 12}" text-anchor="${t === 0 ? "start" : "end"}" font-size="11" fill="var(--muted)">${esc(lab)}</text>`;
    });
    o += `<text x="${W - 4}" y="${T - 12}" text-anchor="end" font-size="11" fill="var(--muted)">当前 PB · 分位</text>`;
    rows.forEach((r, i) => {
      // 个别股票历史上有极端高的 PB（多半是借壳、亏损年份），按它画会把其余部分挤成一团：右端最多画到 p90 再加 1.5 倍中间区间
      const v = r.v, top = Math.min(v.high, v.p90 + 1.5 * (v.p90 - v.p10)), cut = v.high > top + 1e-9;
      const span = top - v.low || 1, pos = (x) => (x - v.low) / span;
      const y = T + i * rowH + rowH / 2, g = GROUPS[groupOf(r.s)];
      const t = tipHtml(`${r.s.name} ${r.s.symbol}`, [["当前 PB", num(v.value, 2)], ["近 10 年区间", `${num(v.low, 2)} ~ ${num(v.high, 2)}${cut ? "（最高值太极端，图里没画全）" : ""}`],
        ["中间 80% 的时候", `${num(v.p10, 2)} ~ ${num(v.p90, 2)}`], ["中位数", num(v.median, 2)], ["分位", num(v.percentile, 0) + "%"]], "点击看详情");
      o += `<g class="hit-row" data-tip="${t}" data-href="#/stock/${esc(encodeURIComponent(r.s.symbol))}">` +
        `<rect class="row-bg" x="0" y="${y - rowH / 2}" width="${W}" height="${rowH}" rx="4"/>` +
        `<text x="${L - 48}" y="${y + 4}" text-anchor="end" font-size="12" fill="var(--text-primary)" font-weight="${r.s.status === "passed" ? 650 : 400}">${esc(r.s.name)}</text>` +
        `<line x1="${xs(0)}" x2="${xs(1)}" y1="${y}" y2="${y}" stroke="var(--surface-3)" stroke-width="6" stroke-linecap="round"/>` +
        `<rect x="${xs(pos(v.p10))}" y="${y - 5}" width="${Math.max(1, xs(pos(v.p90)) - xs(pos(v.p10)))}" height="10" rx="3" fill="var(--band-fill)" stroke="var(--band-edge)"/>` +
        `<line x1="${xs(pos(v.median))}" x2="${xs(pos(v.median))}" y1="${y - 7}" y2="${y + 7}" stroke="var(--text-secondary)" stroke-width="2"/>` +
        `<circle cx="${xs(pos(v.value))}" cy="${y}" r="5.5" fill="var(${g.color})" stroke="var(--surface-1)" stroke-width="2"/>` +
        `<text x="${xs(0) - 8}" y="${y + 4}" text-anchor="end" font-size="10.5" fill="var(--muted)">${num(v.low, 2)}</text>` +
        `<text x="${xs(1) + 8}" y="${y + 4}" font-size="10.5" fill="var(--muted)">${cut ? "» " : ""}${num(v.high, 2)}</text>` +
        `<text x="${W - 4}" y="${y + 4}" text-anchor="end" font-size="12" fill="var(--text-secondary)"><tspan font-weight="650" fill="var(--text-primary)">${num(v.value, 2)}</tspan> · ${num(v.percentile, 1)}% 分位</text></g>`;
    });
    return o + "</svg>";
  }

  // ---------- 小图：分位条、回放对比条 ----------
  function pctBarSVG(p, thr) {
    const W = 260, H = 22, xs = (v) => 2 + clamp(v, 0, 100) / 100 * (W - 4);
    return `<svg viewBox="0 0 ${W} ${H}"><rect x="2" y="8" width="${W - 4}" height="6" rx="3" fill="var(--surface-3)"/>` +
      `<rect x="2" y="8" width="${xs(thr) - 2}" height="6" rx="3" fill="var(--good-soft)"/>` +
      `<line x1="${xs(thr)}" x2="${xs(thr)}" y1="4" y2="18" stroke="var(--good)" stroke-dasharray="2 2"/>` +
      (isNum(p) ? `<circle cx="${xs(p)}" cy="11" r="6" fill="var(--cat-1)" stroke="var(--surface-1)" stroke-width="2"/>` : "") + "</svg>";
  }
  function vsBarsSVG(a, b, scale) {
    // 两根横条：上面是按规则回放，下面是一直持有。红涨绿跌；同一页的卡片共用刻度 scale，方便横向比较
    const W = 260, H = 40, mid = W / 2, m = Math.max(0.1, scale || Math.abs(a || 0), Math.abs(b || 0));
    const bar = (v, y, solid) => {
      if (!isNum(v)) return "";
      const len = Math.max(1.5, Math.abs(v) / m * (mid - 4)), c = v >= 0 ? "--critical" : "--good";
      return `<rect x="${v >= 0 ? mid : mid - len}" y="${y}" width="${len}" height="12" rx="3" fill="var(${c})" fill-opacity="${solid ? 0.9 : 0.35}"/>`;
    };
    return `<svg viewBox="0 0 ${W} ${H}">${bar(a, 4, true)}${bar(b, 22, false)}<line x1="${mid}" x2="${mid}" y1="0" y2="${H}" stroke="var(--baseline)"/>` +
      `<text x="2" y="14" font-size="10" fill="var(--muted)">规则</text><text x="2" y="32" font-size="10" fill="var(--muted)">持有</text></svg>`;
  }
  function scoreRing(v) {
    const r = 16, c = 2 * Math.PI * r, f = clamp((v || 0) / 100, 0, 1);
    return `<svg width="44" height="44" viewBox="0 0 44 44" aria-label="打分 ${num(v, 0)}"><circle cx="22" cy="22" r="${r}" fill="none" stroke="var(--surface-3)" stroke-width="5"/>` +
      `<circle cx="22" cy="22" r="${r}" fill="none" stroke="var(--cat-1)" stroke-width="5" stroke-linecap="round" stroke-dasharray="${f * c} ${c}" transform="rotate(-90 22 22)"/>` +
      `<text x="22" y="26" text-anchor="middle" font-size="12" font-weight="700" fill="var(--text-primary)">${num(v, 0)}</text></svg>`;
  }
  function roicMini(ro) {
    if (ro == null) return '<span class="muted">—</span>';
    const line = isNum((RUN.rules.charts || {}).quadrant_roic) ? RUN.rules.charts.quadrant_roic : 10, W = 64, m = 30;
    const len = clamp(ro, 0, m) / m * W, c = ro >= line ? "--good" : "--warning";
    return `<div style="font-size:12px;font-variant-numeric:tabular-nums">${num(ro, 1)}%</div><svg width="${W}" height="8" viewBox="0 0 ${W} 8"><rect width="${W}" height="6" y="1" rx="3" fill="var(--surface-3)"/>` +
      `<rect width="${Math.max(2, len)}" height="6" y="1" rx="3" fill="var(${c})"/><line x1="${line / m * W}" x2="${line / m * W}" y1="0" y2="8" stroke="var(--text-secondary)" stroke-dasharray="2 1"/></svg>`;
  }
  function stepsHtml(s) {
    const pipe = RUN.rules.pipeline || [];
    const cells = pipe.map((name) => {
      const st = s.steps[name];
      const cls = !st ? "" : st.passed === true ? "ok" : st.passed === false ? "no" : "na";
      return `<i class="${cls}" title="${esc(stepTitle(name))}：${st ? (st.passed === true ? "过" : st.passed === false ? "没过" : "数据不足") : "没走到"}"></i>`;
    }).join("");
    const done = pipe.filter((n) => s.steps[n] && s.steps[n].passed === true).length;
    return `<div class="steps">${cells}<span>${done}/${pipe.length}</span></div>`;
  }

  // ---------- 总览 ----------
  function renderFunnel() {
    const total = RUN.universe_size || 1;
    const seg = (n, color, extra) => n ? `<div style="width:${n / total * 100}%;background:var(${color});${extra || ""}" title="${n} 只"></div>` : "";
    const rows = (RUN.funnel || []).map((f, i) => {
      const failed = f.failed, miss = Math.max(0, f.entered - f.passed - f.failed);
      return `<div class="funnel__row"><div class="funnel__label">${i + 1}. ${esc(f.title)}</div>
        <div class="funnel__bar" style="display:flex;gap:2px;background:transparent">${seg(f.passed, "--cat-1", "border-radius:6px 0 0 6px")}${seg(failed, "--cat-2", "opacity:.55")}${seg(miss, "--muted", "opacity:.35")}</div>
        <div class="funnel__nums">${f.entered} → <b>${f.passed}</b> 只通过 · ${failed} 只没过${miss ? ` · ${miss} 只数据不足` : ""}</div></div>`;
    }).join("");
    return `<div class="funnel__row"><div class="funnel__label">股票池</div><div class="funnel__bar"><div class="funnel__fill" style="width:100%"></div></div><div class="funnel__nums">${RUN.universe_size} 只</div></div>${rows}
      <div class="legend-items" style="margin-top:4px;font-size:12px;color:var(--text-secondary)"><span class="legend-item"><i class="swatch" style="background:var(--cat-1)"></i>通过，进入下一步</span><span class="legend-item"><i class="swatch" style="background:var(--cat-2);opacity:.55"></i>这一步没过</span><span class="legend-item"><i class="swatch" style="background:var(--muted);opacity:.35"></i>数据不足</span></div>`;
  }
  function finalistRows() {
    const by = {};
    (RUN.stocks || []).forEach((s) => { by[s.symbol] = s; });
    return (RUN.finalists || []).map((sym) => by[sym]).filter(Boolean);
  }
  function pbRows(list) {
    return list.map((s) => ({ s, v: view(s, "pb") })).filter((r) => r.v.ok && isNum(r.v.low) && isNum(r.v.high));
  }
  function renderHome() {
    setNav("home");
    const stocks = RUN.stocks || [], fin = finalistRows();
    const ch = RUN.rules.charts || {};
    const q = quadrantSVG(stocks, { peLine: ch.quadrant_pe, roicLine: isNum(ch.quadrant_roic) ? ch.quadrant_roic : 10 });
    const holding = fin.filter((s) => s.holding).length;
    const cheap = stocks.filter((s) => s.stopped_at !== (RUN.rules.pipeline || [])[0] && s.status !== "missing").length;
    const kpi = (k, v, unit, sub, ratio, color, cls) => `<div class="kpi-card ${cls || ""}"><div class="kpi-card__k">${esc(k)}</div>
      <div class="kpi-card__v">${v}<small>${esc(unit)}</small></div><div class="kpi-bar"><i style="width:${clamp(ratio, 0, 1) * 100}%;background:var(${color})"></i></div><div class="kpi-card__sub">${sub}</div></div>`;
    const total = RUN.universe_size || 1;
    const vsScale = Math.max.apply(null, [0.1].concat(fin.map((s) => s.replay ? Math.max(Math.abs(s.replay.total_return_on_budget || 0), Math.abs(s.replay.buy_and_hold || 0)) : 0)));
    const cards = fin.map((s) => {
      const rp = s.replay, pe = view(s, "pe_ttm"), ro = roicOf(s);
      return `<div class="stock-card" data-href="#/stock/${esc(encodeURIComponent(s.symbol))}">
        <div class="stock-card__top"><div><div class="stock-card__title"><span class="rank-pill">#${s.rank}</span>${esc(s.name)}</div>
          <div class="stock-card__meta">${esc(s.symbol)} · ${esc(s.industry || "—")}</div></div>
          ${scoreRing(s.score)}</div>
        <div class="stock-card__block"><div class="stock-card__block-k"><span>估值在自身历史里的分位</span><b>${num(s.percentile, 1)}%</b></div>${pctBarSVG(s.percentile, RUN.rules.valuation.max_percentile)}</div>
        <div class="stock-card__block"><div class="stock-card__block-k"><span>按规则回放 ${rp ? signed(rp.total_return_on_budget) : "—"}</span><span>一直持有 ${rp ? signed(rp.buy_and_hold) : "—"}</span></div>${rp ? vsBarsSVG(rp.total_return_on_budget, rp.buy_and_hold, vsScale) : ""}</div>
        <div class="stock-card__foot"><span>PE ${isNum(pe.value) && pe.value > 0 ? num(pe.value, 1) : "—"} · ROIC ${ro != null ? num(ro, 1) + "%" : "—"}</span>
          <span>${verdictTag(s.reason)} ${s.holding ? '<span class="tag tag--warn">回放持仓中</span>' : ""}</span></div></div>`;
    }).join("");
    const pbAll = pbRows(stocks).sort((a, b) => (a.s.status === "passed" ? 0 : 1) - (b.s.status === "passed" ? 0 : 1) || a.v.percentile - b.v.percentile);
    app.innerHTML = header("总览", "估值够低 → 行业适用 → 现金流过关 → AI 查原因 → 网格回放和监控") +
      `<div class="kpi-grid">
        ${kpi("股票池", RUN.universe_size, "只", `估值够低的 ${cheap} 只`, cheap / total, "--muted")}
        ${kpi("通过全部筛选", fin.length, "只", `占股票池 ${num(fin.length / total * 100, 0)}%`, fin.length / total, "--cat-1")}
        ${kpi("便宜且回报高", q.sweet.length, "只", "四象限图左上角", q.sweet.length / total, "--good", "kpi-card--sweet")}
        ${kpi("回放中持仓", holding, "只", "按规则现在还拿着", fin.length ? holding / fin.length : 0, "--cat-2")}
      </div>
      <div class="panel"><div class="panel__head"><div><h2>PE 和 ROIC 四象限</h2>
        <p class="hint">每个点是一只股票。越往左越便宜（PE 低），越往上赚钱效率越高（ROIC = 税后经营利润 ÷ 股东权益和有息负债）。左上角是「又便宜、回报又高」的。悬停看数字，点击看详情。</p></div></div>
        <div class="svg-wrap">${q.svg}</div>
        <div class="legend-row"><div class="legend-items">${legendHtml(["pass", "later", "dear", "na"])}<span class="legend-item"><i class="dot dot--diamond" style="background:var(--muted)"></i>超出范围，画在边上</span></div>
        <span>${q.skipped.pe ? `${q.skipped.pe} 只亏损或没有 PE` : ""}${q.skipped.pe && q.skipped.roic ? "，" : ""}${q.skipped.roic ? `${q.skipped.roic} 只算不出 ROIC（银行、保险或缺年报）` : ""}${q.skipped.pe || q.skipped.roic ? "，没画在图里" : ""}</span></div></div>
      <div class="panel"><div class="panel__head"><div><h2>PB 在自身 10 年里的位置</h2>
        <p class="hint">每行一只股票，左端是它近 10 年 PB 最低，右端是最高。蓝色带是中间 80% 的时候，竖线是中位数，圆点是现在。圆点越靠左，越接近历史最便宜。</p></div>
        <div class="seg" id="pbseg"><button data-v="pass" class="on">通过筛选的</button><button data-v="all">全部（按位置排序）</button></div></div>
        <div class="svg-wrap svg-wrap--scroll" id="pbrange"></div></div>
      <div class="panel"><h2>筛选漏斗</h2><p class="hint">每一步只看上一步留下来的股票。到「全部股票」页看每只被哪一步筛掉、为什么。</p><div class="funnel">${renderFunnel()}</div></div>
      <div class="panel"><h2>通过全部筛选的股票（${fin.length} 只）</h2>
        <p class="hint">按打分排序：估值越低、自由现金流占利润越高、AI 判断原因越偏暂时性，分越高。回放收益按「全部格子的预算」算。点卡片看详情。</p>
        ${fin.length ? `<div class="stock-cards">${cards}</div>` : '<div class="empty">这次没有股票通过全部筛选。可以到「规则」页看门槛，或换一个股票池。</div>'}
        ${RUN.reason_queue ? `<p class="hint" style="margin-top:12px">有 ${RUN.reason_queue} 只还没有原因卡（或已过期）。对你的 AI 说「把还没有原因卡的股票查清楚为什么便宜」。</p>` : ""}</div>`;
    const drawPb = (mode) => {
      const rows = mode === "pass" ? pbAll.filter((r) => r.s.status === "passed") : pbAll.slice().sort((a, b) => a.v.percentile - b.v.percentile);
      document.getElementById("pbrange").innerHTML = rows.length ? pbRangeSVG(rows) : '<div class="empty">没有可画的股票</div>';
    };
    drawPb(fin.length ? "pass" : "all");
    if (!fin.length) document.querySelectorAll("#pbseg button").forEach((b) => b.classList.toggle("on", b.dataset.v === "all"));
    document.querySelectorAll("#pbseg button").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll("#pbseg button").forEach((x) => x.classList.remove("on"));
      b.classList.add("on"); drawPb(b.dataset.v);
    }));
  }

  // ---------- 全部股票 ----------
  function renderAll() {
    setNav("all");
    const stocks = RUN.stocks || [];
    const counts = { pass: 0, later: 0, dear: 0, na: 0 };
    stocks.forEach((s) => { counts[groupOf(s)]++; });
    const strip = ["pass", "later", "dear", "na"].map((k) => counts[k] ? `<div style="width:${counts[k] / stocks.length * 100}%;background:var(${GROUPS[k].color});opacity:${k === "pass" ? 1 : k === "later" ? 0.8 : 0.35}" data-tip="${esc(esc(GROUPS[k].label) + "：" + counts[k] + " 只")}"></div>` : "").join("");
    app.innerHTML = header("全部股票", `股票池共 ${RUN.universe_size} 只，看每只走到哪一步、为什么停下`) +
      `<div class="panel"><div style="display:flex;height:14px;gap:2px;border-radius:7px;overflow:hidden;margin-bottom:8px">${strip}</div>
        <div class="legend-items" style="font-size:12px;color:var(--text-secondary);margin-bottom:14px">${["pass", "later", "dear", "na"].map((k) => `<span class="legend-item"><i class="dot${GROUPS[k].hollow ? " dot--hollow" : ""}" style="background:var(${GROUPS[k].color})"></i>${esc(GROUPS[k].label)} ${counts[k]}</span>`).join("")}</div>
        <div class="filters"><input id="q" placeholder="搜代码或名称"><span class="seg" id="st">
        <button data-v="" class="on">全部</button><button data-v="passed">通过</button><button data-v="failed">未通过</button><button data-v="missing">数据不足</button></span></div>
        <div class="all-head"><span>公司</span><span>${(RUN.rules.pipeline || []).length} 步筛选走到哪</span><span>估值分位（越左越便宜）</span><span>ROIC</span><span>停下的原因</span></div>
        <div class="all-list" id="rows"></div></div>`;
    let status = "";
    const thr = RUN.rules.valuation.max_percentile;
    const draw = () => {
      const q = (document.getElementById("q").value || "").trim().toLowerCase();
      const list = stocks.filter((s) => (!status || s.status === status || (status === "missing" && s.status === "error")) &&
        (!q || s.symbol.toLowerCase().includes(q) || (s.name || "").toLowerCase().includes(q)));
      document.getElementById("rows").innerHTML = list.slice(0, 800).map((s) => {
        const step = s.stopped_at ? s.steps[s.stopped_at] : null;
        const ro = roicOf(s);
        return `<div class="all-row click" data-href="#/stock/${esc(encodeURIComponent(s.symbol))}">
          <div><div class="all-row__name">${esc(s.name)}</div><div class="all-row__sub">${esc(s.symbol)} · ${s.market === "HK" ? "港股" : "A 股"}</div></div>
          ${stepsHtml(s)}
          <div class="svg-wrap" style="max-width:220px">${pctBarSVG(s.percentile, thr)}</div>
          <div>${roicMini(ro)}</div>
          <div class="all-row__why">${s.status === "passed" ? '<span class="tag tag--good">通过全部筛选</span>' : `<b>${esc(stepTitle(s.stopped_at))}</b>：${esc(step ? step.summary : "")}`}</div></div>`;
      }).join("") || '<div class="empty">没有匹配的股票</div>';
    };
    document.getElementById("q").addEventListener("input", draw);
    document.querySelectorAll("#st button").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll("#st button").forEach((x) => x.classList.remove("on"));
      b.classList.add("on"); status = b.dataset.v; draw();
    }));
    draw();
  }

  // ---------- 个股详情的图 ----------
  function corridorChart(el, path) {
    const chart = baseChart(el, 320);
    const pick = (k) => path.filter((r) => r[k] != null).map((r) => ({ time: r.date, value: r[k] }));
    // p10~p90 之间画成半透明带：先画到 p90 的面积，再用底色把 p10 以下盖住
    const band = chart.addAreaSeries({ lineColor: css("--band-edge"), topColor: css("--band-fill"), bottomColor: css("--band-fill"), lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    const mask = chart.addAreaSeries({ lineColor: css("--band-edge"), topColor: css("--surface-1"), bottomColor: css("--surface-1"), lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    band.setData(pick("p90")); mask.setData(pick("p10"));
    const med = chart.addLineSeries({ color: css("--text-secondary"), lineWidth: 1, lineStyle: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
    med.setData(pick("median"));
    const v = chart.addLineSeries({ color: css("--cat-1"), lineWidth: 2, priceLineVisible: false });
    const vd = pick("value");
    v.setData(vd);
    if (vd.length) v.setMarkers([{ time: vd[vd.length - 1].time, position: "inBar", color: css("--cat-1"), shape: "circle" }]);
    chart.timeScale().fitContent();
  }
  function gaugeSVG(v, label) {
    if (!v || !v.ok || !isNum(v.low)) return '<div class="empty">历史不够长，画不出区间</div>';
    const W = 190, H = 300, T = 24, B = 20, x = 70, h = H - T - B, span = v.high - v.low || 1;
    const ys = (val) => T + (1 - (val - v.low) / span) * h;
    const lab = (val, text, bold) => `<line x1="${x - 14}" x2="${x + 14}" y1="${ys(val)}" y2="${ys(val)}" stroke="var(--text-secondary)" stroke-width="${bold ? 2 : 1}"/>` +
      `<text x="${x + 22}" y="${ys(val) + 4}" font-size="11" fill="var(--muted)">${esc(text)} ${num(val, 2)}</text>`;
    let o = `<svg viewBox="0 0 ${W} ${H}"><text x="6" y="14" font-size="12" font-weight="600" fill="var(--text-secondary)">${esc(label)} 的 10 年区间</text>`;
    o += `<line x1="${x}" x2="${x}" y1="${T}" y2="${T + h}" stroke="var(--surface-3)" stroke-width="10" stroke-linecap="round"/>`;
    o += `<rect x="${x - 9}" y="${ys(v.p90)}" width="18" height="${Math.max(2, ys(v.p10) - ys(v.p90))}" rx="4" fill="var(--band-fill)" stroke="var(--band-edge)"/>`;
    o += lab(v.high, "最高", false) + lab(v.p90, "90%", false) + lab(v.median, "中位", true) + lab(v.p10, "10%", false) + lab(v.low, "最低", false);
    o += `<circle cx="${x}" cy="${ys(v.value)}" r="8" fill="var(--cat-1)" stroke="var(--surface-1)" stroke-width="2.5"/>` +
      `<text x="${x - 14}" y="${ys(v.value) + 4}" text-anchor="end" font-size="12" font-weight="700" fill="var(--cat-1)">现在 ${num(v.value, 2)}</text>`;
    return o + "</svg>";
  }
  function roicBarsSVG(years, line) {
    if (!years || !years.length) return '<div class="empty">算不出 ROIC（银行、保险等，或年报缺少股东权益）</div>';
    const ys0 = years.slice(-10), W = 520, H = 220, L = 40, R = 10, T = 16, B = 26, w = W - L - R, h = H - T - B;
    const vals = ys0.map((y) => y.roic);
    const lo = Math.min(0, Math.floor(Math.min.apply(null, vals) / 5) * 5), hi = Math.max(line + 5, Math.ceil(Math.max.apply(null, vals) / 5) * 5);
    const yv = (v) => T + (1 - (v - lo) / (hi - lo)) * h, bw = Math.min(36, w / ys0.length * 0.6);
    let o = `<svg viewBox="0 0 ${W} ${H}">`;
    for (let t = lo; t <= hi; t += (hi - lo > 30 ? 10 : 5)) o += `<line x1="${L}" x2="${L + w}" y1="${yv(t)}" y2="${yv(t)}" stroke="var(--gridline)"/><text x="${L - 6}" y="${yv(t) + 4}" text-anchor="end" font-size="10.5" fill="var(--muted)">${t}%</text>`;
    o += `<line x1="${L}" x2="${L + w}" y1="${yv(0)}" y2="${yv(0)}" stroke="var(--baseline)"/>`;
    ys0.forEach((y, i) => {
      const cx = L + (i + 0.5) * w / ys0.length, top = yv(Math.max(0, y.roic)), bot = yv(Math.min(0, y.roic));
      const t = tipHtml(`${y.fiscal_year} 财年`, [["ROIC", num(y.roic, 1) + "%"], ["税后经营利润", yi(y.nopat)], ["投入资本", yi(y.capital)]]);
      o += `<g data-tip="${t}"><rect x="${cx - bw / 2}" y="${top}" width="${bw}" height="${Math.max(1.5, bot - top)}" rx="4" fill="var(--cat-3)"/>` +
        `<text x="${cx}" y="${y.roic >= 0 ? top - 4 : bot + 12}" text-anchor="middle" font-size="10.5" fill="var(--text-secondary)">${num(y.roic, 1)}</text>` +
        `<text x="${cx}" y="${H - 8}" text-anchor="middle" font-size="10.5" fill="var(--muted)">${y.fiscal_year}</text></g>`;
    });
    o += `<line x1="${L}" x2="${L + w}" y1="${yv(line)}" y2="${yv(line)}" stroke="var(--good)" stroke-dasharray="5 4"/>` +
      `<rect x="${L + 4}" y="${yv(line) - 9}" width="58" height="18" rx="4" fill="var(--surface-1)" stroke="var(--border)"/><text x="${L + 33}" y="${yv(line) + 4}" text-anchor="middle" font-size="10.5" fill="var(--good)">${line}% 门槛</text>`;
    return o + "</svg>";
  }
  function cashBarsSVG(years) {
    if (!years || !years.length) return '<div class="empty">没有年报数据</div>';
    const keys = [["ocf", "经营现金流", "--cat-1"], ["capex", "资本开支", "--cat-2"], ["fcf", "自由现金流", "--cat-3"], ["net_profit", "归母净利润", "--cat-5"]];
    const W = 520, H = 230, L = 52, R = 10, T = 12, B = 26, w = W - L - R, h = H - T - B;
    const all = []; years.forEach((y) => keys.forEach(([k]) => { if (isNum(y[k])) all.push(y[k]); }));
    const lo = Math.min(0, Math.min.apply(null, all)), hi = Math.max(0, Math.max.apply(null, all)) * 1.08 || 1;
    const yv = (v) => T + (1 - (v - lo) / (hi - lo)) * h, gw = w / years.length, bw = Math.min(14, gw / 5.5);
    let o = `<svg viewBox="0 0 ${W} ${H}">`;
    [lo, (lo + hi) / 2, hi].forEach((t) => { o += `<line x1="${L}" x2="${L + w}" y1="${yv(t)}" y2="${yv(t)}" stroke="var(--gridline)"/><text x="${L - 6}" y="${yv(t) + 4}" text-anchor="end" font-size="10.5" fill="var(--muted)">${esc(yi(t))}</text>`; });
    o += `<line x1="${L}" x2="${L + w}" y1="${yv(0)}" y2="${yv(0)}" stroke="var(--baseline)"/>`;
    years.forEach((y, i) => {
      const x0 = L + i * gw + (gw - bw * 4 - 6) / 2;
      const t = tipHtml(`${y.fiscal_year} 财年`, keys.map(([k, lab]) => [lab, yi(y[k])]));
      o += `<g data-tip="${t}"><rect x="${L + i * gw}" y="${T}" width="${gw}" height="${h}" fill="transparent"/>`;
      keys.forEach(([k, , c], j) => {
        if (!isNum(y[k])) return;
        const top = yv(Math.max(0, y[k])), bot = yv(Math.min(0, y[k]));
        o += `<rect x="${x0 + j * (bw + 2)}" y="${top}" width="${bw}" height="${Math.max(1.5, bot - top)}" rx="3" fill="var(${c})"/>`;
      });
      o += `<text x="${L + (i + 0.5) * gw}" y="${H - 8}" text-anchor="middle" font-size="10.5" fill="var(--muted)">${y.fiscal_year}</text></g>`;
    });
    o += "</svg>";
    return o + `<div class="legend-items" style="font-size:12px;color:var(--text-secondary);margin-top:6px">${keys.map(([, lab, c]) => `<span class="legend-item"><i class="swatch" style="background:var(${c})"></i>${esc(lab)}</span>`).join("")}</div>`;
  }
  function campaignBarsSVG(camps, op) {
    const rows = (camps || []).map((c) => ({ label: `${c.start} → ${c.end}`, v: c.return_on_invested, sub: `${c.lots} 格 · ${c.days} 天 · ${c.exit_reason}`, open: false }));
    if (op) rows.push({ label: `${op.start} → 至今`, v: op.return_on_invested, sub: `${op.lots} 格 · 持有中${op.halted ? "（已停止加格）" : ""}`, open: true });
    if (!rows.length) return '<div class="empty">回放期间没有买入</div>';
    const W = 900, rowH = 30, L = 200, R = 80, T = 6, w = W - L - R, H = T + rows.length * rowH;
    const m = Math.max(0.1, Math.max.apply(null, rows.map((r) => Math.abs(r.v || 0)))), mid = L + w / 2;
    let o = `<svg viewBox="0 0 ${W} ${H}"><line x1="${mid}" x2="${mid}" y1="0" y2="${H}" stroke="var(--baseline)"/>`;
    rows.forEach((r, i) => {
      const y = T + i * rowH, len = Math.abs(r.v || 0) / m * (w / 2 - 4), x = (r.v || 0) >= 0 ? mid : mid - len;
      const color = (r.v || 0) >= 0 ? "--critical" : "--good";
      const t = tipHtml(r.label, [["这一轮收益（按实际投入）", signedText(r.v)], ["", r.sub]]);
      o += `<g data-tip="${t}"><rect x="0" y="${y}" width="${W}" height="${rowH - 4}" fill="transparent"/>` +
        `<text x="${L - 10}" y="${y + 17}" text-anchor="end" font-size="12" fill="var(--text-primary)">${esc(r.label)}</text>` +
        `<rect x="${x}" y="${y + 5}" width="${Math.max(2, len)}" height="${rowH - 14}" rx="4" fill="var(${color})" fill-opacity="${r.open ? 0.45 : 0.85}" ${r.open ? 'stroke="var(' + color + ')" stroke-dasharray="3 2"' : ""}/>` +
        `<text x="${(r.v || 0) >= 0 ? x + len + 6 : x - 6}" y="${y + 17}" text-anchor="${(r.v || 0) >= 0 ? "start" : "end"}" font-size="12" font-weight="650" fill="var(--text-primary)">${esc(signedText(r.v))}</text></g>`;
    });
    return o + "</svg>";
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
  function planRulerSVG(plan) {
    const vals = [plan.price_now].concat(plan.levels || []);
    if (plan.stop_line_if_full) vals.push(plan.stop_line_if_full);
    if (plan.target_price_at_median) vals.push(plan.target_price_at_median);
    const lo = Math.min.apply(null, vals) * 0.96, hi = Math.max.apply(null, vals) * 1.04;
    const W = 520, H = 92, L = 14, R = 14, y = 48, xs = (v) => L + (v - lo) / (hi - lo) * (W - L - R);
    let o = `<svg viewBox="0 0 ${W} ${H}"><line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" stroke="var(--surface-3)" stroke-width="8" stroke-linecap="round"/>`;
    if (plan.stop_line_if_full) o += `<rect x="${L}" y="${y - 4}" width="${xs(plan.stop_line_if_full) - L}" height="8" rx="4" fill="var(--critical-soft)"/>`;
    if (plan.target_price_at_median) o += `<rect x="${xs(plan.price_now)}" y="${y - 4}" width="${Math.max(0, xs(plan.target_price_at_median) - xs(plan.price_now))}" height="8" fill="var(--good-soft)"/>`;
    (plan.levels || []).forEach((v, i) => {
      o += `<g data-tip="${tipHtml(i === 0 ? "第 1 格（现价买入）" : `第 ${i + 1} 格`, [["价格", num(v)]])}"><line x1="${xs(v)}" x2="${xs(v)}" y1="${y - 10}" y2="${y + 10}" stroke="var(--cat-1)" stroke-width="2"/>` +
        `<text x="${xs(v)}" y="${y + 24}" text-anchor="middle" font-size="10" fill="var(--cat-1)">${i + 1}</text></g>`;
    });
    const flag = (v, label, color, up) => `<line x1="${xs(v)}" x2="${xs(v)}" y1="${up ? y - 22 : y + 4}" y2="${up ? y - 4 : y + 22}" stroke="var(${color})" stroke-width="2"/>` +
      `<text x="${xs(v)}" y="${up ? y - 27 : y + 36}" text-anchor="${xs(v) < 70 ? "start" : xs(v) > W - 70 ? "end" : "middle"}" font-size="11" font-weight="600" fill="var(${color})">${esc(label)} ${num(v)}</text>`;
    if (plan.stop_line_if_full) o += flag(plan.stop_line_if_full, "止损", "--critical", true);
    if (plan.target_price_at_median) o += flag(plan.target_price_at_median, "回中位数", "--good", true);
    o += `<circle cx="${xs(plan.price_now)}" cy="${y}" r="7" fill="var(--text-primary)" stroke="var(--surface-1)" stroke-width="2"/>` +
      `<text x="${xs(plan.price_now)}" y="${y - 14}" text-anchor="middle" font-size="11" font-weight="700" fill="var(--text-primary)">现价 ${num(plan.price_now)}</text>`;
    return o + `<text x="${L}" y="${H - 2}" font-size="10" fill="var(--muted)">蓝色刻度 1~${(plan.levels || []).length} 是各格买入价；买满后均价 ${num(plan.avg_cost_if_full)}</text></svg>`;
  }
  function stepFlowHtml(steps) {
    // 每一步一个节点：绿 = 过，橙 = 没过，灰 = 数据不足
    const names = Object.keys(steps);
    return `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px">${names.map((k, i) => {
      const v = steps[k], c = v.passed === true ? "--good" : v.passed === false ? "--warning" : "--muted";
      return `<div style="flex:1;min-width:120px;border-top:4px solid var(${c});background:var(--surface-2);border-radius:6px;padding:7px 9px">
        <div style="font-size:11px;color:var(--muted)">第 ${i + 1} 步</div><div style="font-weight:650">${esc(stepTitle(k))}</div>
        <div style="font-size:12px;color:var(${c})">${v.passed === true ? "过" : v.passed === false ? "没过" : "数据不足"}</div></div>`;
    }).join("")}</div><ul class="hint" style="padding-left:18px;margin:0">${names.map((k) => `<li>${esc(stepTitle(k))}：${esc(steps[k].summary)}</li>`).join("")}</ul>`;
  }
  function monitorHtml(items) {
    if (!items || !items.length) return '<div class="empty">—</div>';
    const bad = items.filter((m) => !m.ok).length;
    return `<div class="monitor-summary monitor-summary--${bad ? "bad" : "ok"}"><i class="lamp${bad ? " lamp--bad" : ""}" style="margin-top:0"></i>${bad ? `${bad} 项需要注意，按规则停止加格` : `${items.length} 项全部正常`}</div>
      <div class="monitor-grid">${items.map((m) => `<div class="monitor-tile${m.ok ? "" : " monitor-tile--bad"}"><i class="lamp${m.ok ? "" : " lamp--bad"}"></i>
        <div><div class="monitor-tile__k">${esc(m.item)}</div><div class="monitor-tile__v">${esc(m.value)}</div><div class="monitor-tile__rule">${esc(m.threshold)}</div></div></div>`).join("")}</div>`;
  }
  function topicsFor(topics, sym) { return (topics || []).filter((t) => t.symbols.indexOf(sym) >= 0); }
  function topicMini(t) {
    const sup = t.evidence.filter((e) => e.direction === "support").length, ag = t.evidence.filter((e) => e.direction === "against").length;
    return `<div class="stock-card__block" style="margin-bottom:8px"><div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
      <a href="#/tracking">${esc(t.title)}</a>${t.example ? '<span class="tag tag--muted">示例</span>' : ""}</div>
      <div class="muted" style="font-size:12px">${t.hypotheses.length} 条假设 · 支持证据 ${sup} · 反对证据 ${ag}</div></div>`;
  }

  async function renderStock(sym) {
    setNav("");
    const rec = (RUN.stocks || []).find((s) => s.symbol === sym);
    let d = null, topics = [];
    try { topics = (await getJSON("/api/tracking")).topics; } catch (e) { /* 没有跟踪 */ }
    try { d = await getJSON("/api/stock/" + encodeURIComponent(sym)); } catch (e) { d = null; }
    const tps = topicsFor(topics, sym);
    const trackPanel = `<div class="panel"><h2>跟踪和假设</h2>${tps.length ? tps.map(topicMini).join("") :
      `<p class="muted">还没有跟踪这只股票。原因卡是 AI 的初步扫描；想持续研究，对你的 AI 说「帮我给 ${esc(sym)} 开一个跟踪，先提三条值得验证的假设」。</p>`}</div>`;
    if (!d) {
      if (!rec) { app.innerHTML = header(sym, "") + '<div class="panel"><p>找不到这只股票。</p></div>'; return; }
      const pb = view(rec, "pb"), pe = view(rec, "pe_ttm"), ro = roicOf(rec);
      app.innerHTML = header(rec.name, `${esc(sym)} · ${esc(rec.industry || "")}`) + `<a class="back" href="#/all">← 全部股票</a>
        <div class="mini-stats"><div class="mini-stat"><div class="mini-stat__k">走到哪一步</div><div class="mini-stat__v">${stepsHtml(rec)}</div></div>
          <div class="mini-stat"><div class="mini-stat__k">PB</div><div class="mini-stat__v">${num(pb.value)}<small>${isNum(pb.percentile) ? num(pb.percentile, 0) + "% 分位" : ""}</small></div></div>
          <div class="mini-stat"><div class="mini-stat__k">PE</div><div class="mini-stat__v">${isNum(pe.value) && pe.value > 0 ? num(pe.value, 1) : "—"}</div></div>
          <div class="mini-stat"><div class="mini-stat__k">ROIC</div><div class="mini-stat__v">${ro != null ? num(ro, 1) + "%" : "—"}</div></div></div>
        <div class="grid"><div class="panel"><h2>每一步的判断</h2><p class="hint">这只股票没有通过全部筛选，所以没有做回放。</p>${stepFlowHtml(rec.steps)}</div>
          <div class="panel"><h2>PB 区间</h2><div class="svg-wrap" style="max-width:240px;margin:auto">${gaugeSVG(pb, "PB")}</div></div>${trackPanel}</div>`;
      return;
    }
    const rp = d.replay || {}, sm = rp.summary || {};
    const used = d.metrics_used || [], metrics = Object.keys(d.valuation_paths || {});
    const names = { pb: "PB 市净率", pe_ttm: "PE 市盈率（TTM）" };
    const views = ((d.steps.valuation || {}).metrics || {}).views || {};
    const cf = (d.steps.cashflow || {}).metrics || {};
    const card = d.reason_card, op = rp.open_position, plan = d.plan;
    const ch = RUN.rules.charts || {}, roLine = isNum(ch.quadrant_roic) ? ch.quadrant_roic : 10;
    const cardHtml = card ? `<p>${verdictTag({ verdict: card.verdict, verdict_text: card.verdict_text, stale: card.stale })}
        <span class="muted">把握：${esc({ low: "低", medium: "中", high: "高" }[card.confidence] || card.confidence)} · 写于 ${esc(card.updated)}</span></p>
        <div class="card-body">${esc(card.body)}</div><h2 style="margin-top:14px">依据</h2><ul class="sources">${card.sources.map((s) => {
          const u = safeUrl(s.url);
          return `<li>${u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(s.title)}</a>` : esc(s.title)} <span class="muted">${esc(s.date)}</span></li>`;
        }).join("")}</ul>` :
      `<p class="muted">还没有原因卡。对你的 AI 说「查一下 ${esc(d.symbol)} 为什么便宜，写成原因卡」，它查完会更新看板。</p>`;
    const first = used[0] && d.valuation_paths[used[0]] ? used[0] : metrics[0];
    const stat = (k, v) => `<div class="mini-stat"><div class="mini-stat__k">${esc(k)}</div><div class="mini-stat__v">${v}</div></div>`;
    app.innerHTML = header(d.name, `${esc(d.symbol)} · ${esc(d.industry || "")}`) +
      `<a class="back" href="#/">← 总览</a>
      <div class="mini-stats">
        ${stat("打分", num(d.score, 0))}
        ${stat("PB", num((views.pb || {}).value) + `<small>${isNum((views.pb || {}).percentile) ? num(views.pb.percentile, 0) + "% 分位" : ""}</small>`)}
        ${stat("PE", (isNum((views.pe_ttm || {}).value) && views.pe_ttm.value > 0 ? num(views.pe_ttm.value, 1) : "—") + `<small>${isNum((views.pe_ttm || {}).percentile) ? num(views.pe_ttm.percentile, 0) + "% 分位" : ""}</small>`)}
        ${stat("ROIC", d.roic && isNum(d.roic.roic) ? num(d.roic.roic, 1) + "%" + `<small>${d.roic.fiscal_year} 年</small>` : "—")}
        ${stat("回放收益", signed(sm.total_return_on_budget))}
        ${stat("同期一直持有", signed(sm.buy_and_hold))}
      </div>
      <div class="panel"><div class="panel__head"><div><h2>估值走廊</h2><p class="hint">蓝线是估值，蓝色带是每个时点「只用当时以前的数据」算出的 10%~90% 分位区间，虚线是中位数。蓝线贴着带子下沿，就是历史上便宜的时候。${used.length === 1 && metrics.length > 1 ? "这只按规则只看 " + esc(names[used[0]] || used[0]) + "。" : ""}</p></div>
        <div class="seg" id="mseg">${metrics.map((m) => `<button data-m="${esc(m)}" class="${m === first ? "on" : ""}">${esc(names[m] || m)}</button>`).join("")}</div></div>
        <div class="corridor-split"><div class="chart" id="c1"></div><div class="gauge-box svg-wrap" id="gauge"></div></div></div>
      <div class="grid">
        <div class="panel"><h2>ROIC 逐年</h2><p class="hint">ROIC = 税后经营利润 ÷（股东权益 + 有息负债）。只用已经公布的年报。悬停看分子分母。</p><div class="svg-wrap">${roicBarsSVG(d.roic_years, roLine)}</div></div>
        <div class="panel"><h2>现金流（最近 ${esc(RUN.rules.cashflow.years)} 个财年）</h2><p class="hint">自由现金流 = 经营现金流 − 资本开支。绿色柱子长期比紫色（利润）矮，说明利润没有变成现金。</p><div class="svg-wrap">${cashBarsSVG(cf.years)}</div></div>
      </div>
      <div class="panel" style="margin-top:var(--panel-gap)"><h2>网格回放（近 ${esc(RUN.rules.grid.replay_years)} 年）</h2><p class="hint">箭头是回放里的买卖点。${op ? "目前回放中持有，虚线是持仓均价和下一格。" : "虚线是「如果今天开始」的计划格子和止损线。"}青色虚线：估值回到中位数时的大致价格（假设账面或盈利不变）。</p>
        ${rp.ok ? '<div class="chart" id="c2"></div>' : `<div class="empty">${esc(rp.note || "没有回放")}</div>`}
        <h2 style="margin-top:14px">每一轮赚了多少</h2><p class="hint">按实际投入算。红色赚钱、绿色亏钱（A 股习惯）；虚线框是还没卖的这一轮。最大回撤 ${signed(sm.max_drawdown)}，完成 ${sm.campaigns == null ? "—" : sm.campaigns} 轮，赚钱 ${sm.wins == null ? "—" : sm.wins} 轮。</p>
        <div class="svg-wrap">${campaignBarsSVG(rp.campaigns, op)}</div></div>
      <div class="grid">
        <div class="panel"><h2>监控清单</h2><p class="hint">基本面按最新年报计算；任何一盏灯变红，按规则停止加格。</p>${monitorHtml(d.monitor)}
          ${plan ? `<h2 style="margin-top:16px">如果今天开始</h2><p class="hint">现价 ${num(plan.price_now)}（${esc(plan.price_date)}），每跌 ${esc(RUN.rules.grid.step_pct)}% 加一格，最多 ${esc(RUN.rules.grid.max_lots)} 格。左边红色是止损以下，右边绿色是估值回到中位数的空间。</p><div class="svg-wrap">${planRulerSVG(plan)}</div>` : ""}</div>
        <div class="panel"><h2>AI 查的原因</h2>${cardHtml}</div>
        ${trackPanel}
        <div class="panel"><h2>每一步的判断</h2>${stepFlowHtml(d.steps)}</div>
      </div>`;
    const draw = (m) => {
      clearCharts();
      corridorChart(document.getElementById("c1"), d.valuation_paths[m] || []);
      document.getElementById("gauge").innerHTML = gaugeSVG(views[m], m === "pb" ? "PB" : "PE");
      if (rp.ok) replayChart(document.getElementById("c2"), d);
    };
    if (first) draw(first); else if (rp.ok) replayChart(document.getElementById("c2"), d);
    document.querySelectorAll("#mseg button").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll("#mseg button").forEach((x) => x.classList.remove("on"));
      b.classList.add("on"); draw(b.dataset.m);
    }));
  }

  // ---------- 跟踪 ----------
  const HCOLOR = { open: "tag--muted", holding: "tag--good", confirmed: "tag--good", broken: "tag--bad" };
  const DCOLOR = { support: "--good", against: "--critical", neutral: "--muted" };
  function timelineSVG(t) {
    const ev = t.evidence.filter((e) => e.date);
    const W = 900, rowH = 26, L = 70, R = 16, T = 18, hs = t.hypotheses, H = T + hs.length * rowH + 22, w = W - L - R;
    if (!ev.length) {
      // 空态：每条假设一条虚线轴，等证据落上来
      let o = `<svg viewBox="0 0 ${W} ${H}"><text x="${L}" y="12" font-size="11" fill="var(--muted)">证据时间线（还没有证据）</text><text x="${L + w}" y="12" text-anchor="end" font-size="11" fill="var(--muted)">今天</text>`;
      hs.forEach((h, i) => {
        const y = T + i * rowH + rowH / 2;
        o += `<text x="${L - 10}" y="${y + 4}" text-anchor="end" font-size="12" font-weight="650" fill="var(--text-primary)">${esc(h.id)}</text>` +
          `<line x1="${L}" x2="${L + w}" y1="${y}" y2="${y}" stroke="var(--baseline)" stroke-dasharray="4 4"/><circle cx="${L + w}" cy="${y}" r="4" fill="var(--baseline)"/>`;
      });
      return o + `<text x="${L}" y="${H - 4}" font-size="11" fill="var(--muted)">对你的 AI 说「按这份跟踪的假设找最近的证据」，找到的会按日期落在线上：▲ 支持、▼ 反对。</text></svg>`;
    }
    const d0 = new Date(ev[0].date), d1 = new Date(Math.max(new Date(ev[ev.length - 1].date), new Date()));
    const span = Math.max(1, d1 - d0), xs = (d) => L + (new Date(d) - d0) / span * w;
    let o = `<svg viewBox="0 0 ${W} ${H}"><text x="${L}" y="12" font-size="11" fill="var(--muted)">${esc(ev[0].date)}</text><text x="${L + w}" y="12" text-anchor="end" font-size="11" fill="var(--muted)">今天</text>`;
    hs.forEach((h, i) => {
      const y = T + i * rowH + rowH / 2;
      o += `<text x="${L - 10}" y="${y + 4}" text-anchor="end" font-size="12" font-weight="650" fill="var(--text-primary)">${esc(h.id)}</text><line x1="${L}" x2="${L + w}" y1="${y}" y2="${y}" stroke="var(--gridline)" stroke-width="2"/>`;
      ev.filter((e) => e.hypothesis === h.id).forEach((e) => {
        const x = xs(e.date), c = `var(${DCOLOR[e.direction]})`;
        const tp = tipHtml(e.title, [["日期", e.date], ["方向", { support: "支持", against: "反对", neutral: "中性" }[e.direction]], ["", e.note], ["来自", e.by === "ai" ? "AI 扫描" : e.by === "me" ? "我自己" : e.by]]);
        const shape = e.direction === "support" ? `<path d="M${x} ${y - 7}L${x + 6} ${y + 4}L${x - 6} ${y + 4}Z" fill="${c}"/>` :
          e.direction === "against" ? `<path d="M${x} ${y + 7}L${x + 6} ${y - 4}L${x - 6} ${y - 4}Z" fill="${c}"/>` : `<circle cx="${x}" cy="${y}" r="5" fill="${c}"/>`;
        const u = safeUrl(e.url);
        o += `<g data-tip="${tp}" style="cursor:${u ? "pointer" : "default"}" ${u ? `data-url="${esc(u)}"` : ""}><circle cx="${x}" cy="${y}" r="10" fill="transparent"/>${shape}</g>`;
      });
    });
    const other = ev.filter((e) => !e.hypothesis);
    if (other.length) o += `<text x="${L}" y="${H - 4}" font-size="11" fill="var(--muted)">另有 ${other.length} 条没有对应假设的证据</text>`;
    return o + "</svg>";
  }
  function balanceSVG(sup, ag) {
    // 证据天平：左边反对（红），右边支持（绿），中间是 0
    const W = 140, mid = W / 2, m = Math.max(3, sup, ag), u = (mid - 4) / m;
    const empty = !sup && !ag;
    return `<svg width="${W}" height="34" viewBox="0 0 ${W} 34">` +
      (empty ? `<rect x="4" y="6" width="${W - 8}" height="8" rx="4" fill="none" stroke="var(--baseline)" stroke-dasharray="3 3"/>` :
        `<rect x="${mid - ag * u}" y="6" width="${ag * u}" height="8" rx="3" fill="var(--critical)"/><rect x="${mid}" y="6" width="${sup * u}" height="8" rx="3" fill="var(--good)"/>`) +
      `<line x1="${mid}" x2="${mid}" y1="2" y2="18" stroke="var(--text-secondary)"/>` +
      `<text x="4" y="30" font-size="10.5" fill="var(--critical)">反对 ${ag}</text><text x="${W - 4}" y="30" text-anchor="end" font-size="10.5" fill="var(--good)">支持 ${sup}</text></svg>`;
  }
  function linkedStocksSVG(syms, bySym) {
    // 关联股票：每只一行，PB 在自身 10 年里的位置 + ROIC，一眼看出这组公司现在贵不贵
    const rows = syms.map((sym) => ({ sym, s: bySym[sym] })).filter((r) => r.s);
    const pbr = pbRows(rows.map((r) => r.s));
    const missing = syms.filter((sym) => !bySym[sym]);
    if (!pbr.length && !missing.length) return "";
    return `<div class="svg-wrap" style="margin-top:8px">${pbr.length ? pbRangeSVG(pbr) : ""}</div>` +
      (missing.length ? `<div class="muted" style="font-size:12px">这次结果里没有：${missing.map(esc).join("、")}（跑 run 时加进股票池就能看到）</div>` : "");
  }
  async function renderTracking() {
    setNav("tracking");
    let data = { topics: [], problems: [] };
    try { data = await getJSON("/api/tracking"); } catch (e) { /* 空 */ }
    const byName = {}, bySym = {};
    (RUN.stocks || []).forEach((s) => { byName[s.symbol] = s.name; bySym[s.symbol] = s; });
    const topics = data.topics.slice().sort((a, b) => (a.example ? 1 : 0) - (b.example ? 1 : 0));
    const cards = topics.map((t) => {
      const sup = t.evidence.filter((e) => e.direction === "support").length, ag = t.evidence.filter((e) => e.direction === "against").length;
      const tot = Math.max(1, t.evidence.length);
      return `<div class="topic"><div class="topic__head"><div><h3 class="topic__title">${esc(t.title)}</h3>
        <div class="topic__meta">${t.example ? '<span class="tag tag--muted">示例</span>' : ""}<span class="tag tag--muted">${t.kind === "theme" ? "主题" : "个股"}</span>
          <span class="tag ${t.status === "active" ? "tag--good" : "tag--muted"}">${esc({ active: "跟踪中", paused: "暂停", closed: "已结束" }[t.status])}</span>
          <span>AI 扫描：${esc({ daily: "每天", weekly: "每周", off: "不自动" }[t.scan])}${t.last_scanned ? "，上次 " + esc(t.last_scanned) : ""}</span>
          <span>tracking/${esc(t.id)}.md</span></div>
          <div class="topic__meta">${t.symbols.map((s) => `<a class="chip" href="#/stock/${esc(encodeURIComponent(s))}">${esc(byName[s] || s)}</a>`).join("")}</div></div>
        <div style="min-width:200px"><div class="muted" style="font-size:12px;margin-bottom:4px">证据：支持 ${sup} · 反对 ${ag} · 中性 ${t.evidence.length - sup - ag}</div>
          <div style="display:flex;height:10px;gap:2px;border-radius:5px;overflow:hidden;background:var(--surface-3)"><div style="width:${sup / tot * 100}%;background:var(--good)"></div><div style="width:${ag / tot * 100}%;background:var(--critical)"></div></div></div></div>
        <div style="margin-top:10px">${t.hypotheses.map((h) => {
          const n = t.evidence.filter((e) => e.hypothesis === h.id);
          return `<div class="hyp"><div><b>${esc(h.id)}</b><br><span class="tag ${HCOLOR[h.status]}">${esc(h.status_text)}</span></div>
            <div><div class="hyp__text">${esc(h.text)}</div>${h.verify ? `<div class="hyp__rule" style="border-left:3px solid var(--cat-1);padding-left:7px"><b>怎么验证：</b>${esc(h.verify)}</div>` : ""}${h.wrong_if ? `<div class="hyp__rule" style="border-left:3px solid var(--critical);padding-left:7px"><b>什么情况说明想错了：</b>${esc(h.wrong_if)}</div>` : ""}</div>
            <div>${balanceSVG(n.filter((e) => e.direction === "support").length, n.filter((e) => e.direction === "against").length)}</div></div>`;
        }).join("")}</div>
        ${linkedStocksSVG(t.symbols, bySym)}
        <div class="svg-wrap" style="margin-top:6px">${timelineSVG(t)}</div>
        ${t.evidence.length ? `<ul class="ev-list">${t.evidence.slice().reverse().slice(0, 8).map((e) => {
          const u = safeUrl(e.url);
          return `<li><i class="dot" style="background:var(${DCOLOR[e.direction]})"></i><span class="muted">${esc(e.date)} ${esc(e.hypothesis)}</span>
            <span>${u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a>` : esc(e.title)}${e.note ? " — " + esc(e.note) : ""}</span></li>`;
        }).join("")}</ul>` : ""}
        ${t.body ? `<div class="topic__body">${esc(t.body)}</div>` : ""}</div>`;
    }).join("");
    app.innerHTML = header("跟踪", "原因卡是 AI 的初步扫描；跟踪是你自己的持续研究：写下假设，记下证据，定期复查") +
      `<details class="panel"><summary style="cursor:pointer;font-weight:650">怎么用：写假设 → AI 找证据 → 你来判断（点开看对 AI 怎么说）</summary>
        <p>一份跟踪对应一只股票或一个主题。每条假设写清三件事：<b>假设是什么</b>、<b>怎么验证</b>、<b>什么情况说明想错了</b>。之后找到的公告、财报、新闻记成证据，标明支持还是反对。直接跟你的 AI 说：</p>
        <table><tbody>
          <tr><td>开一个跟踪</td><td>「帮我给美的开一个跟踪，先提三条值得验证的假设，每条写清怎么验证、什么情况说明想错了。」</td></tr>
          <tr><td>跟踪一个主题</td><td>「开一个主题跟踪：高股息央企能不能继续提高分红，关联神华、中海油、长江电力。」</td></tr>
          <tr><td>找证据</td><td>「按美的这份跟踪的假设，找最近三个月的证据记进去。」</td></tr>
          <tr><td>每天自动扫描</td><td>「把美的的跟踪改成每天扫描，再帮我设一个每天收盘后运行的定时任务：先跑 track，再按 tracking/_scan.md 去查。」</td></tr>
        </tbody></table>
        <p class="hint" style="margin-top:8px">假设是否成立由你决定：AI 只记证据，碰到「想错了」的情况会单独提醒你，不会自己改结论。文件在 tracking/ 文件夹，改完刷新这一页就能看到。</p></details>
      ${data.problems.length ? `<div class="panel"><h2>格式有问题的跟踪</h2><ul>${data.problems.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></div>` : ""}
      ${cards || '<div class="panel"><div class="empty">还没有跟踪。</div></div>'}
      <div class="legend-items" style="font-size:12px;color:var(--text-secondary)"><span class="legend-item"><i class="dot" style="background:var(--good)"></i>支持（▲）</span><span class="legend-item"><i class="dot" style="background:var(--critical)"></i>反对（▼）</span><span class="legend-item"><i class="dot" style="background:var(--muted)"></i>中性</span></div>`;
  }

  // ---------- 原因卡 ----------
  async function renderReasons() {
    setNav("reasons");
    const fin = finalistRows();
    const probs = (RUN.card_problems || []).map((p) => `<li>${esc(p)}</li>`).join("");
    const cnt = { temporary: 0, unclear: 0, structural: 0, none: 0 };
    fin.forEach((s) => { cnt[s.reason ? s.reason.verdict : "none"]++; });
    const tot = Math.max(1, fin.length);
    const seg = (k, color, label) => cnt[k] ? `<div style="width:${cnt[k] / tot * 100}%;background:var(${color})" data-tip="${esc(esc(label) + "：" + cnt[k] + " 只")}"></div>` : "";
    const cards = fin.map((s) => `<div class="stock-card" data-href="#/stock/${esc(encodeURIComponent(s.symbol))}"><div class="stock-card__top"><div>
      <div class="stock-card__title">${esc(s.name)}</div><div class="stock-card__meta">${esc(s.symbol)} · ${s.reason ? "写于 " + esc(s.reason.updated) : "还没查"}</div></div>${verdictTag(s.reason)}</div></div>`).join("");
    app.innerHTML = header("原因卡", "AI 上网查清「为什么便宜」，判断是暂时性还是结构性") +
      `<div class="panel"><h2>通过筛选的 ${fin.length} 只，原因查到哪了</h2>
        <div style="display:flex;height:14px;gap:2px;border-radius:7px;overflow:hidden;margin:8px 0;background:var(--surface-3)">${seg("temporary", "--good", "暂时性")}${seg("unclear", "--warning", "看不清")}${seg("structural", "--critical", "结构性")}${seg("none", "--baseline", "未查")}</div>
        <div class="legend-items" style="font-size:12px;color:var(--text-secondary);margin-bottom:12px"><span class="legend-item"><i class="dot" style="background:var(--good)"></i>暂时性 ${cnt.temporary}</span><span class="legend-item"><i class="dot" style="background:var(--warning)"></i>看不清 ${cnt.unclear}</span><span class="legend-item"><i class="dot" style="background:var(--critical)"></i>结构性 ${cnt.structural}</span><span class="legend-item"><i class="dot" style="background:var(--baseline)"></i>未查 ${cnt.none}</span></div>
        <div class="stock-cards">${cards || '<div class="empty">没有</div>'}</div></div>
      <div class="panel"><h2>怎么让 AI 查</h2><p>每次运行后，程序会把还没有原因卡的股票写进 <code>reasons/_queue.md</code>。对你的 AI 说：</p>
      <pre class="code">帮我把还没有原因卡的股票逐只查清楚为什么便宜，写成原因卡，然后更新看板。</pre>
      <p class="hint">每条依据都要写出处（标题、链接、发布日期），拿不准就判「看不清」。查完想继续研究某一只，到「跟踪」页开一份跟踪。</p></div>
      ${probs ? `<div class="panel"><h2>格式有问题的卡</h2><ul>${probs}</ul></div>` : ""}`;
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
      <p class="hint">AI 会按项目里的说明改规则文件，自己检查有没有写错，再重跑一遍让看板更新。网页本身不能改规则，避免误操作。</p></div>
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
      <li><b>AI 查原因</b>：由你自己的 AI 上网查，判断便宜的原因是暂时性还是结构性，写成带出处的原因卡。之后想持续研究，用「跟踪」页记假设和证据。</li>
      <li><b>网格回放和监控</b>：按规则回放过去几年：信号出现买第一格，每跌一段加一格，估值回到中位数卖出，基本面变坏停止加格。</li></ol>
      <h2>图里的 ROIC 怎么算</h2><p>ROIC（投入资本回报率）=（税前利润 + 利息支出）×（1 − 有效税率）÷（股东权益合计 + 有息负债），用最新一份已经公布的年报。有效税率 = 所得税 ÷ 税前利润，限制在 0~50%。银行、保险、券商不算。ROIC 只用来画图，不参与筛选和打分。</p>
      <h2>回放怎么避免「事后诸葛亮」</h2><p>每一天只用当天以前的估值历史算分位，只用当天已经公布的年报判断现金流，信号在收盘后才知道、下一个交易日开盘才成交。</p>
      <h2>局限</h2><ul><li>免费数据可能有缺漏和误差；估值历史约 10 年，每周一个点左右。</li>
      <li>回放用前复权价格（已含分红再投入），不计交易费用和停牌；股票池用的是现在的成分股（会高估历史表现）。</li>
      <li>这是方法演示，不是投资建议。</li></ul>
      <h2>数据来源</h2><p>默认用 <a href="https://github.com/akfamily/akshare" target="_blank" rel="noopener noreferrer">AKShare</a>（中证指数官网成分股、百度股市通估值、新浪行情、东方财富财报、巨潮行业）。图表用 TradingView Lightweight Charts 和手写 SVG。</p></div>`;
  }

  // ---------- 路由 ----------
  async function route() {
    clearCharts();
    tip.classList.remove("show");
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
    if (h === "#/tracking") return renderTracking();
    if (h === "#/reasons") return renderReasons();
    if (h === "#/rules") return renderRules();
    if (h === "#/about") return renderAbout();
    return renderHome();
  }
  window.addEventListener("hashchange", route);
  route();
})();
