/* 策略可视化看板前端：读 /api/*，不改任何数据。所有外部文字都经过 esc() 转义。
   图：时间序列用 Lightweight Charts；四象限、区间、柱状图是手写 SVG（不引入新的库）。 */
(function () {
  "use strict";
  const app = document.getElementById("app");
  const LC = window.LightweightCharts;
  let RUN = null;
  let REF = null;   // 刷新数据的状态（/api/refresh）：available 能不能在看板上刷新，scheduled 有没有设每天自动跑
  let charts = [];

  // ---------- 小工具 ----------
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  // 正文里的 **加粗**、「- 」列表、「1. 」编号：先转义，再换成标签
  function md(text) {
    const out = [];
    let list = null;
    String(text || "").split(/\n/).forEach((raw) => {
      const line = raw.trim();
      const li = line.match(/^(?:[-*]|\d+[.、])\s+(.*)$/);
      const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
      if (li) { if (!list) { list = []; out.push(list); } list.push(inline(li[1])); return; }
      list = null;
      if (line) out.push(`<p>${inline(line)}</p>`);
    });
    return out.map((x) => Array.isArray(x) ? `<ul>${x.map((i) => `<li>${i}</li>`).join("")}</ul>` : x).join("");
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
  function setNav(page) { document.querySelectorAll(".sidebar a[data-page]").forEach((a) => a.classList.toggle("active", a.dataset.page === page)); }
  function header(title, sub) {
    const demo = RUN && RUN.serving_mode === "demo";
    const scope = { sample: `典型公司 ${RUN ? RUN.universe_size : ""} 只`, symbols: "指定的股票", universe: "完整股票池" }[RUN && RUN.scope] || "";
    const chips = RUN ? [
      demo ? '<span class="chip chip--demo">演示数据（虚构公司）</span>' : '<span class="chip">真实数据</span>',
      scope && !demo ? `<span class="chip">${esc(scope)}</span>` : "",
      RUN.snapshot && !demo ? `<span class="chip chip--demo" data-tip="${tipHtml("随项目附带的数据快照", [["参考日期", RUN.snapshot.as_of], ["股票", RUN.snapshot.universe_size + " 只"]], "想更新到最新数据，对你的 AI 说「用最新数据重跑一遍」。快照里没过期的数据会接着用。")}">数据快照 ${esc(RUN.snapshot.as_of)}</span>` : "",
      `<span class="chip">参考日期 ${esc(RUN.as_of)}</span>`,
      `<span class="chip">生成于 ${esc(RUN.generated_at)}</span>`,
      REF && REF.available ? (REF.state === "running" ? '<button class="chip chip--btn" disabled>正在更新…</button>' :
        '<button class="chip chip--btn" data-act="refresh" data-tip="重新取行情和估值，按规则重跑一遍，约 5 分钟，跑的时候可以接着看。不用 AI，不耗 AI 额度。">刷新数据</button>') : "",
      `<button class="chip chip--btn" data-act="help">${helpHidden() ? "显示说明" : "隐藏说明"}</button>`,
    ].join("") : "";
    return `<div class="topbar"><div><h1>${esc(title)}</h1>${sub ? `<div class="sub">${sub}</div>` : ""}</div><div class="chips">${chips}</div></div>${refreshNote()}`;
  }

  // ---------- 刷新数据 ----------
  async function loadRefresh() {
    try { REF = await getJSON("/api/refresh"); } catch (e) { REF = null; }
    if (REF && REF.state === "running") pollRefresh();
  }
  let polling = false;
  async function pollRefresh() {
    if (polling) return;
    polling = true;
    while (REF && REF.state === "running") {
      await new Promise((r) => setTimeout(r, 3000));
      try { REF = await getJSON("/api/refresh"); } catch (e) { /* 看板短暂没响应，下一轮再问 */ }
    }
    polling = false;
    if (REF && REF.state === "done") RUN = null;  // 换成新结果
    route();
  }
  async function startRefresh() {
    try {
      const r = await fetch("/api/refresh", { method: "POST", headers: { "X-AVR": "1" } });
      REF = Object.assign({}, REF, await r.json().catch(() => ({})));
    } catch (e) {
      REF = Object.assign({}, REF, { state: "failed", message: "看板没有响应：" + e.message });
    }
    route();
    if (REF.state === "running") pollRefresh();
  }
  const FIX_ASK = "看板刷新数据失败了，帮我看 data/daily.log 找出原因，直接修好，再刷新一次";
  function refreshNote() {
    if (!REF || !REF.available) return "";
    if (REF.state === "running") return `<div class="refresh-note">正在更新数据（${esc(REF.started || "")} 开始${REF.attempts > 1 ? "，第一次没成功，正在再试一次" : ""}）。约 5 分钟，跑完页面会自动换成新数据，现在可以接着看。</div>`;
    if (REF.state === "failed") return `<div class="refresh-note refresh-note--bad"><b>刷新没成功，页面上还是上次的数据。</b>已经自动再试过一次。${REF.message ? `<br><span class="muted">${esc(REF.message)}</span>` : ""}
      <br>把这句话发给你的 AI，它会找出原因并修好：<code>${esc(FIX_ASK)}</code> <button class="chip chip--btn" data-act="copyfix">复制</button></div>`;
    return "";
  }
  function staleBanner() {
    // 没设每天自动跑、数据超过 3 天没更新：在总览顶上提醒一句
    if (!REF || !REF.available || REF.scheduled || REF.state === "running") return "";
    const d = new Date(String(RUN.generated_at || "").slice(0, 10) + "T00:00:00");
    if (isNaN(d)) return "";
    const days = Math.floor((Date.now() - d.getTime()) / 86400000);
    if (days <= 3) return "";
    return `<div class="panel alert"><h2>数据已经 ${days} 天没更新</h2><p>数据停在 ${esc(String(RUN.generated_at).slice(0, 10))}。点右上角「刷新数据」更新一次；想以后每天自动更新，对你的 AI 说「帮我设成每个工作日收盘后自动更新」。</p></div>`;
  }

  // ---------- 说明文字开关：记在浏览器里，下次打开还是这样 ----------
  function helpHidden() { try { return localStorage.getItem("avr.hideHelp") === "1"; } catch (e) { return false; } }
  function applyHelp() { document.body.classList.toggle("hide-help", helpHidden()); }
  document.addEventListener("click", (ev) => {
    const c = ev.target.closest("[data-copy]");
    if (c) {
      const done = () => { c.textContent = "已复制"; setTimeout(() => { c.textContent = "复制"; }, 1500); };
      if (navigator.clipboard) navigator.clipboard.writeText(c.getAttribute("data-copy")).then(done, () => { c.textContent = "请手动复制"; }); else c.textContent = "请手动复制";
      return;
    }
    const b = ev.target.closest("[data-act]");
    if (!b) return;
    const act = b.dataset.act;
    if (act === "refresh") { b.disabled = true; startRefresh(); }
    if (act === "hyp") {
      const box = b.closest(".topic"), open = b.classList.contains("on");
      box.querySelectorAll(".hcard").forEach((x) => x.classList.remove("on"));
      box.querySelectorAll(".hdetail").forEach((x) => { x.hidden = true; });
      if (!open) { b.classList.add("on"); const d = box.querySelector(`.hdetail[data-h="${b.dataset.h}"]`); if (d) d.hidden = false; }
    }
    if (act === "help") {
      try { localStorage.setItem("avr.hideHelp", helpHidden() ? "0" : "1"); } catch (e) { /* 浏览器不让存，就只管这一次 */ }
      applyHelp();
      b.textContent = helpHidden() ? "显示说明" : "隐藏说明";
    }
    if (act === "copyfix") {
      (navigator.clipboard ? navigator.clipboard.writeText(FIX_ASK) : Promise.reject()).then(() => { b.textContent = "已复制"; }, () => { b.textContent = "请手动选中复制"; });
    }
    if (act === "jump") {
      const target = document.getElementById(b.dataset.target);
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
  applyHelp();
  function baseChart(el, height) {
    const chart = LC.createChart(el, {
      autoSize: true, height: height,
      layout: { background: { color: "transparent" }, textColor: css("--text-secondary"), fontSize: 11, fontFamily: css("--font-num") || css("--font") },
      grid: { vertLines: { color: css("--gridline") }, horzLines: { color: css("--gridline") } },
      rightPriceScale: { borderColor: css("--border"), scaleMargins: { top: 0.12, bottom: 0.12 } },
      // 五年约 1200 根 K 线，默认最小间距会让 fitContent 显示不全，早期的买卖点就看不到
      timeScale: { borderColor: css("--border"), minBarSpacing: 0.05, rightOffset: 6, fixLeftEdge: true },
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

  // ---------- PE（或 PB）–ROIC 四象限 ----------
  // 横轴可以是 PE 或 PB，都用对数刻度；超出范围的画在边上
  const QX = {
    pe_ttm: { name: "PE", axis: "PE（滚动市盈率，对数刻度）→ 越往右越贵", X0: 3, X1: 80, ticks: [3, 5, 8, 10, 15, 20, 30, 50, 80], d: 1, none: "亏损或没有 PE" },
    pb: { name: "PB", axis: "PB（市净率，对数刻度）→ 越往右越贵", X0: 0.3, X1: 20, ticks: [0.3, 0.5, 1, 2, 3, 5, 10, 20], d: 2, none: "没有 PB 或净资产为负" },
  };
  function quadrantSVG(stocks, opts) {
    const W = 900, H = 470, L = 54, R = 18, T = 18, B = 44, w = W - L - R, h = H - T - B;
    const ax = QX[opts.metric || "pe_ttm"];
    const pts = [], skipped = { pe: 0, roic: 0 };
    stocks.forEach((s) => {
      const pe = view(s, opts.metric || "pe_ttm").value, ro = roicOf(s);
      if (!isNum(pe) || pe <= 0) { skipped.pe++; return; }
      if (ro == null) { skipped.roic++; return; }
      pts.push({ s, pe, ro, g: groupOf(s) });
    });
    if (!pts.length) return { svg: `<div class="empty">没有同时有 ${ax.name} 和 ROIC 的股票</div>`, skipped, sweet: [], ax };
    const peLine = isNum(opts.peLine) ? opts.peLine : median(pts.map((p) => p.pe));
    const roLine = opts.roicLine;
    const X0 = ax.X0, X1 = ax.X1;
    const ys = pts.map((p) => p.ro);
    const Y0 = clamp(Math.floor(Math.min(0, Math.min.apply(null, ys)) / 5) * 5, -10, 0);
    const Y1 = clamp(Math.ceil(Math.max(roLine + 10, Math.max.apply(null, ys)) / 5) * 5, 20, 45);
    const xs = (v) => L + (Math.log(clamp(v, X0, X1)) - Math.log(X0)) / (Math.log(X1) - Math.log(X0)) * w;
    const yv = (v) => T + (1 - (clamp(v, Y0, Y1) - Y0) / (Y1 - Y0)) * h;
    const px = xs(peLine), py = yv(roLine);
    let o = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${ax.name} 与 ROIC 四象限图">`;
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
    ax.ticks.forEach((t) => {
      const x = xs(t);
      o += `<line x1="${x}" x2="${x}" y1="${T}" y2="${T + h}" stroke="var(--gridline)"/>` +
        `<text x="${x}" y="${T + h + 16}" text-anchor="middle" font-size="11" fill="var(--muted)">${t === X1 ? "≥" + t : t === X0 ? "≤" + t : t}</text>`;
    });
    for (let t = Y0; t <= Y1; t += (Y1 - Y0 > 30 ? 10 : 5)) {
      const y = yv(t);
      o += `<line x1="${L}" x2="${L + w}" y1="${y}" y2="${y}" stroke="var(--gridline)"/>` +
        `<text x="${L - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="var(--muted)">${t}%</text>`;
    }
    if (Y0 < 0) o += `<line x1="${L}" x2="${L + w}" y1="${yv(0)}" y2="${yv(0)}" stroke="var(--baseline)"/>`;
    o += `<text x="${L + w / 2}" y="${H - 6}" text-anchor="middle" font-size="12" fill="var(--text-secondary)">${esc(ax.axis)}</text>`;
    o += `<text transform="translate(14 ${T + h / 2}) rotate(-90)" text-anchor="middle" font-size="12" fill="var(--text-secondary)">ROIC（投入资本回报率）→ 越往上越好</text>`;
    // 分界线
    o += `<line x1="${px}" x2="${px}" y1="${T}" y2="${T + h}" stroke="var(--baseline)" stroke-width="1.5" stroke-dasharray="5 4"/>` +
      `<text x="${px + 4}" y="${T + h - 6}" font-size="11" fill="var(--muted)">${ax.name} ${num(peLine, ax.d)}${isNum(opts.peLine) ? "" : "（中位数）"}</text>`;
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
    return { svg: o, skipped, sweet, peLine, ax };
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
  // 通过筛选的股票里，AI 原因卡判成暂时性 / 看不清 / 结构性 / 还没查的各几只
  function verdictBarHtml(fin) {
    const cnt = { temporary: 0, unclear: 0, structural: 0, none: 0 };
    fin.forEach((s) => { cnt[s.reason ? s.reason.verdict : "none"]++; });
    const tot = Math.max(1, fin.length);
    const seg = (k, color, label) => cnt[k] ? `<div style="width:${cnt[k] / tot * 100}%;background:var(${color})" data-tip="${esc(esc(label) + "：" + cnt[k] + " 只")}"></div>` : "";
    return `<h2 style="margin-top:16px">AI 查的原因</h2><p class="hint">便宜是暂时的还是长期的。${cnt.none ? `还有 ${cnt.none} 只没查，` : ""}到「研究」页看怎么让 AI 查、每只研究到哪了。</p>
      <div style="display:flex;height:14px;gap:2px;border-radius:7px;overflow:hidden;margin:8px 0;background:var(--surface-3)">${seg("temporary", "--good", "暂时性")}${seg("unclear", "--warning", "看不清")}${seg("structural", "--critical", "结构性")}${seg("none", "--baseline", "未查")}</div>
      <div class="legend-items" style="font-size:12px;color:var(--text-secondary)"><span class="legend-item"><i class="dot" style="background:var(--good)"></i>暂时性 ${cnt.temporary}</span><span class="legend-item"><i class="dot" style="background:var(--warning)"></i>看不清 ${cnt.unclear}</span><span class="legend-item"><i class="dot" style="background:var(--critical)"></i>结构性 ${cnt.structural}</span><span class="legend-item"><i class="dot" style="background:var(--baseline)"></i>未查 ${cnt.none}</span></div>`;
  }
  function finalistRows() {
    const by = {};
    (RUN.stocks || []).forEach((s) => { by[s.symbol] = s; });
    return (RUN.finalists || []).map((sym) => by[sym]).filter(Boolean);
  }
  function pbRows(list) {
    return list.map((s) => ({ s, v: view(s, "pb") })).filter((r) => r.v.ok && isNum(r.v.low) && isNum(r.v.high));
  }
  function homeTabs(active) {
    const t = (id, href, label, sub) => `<a class="tab${active === id ? " on" : ""}" href="${href}"><b>${esc(label)}</b><span>${esc(sub)}</span></a>`;
    return `<nav class="tabs">${t("result", "#/", "筛选结果", "漏斗和通过筛选的股票")}${t("map", "#/map", "估值地图", "四象限图和 PB 历史区间")}</nav>`;
  }
  function quadOpts(metric) {
    const ch = RUN.rules.charts || {};
    return { metric, peLine: metric === "pb" ? ch.quadrant_pb : ch.quadrant_pe, roicLine: isNum(ch.quadrant_roic) ? ch.quadrant_roic : 10 };
  }
  // 细筛状态：/api/tracking 每次现读 decisions.yaml；读不到时用这次 run 记下的
  function liveStatus(s, tr) {
    if (tr && tr.decisions) return tr.decisions[s.symbol] || "观察池";
    return s.decision || "观察池";
  }
  // 最近 N 天跟踪里新记的证据，反对的排前面；总览提醒栏和研究页的卡片都用
  const RECENT_DAYS = 14;
  function recentEvidence(topics) {
    const cut = new Date(Date.now() - RECENT_DAYS * 864e5).toISOString().slice(0, 10), out = [];
    topics.forEach((t) => t.evidence.forEach((e) => {
      if (e.date && e.date >= cut) out.push({ t, e, h: t.hypotheses.find((h) => h.id === e.hypothesis) });
    }));
    const rank = { against: 0, neutral: 1, support: 2 };
    return out.sort((a, b) => rank[a.e.direction] - rank[b.e.direction] || (a.e.date < b.e.date ? 1 : -1));
  }
  // 每天检查要查、但还没有个股跟踪（没写要点）的股票
  function watchNoPoints(watch, topics, tr) {
    if (!watch || !watch.enabled) return [];
    const covered = new Set();
    topics.forEach((t) => { if (t.kind === "stock" && t.status === "active") t.symbols.forEach((x) => covered.add(x)); });
    return (RUN.stocks || []).filter((s) => watch.states.indexOf(liveStatus(s, tr)) >= 0 && !covered.has(s.symbol));
  }
  // 总览左上角的提醒：每份在跟踪的要点一行，看最近有没有新证据、有没有反对
  function alertPanel(tr) {
    if (!tr || tr.hub) return "";
    const watch = tr.watch || {}, active = tr.topics.filter((t) => t.status === "active");
    const real = active.filter((t) => !t.example), list = real.length ? real : active;
    const noPts = watchNoPoints(watch, real, tr);
    const cut = new Date(Date.now() - RECENT_DAYS * 864e5).toISOString().slice(0, 10);
    const DIR = { against: ["tag--bad", "反对"], support: ["tag--good", "支持"], neutral: ["tag--muted", "中性"] };
    let bad = 0;
    const rows = list.map((t) => {
      const ev = t.evidence.filter((e) => e.date).sort((x, y) => (x.date < y.date ? 1 : -1));
      const fresh = ev.filter((e) => e.date >= cut), ag = fresh.filter((e) => e.direction === "against").length;
      const broken = t.hypotheses.filter((h) => h.status === "broken").length;
      if (!t.example && (ag || broken)) bad++;
      const sym = t.kind === "stock" && t.symbols[0];
      const href = sym ? `#/stock/${esc(encodeURIComponent(sym))}/research` : "#/research";
      const last = ev[0];
      const change = fresh.length ? `近 ${RECENT_DAYS} 天新增 ${fresh.length} 条${ag ? `，<b class="neg">${ag} 条反对</b>` : ""}` : `近 ${RECENT_DAYS} 天没有新证据`;
      return `<li><a href="${href}">${esc(t.title)}</a>${t.example && !/示例/.test(t.title) ? ' <span class="tag tag--muted">示例</span>' : ""}${broken ? ` <span class="tag tag--bad">${broken} 条假设被证伪</span>` : ""}
        <span class="alert__meta">${change}${last ? ` · 最新一条 ${esc(last.date)} <span class="tag ${DIR[last.direction][0]}">${DIR[last.direction][1]}</span> ${esc(last.title)}` : ""}</span></li>`;
    }).join("");
    const body = rows ? `<ul class="alert__list">${rows}</ul>` :
      `<p class="hint">还没有在跟踪的要点。对你的 AI 说「帮我给某只股票开一个跟踪，把细筛想好的要点写成假设」。</p>`;
    return `<div class="panel alert${bad ? " alert--bad" : ""}"><h2>要点有没有变化</h2>${body}
      ${!real.length && list.length ? `<p class="hint">现在显示的是示例跟踪；你开了自己的跟踪后，这里只显示你的。</p>` : ""}
      ${noPts.length ? `<p class="hint">要每天检查、但还没写要点的：${noPts.map((s) => `<a href="#/stock/${esc(encodeURIComponent(s.symbol))}/research">${esc(s.name)}</a>`).join("、")}。</p>` : ""}</div>`;
  }
  async function renderHome() {
    setNav("home");
    let tr = null;
    try { tr = await getJSON("/api/tracking"); } catch (e) { /* 没有跟踪 */ }
    const stocks = RUN.stocks || [], fin = finalistRows();
    const q = quadrantSVG(stocks, quadOpts("pe_ttm"));
    const holding = fin.filter((s) => s.holding).length;
    const cheap = stocks.filter((s) => s.stopped_at !== (RUN.rules.pipeline || [])[0] && s.status !== "missing").length;
    const kpi = (k, v, unit, sub, ratio, color, cls, href) => `<div class="kpi-card ${cls || ""}"${href ? ` data-href="${href}" style="cursor:pointer"` : ""}><div class="kpi-card__k">${esc(k)}</div>
      <div class="kpi-card__v">${v}<small>${esc(unit)}</small></div><div class="kpi-bar"><i style="width:${clamp(ratio, 0, 1) * 100}%;background:var(${color})"></i></div><div class="kpi-card__sub">${sub}</div></div>`;
    const total = RUN.universe_size || 1;
    const vsScale = Math.max.apply(null, [0.1].concat(fin.map((s) => s.replay ? Math.max(Math.abs(s.replay.total_return_on_budget || 0), Math.abs(s.replay.buy_and_hold || 0)) : 0)));
    const SHOW = 12;
    const cards = fin.map((s, i) => {
      const rp = s.replay, pe = view(s, "pe_ttm"), ro = roicOf(s);
      return `<div class="stock-card${i >= SHOW ? " is-more" : ""}" data-href="#/stock/${esc(encodeURIComponent(s.symbol))}">
        <div class="stock-card__top"><div><div class="stock-card__title"><span class="rank-pill">#${s.rank}</span>${esc(s.name)}</div>
          <div class="stock-card__meta">${esc(s.symbol)} · ${esc(s.industry || "—")} ${decisionTag(liveStatus(s, tr))}</div></div>
          ${scoreRing(s.score)}</div>
        <div class="stock-card__block"><div class="stock-card__block-k"><span>估值在自身历史里的分位</span><b>${num(s.percentile, 1)}%</b></div>${pctBarSVG(s.percentile, RUN.rules.valuation.max_percentile)}</div>
        <div class="stock-card__block"><div class="stock-card__block-k"><span>按规则回放 ${rp ? signed(rp.total_return_on_budget) : "—"}</span><span>一直持有 ${rp ? signed(rp.buy_and_hold) : "—"}</span></div>${rp ? vsBarsSVG(rp.total_return_on_budget, rp.buy_and_hold, vsScale) : ""}</div>
        <div class="stock-card__foot"><span>PE ${isNum(pe.value) && pe.value > 0 ? num(pe.value, 1) : "—"} · ROIC ${ro != null ? num(ro, 1) + "%" : "—"}</span>
          <span>${verdictTag(s.reason)} ${s.holding ? '<span class="tag tag--warn">回放持仓中</span>' : ""}</span></div></div>`;
    }).join("");
    app.innerHTML = header("总览", overviewSteps()) + homeTabs("result") + staleBanner() + alertPanel(tr) +
      `<div class="kpi-grid">
        ${kpi("股票池", RUN.universe_size, "只", `估值够低的 ${cheap} 只`, cheap / total, "--muted")}
        ${kpi("通过全部筛选", fin.length, "只", `占股票池 ${num(fin.length / total * 100, 0)}%`, fin.length / total, "--cat-1")}
        ${kpi("便宜且回报高", q.sweet.length, "只", "PE–ROIC 图左上角，点击去看 →", q.sweet.length / total, "--good", "kpi-card--sweet", "#/map")}
        ${kpi("回放中持仓", holding, "只", "按规则现在还拿着", fin.length ? holding / fin.length : 0, "--cat-2")}
      </div>
      <div class="panel"><h2>筛选漏斗</h2><p class="hint help">每一步只看上一步留下来的股票。到「全部股票」页看每只被哪一步筛掉、为什么；到「规则」页看每一步的门槛。</p><div class="funnel">${renderFunnel()}</div></div>
      <div class="panel"><h2>通过全部筛选的股票（${fin.length} 只）</h2>
        <p class="hint help">按打分排序：估值越低、自由现金流占利润越高、AI 判断原因越偏暂时性，分越高。回放收益按「全部格子的预算」算。点卡片看详情。</p>
        ${fin.length ? `<div class="stock-cards" id="cards">${cards}</div>` : '<div class="empty">这次没有股票通过全部筛选。可以到「规则」页看门槛，或换一个股票池。</div>'}
        ${fin.length > SHOW ? `<button class="more-btn" id="morecards">展开其余 ${fin.length - SHOW} 只</button>` : ""}
        ${fin.length ? verdictBarHtml(fin) : ""}</div>`;
    const more = document.getElementById("morecards");
    if (more) more.addEventListener("click", () => {
      const open = document.getElementById("cards").classList.toggle("show-all");
      more.textContent = open ? "收起" : `展开其余 ${fin.length - SHOW} 只`;
    });
  }

  // ---------- 总览 · 估值地图 ----------
  function renderMap() {
    setNav("home");
    const stocks = RUN.stocks || [], fin = finalistRows();
    const pbAll = pbRows(stocks).sort((a, b) => (a.s.status === "passed" ? 0 : 1) - (b.s.status === "passed" ? 0 : 1) || a.v.percentile - b.v.percentile);
    app.innerHTML = header("总览", overviewSteps()) + homeTabs("map") +
      `<div class="panel"><div class="panel__head"><div><h2 id="qtitle"></h2><p class="hint help" id="qhint"></p></div>
        <div class="seg" id="qseg"><button data-v="pe_ttm">横轴 PE</button><button data-v="pb">横轴 PB</button></div></div>
        <div class="svg-wrap" id="quad"></div>
        <div class="legend-row"><div class="legend-items">${legendHtml(["pass", "later", "dear", "na"])}<span class="legend-item"><i class="dot dot--diamond" style="background:var(--muted)"></i>超出范围，画在边上</span></div>
        <span id="qskip"></span></div></div>
      <div class="panel"><div class="panel__head"><div><h2>PB 在自身 10 年里的位置</h2>
        <p class="hint help">每行一只股票，左端是它近 10 年 PB 最低，右端是最高。蓝色带是中间 80% 的时候，竖线是中位数，圆点是现在。圆点越靠左，越接近历史最便宜。</p></div>
        <div class="seg" id="pbseg"><button data-v="pass" class="on">通过筛选的</button><button data-v="all">全部（按位置排序）</button></div></div>
        <div class="svg-wrap svg-wrap--scroll" id="pbrange"></div></div>`;
    const drawQ = (metric) => {
      const q = quadrantSVG(stocks, quadOpts(metric)), n = q.ax.name;
      document.getElementById("quad").innerHTML = q.svg;
      document.getElementById("qtitle").textContent = `${n} 和 ROIC 四象限（左上角 ${q.sweet.length} 只）`;
      document.getElementById("qhint").textContent = metric === "pb"
        ? "每个点是一只股票。越往左越便宜（PB 低，按净资产算），越往上赚钱效率越高。PB 适合看利润波动大的公司（比如周期股），PE 在利润低谷时会虚高。悬停看数字，点击看详情。"
        : "每个点是一只股票。越往左越便宜（PE 低），越往上赚钱效率越高（ROIC = 税后经营利润 ÷ 股东权益和有息负债）。左上角是「又便宜、回报又高」的。悬停看数字，点击看详情。";
      const k = q.skipped;
      document.getElementById("qskip").textContent = (k.pe ? `${k.pe} 只${q.ax.none}` : "") + (k.pe && k.roic ? "，" : "") +
        (k.roic ? `${k.roic} 只算不出 ROIC（银行、保险或缺年报）` : "") + (k.pe || k.roic ? "，没画在图里" : "");
      document.querySelectorAll("#qseg button").forEach((b) => b.classList.toggle("on", b.dataset.v === metric));
      try { localStorage.setItem("avr.quadX", metric); } catch (e) { /* 不能存就不存 */ }
    };
    let saved = "pe_ttm";
    try { saved = localStorage.getItem("avr.quadX") === "pb" ? "pb" : "pe_ttm"; } catch (e) { /* 默认 PE */ }
    drawQ(saved);
    document.querySelectorAll("#qseg button").forEach((b) => b.addEventListener("click", () => drawQ(b.dataset.v)));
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
  async function renderAll() {
    let tr = null;
    try { tr = await getJSON("/api/tracking"); } catch (e) { /* 读不到就用 run 记下的状态 */ }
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
          <div><div class="all-row__name">${esc(s.name)}</div><div class="all-row__sub">${esc(s.symbol)} · ${s.market === "HK" ? "港股" : "A 股"}${s.status === "passed" ? " " + decisionTag(liveStatus(s, tr)) : ""}</div></div>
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
    const W = 224, H = 312, T = 30, B = 22, x = 88, h = H - T - B, span = v.high - v.low || 1;
    const ys = (val) => T + (1 - (val - v.low) / span) * h;
    // 右侧 5 个刻度（从上到下）：做一次最小间距推开，避免极端高估值历史把底部标签挤在一起
    const ticks = [
      { val: v.high, text: "最高", bold: false },
      { val: v.p90, text: "90%", bold: false },
      { val: v.median, text: "中位", bold: true },
      { val: v.p10, text: "10%", bold: false },
      { val: v.low, text: "最低", bold: false },
    ].filter((t) => isNum(t.val)).map((t) => ({ ...t, y: ys(t.val), ly: ys(t.val) }));
    const minGap = 17;
    for (let i = 1; i < ticks.length; i++) {
      if (ticks[i].ly - ticks[i - 1].ly < minGap) ticks[i].ly = ticks[i - 1].ly + minGap;
    }
    const maxY = H - 8;
    if (ticks.length && ticks[ticks.length - 1].ly > maxY) {
      ticks[ticks.length - 1].ly = maxY;
      for (let i = ticks.length - 2; i >= 0; i--) {
        if (ticks[i + 1].ly - ticks[i].ly < minGap) ticks[i].ly = ticks[i + 1].ly - minGap;
      }
    }
    let o = `<svg viewBox="0 0 ${W} ${H}"><text x="6" y="15" font-size="12" font-weight="650" fill="var(--text-secondary)">${esc(label)} 的 10 年区间</text>`;
    o += `<line x1="${x}" x2="${x}" y1="${T}" y2="${T + h}" stroke="var(--surface-3)" stroke-width="10" stroke-linecap="round"/>`;
    if (isNum(v.p90) && isNum(v.p10)) {
      o += `<rect x="${x - 9}" y="${ys(v.p90)}" width="18" height="${Math.max(2, ys(v.p10) - ys(v.p90))}" rx="4" fill="var(--band-fill)" stroke="var(--band-edge)"/>`;
    }
    ticks.forEach((t) => {
      const moved = Math.abs(t.ly - t.y) > 2;
      o += `<line x1="${x - 13}" x2="${x + 13}" y1="${t.y}" y2="${t.y}" stroke="var(--text-secondary)" stroke-width="${t.bold ? 2 : 1}"/>`;
      if (moved) o += `<polyline points="${x + 13},${t.y} ${x + 18},${t.y} ${x + 23},${t.ly} ${x + 27},${t.ly}" fill="none" stroke="var(--border)" stroke-width="1"/>`;
      o += `<text x="${x + (moved ? 30 : 20)}" y="${t.ly + 4}" font-size="11" font-weight="${t.bold ? 650 : 400}" fill="${t.bold ? "var(--text-primary)" : "var(--muted)"}">${esc(t.text)} ${num(t.val, 2)}</text>`;
    });
    const cy = ys(v.value);
    const pillY = clamp(cy, T + 10, H - 14);
    o += `<rect x="4" y="${pillY - 11}" width="${x - 18}" height="22" rx="6" fill="var(--cat-1)" fill-opacity="0.14" stroke="var(--cat-1)" stroke-opacity="0.45"/>` +
      `<text x="${x - 20}" y="${pillY + 4}" text-anchor="end" font-size="11.5" font-weight="700" fill="var(--cat-1)">现 ${num(v.value, 2)}</text>` +
      `<circle cx="${x}" cy="${cy}" r="7.5" fill="var(--cat-1)" stroke="var(--surface-1)" stroke-width="2.5"/>`;
    return o + "</svg>";
  }
  function roicBarsSVG(years, line) {
    if (!years || !years.length) return '<div class="empty">算不出 ROIC（银行、保险等，或年报缺少股东权益）</div>';
    const ys0 = years.slice(-10), W = 560, H = 224, L = 40, R = 64, T = 18, B = 26, w = W - L - R, h = H - T - B;
    const vals = ys0.map((y) => y.roic);
    const lo = Math.min(0, Math.floor(Math.min.apply(null, vals) / 5) * 5), hi = Math.max(line + 5, Math.ceil(Math.max.apply(null, vals) / 5) * 5);
    const yv = (v) => T + (1 - (v - lo) / (hi - lo)) * h, bw = Math.min(34, w / ys0.length * 0.62);
    let o = `<svg viewBox="0 0 ${W} ${H}">`;
    const step = hi - lo > 30 ? 10 : 5;
    for (let t = lo; t <= hi; t += step) o += `<line x1="${L}" x2="${L + w}" y1="${yv(t)}" y2="${yv(t)}" stroke="var(--gridline)"/><text x="${L - 6}" y="${yv(t) + 4}" text-anchor="end" font-size="10.5" fill="var(--muted)">${t}%</text>`;
    o += `<line x1="${L}" x2="${L + w}" y1="${yv(0)}" y2="${yv(0)}" stroke="var(--baseline)"/>`;
    ys0.forEach((y, i) => {
      const cx = L + (i + 0.5) * w / ys0.length, top = yv(Math.max(0, y.roic)), bot = yv(Math.min(0, y.roic));
      const ok = y.roic >= line;
      const t = tipHtml(`${y.fiscal_year} 财年`, [["ROIC", num(y.roic, 1) + "%"], ["相对门槛", ok ? `达标（≥ ${line}%）` : `低于 ${line}%`], ["税后经营利润", yi(y.nopat)], ["投入资本", yi(y.capital)]]);
      o += `<g data-tip="${t}"><rect x="${cx - bw / 2}" y="${top}" width="${bw}" height="${Math.max(1.5, bot - top)}" rx="4" fill="${ok ? "var(--cat-3)" : "var(--warning)"}" fill-opacity="${ok ? 0.92 : 0.72}"/>` +
        `<text x="${cx}" y="${y.roic >= 0 ? top - 4 : bot + 12}" text-anchor="middle" font-size="10.5" font-weight="${ok ? 500 : 600}" fill="${ok ? "var(--text-secondary)" : "var(--warning)"}">${num(y.roic, 1)}</text>` +
        `<text x="${cx}" y="${H - 8}" text-anchor="middle" font-size="10.5" fill="var(--muted)">${y.fiscal_year}</text></g>`;
    });
    const ly = yv(line);
    o += `<line x1="${L}" x2="${L + w}" y1="${ly}" y2="${ly}" stroke="var(--good)" stroke-dasharray="5 4" stroke-width="1.2"/>` +
      `<rect x="${L + w + 4}" y="${ly - 10}" width="56" height="20" rx="5" fill="var(--good-soft)" stroke="var(--good)" stroke-opacity="0.45"/><text x="${L + w + 32}" y="${ly + 4}" text-anchor="middle" font-size="10.5" font-weight="600" fill="var(--good)">${line}% 门槛</text>`;
    return o + "</svg>";
  }
  function niceTicks(lo, hi, count) {
    const span = hi - lo || 1;
    const raw = span / Math.max(1, count);
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const norm = raw / mag;
    const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag;
    const start = Math.floor(lo / step) * step, end = Math.ceil(hi / step) * step;
    const out = [];
    for (let v = start; v <= end + step * 0.001; v += step) out.push(Math.abs(v) < step * 1e-6 ? 0 : v);
    return { lo: start, hi: end, ticks: out };
  }
  function cashBarsSVG(years) {
    if (!years || !years.length) return '<div class="empty">没有年报数据</div>';
    const keys = [["ocf", "经营现金流", "--cat-1"], ["capex", "资本开支", "--cat-2"], ["fcf", "自由现金流", "--cat-3"], ["net_profit", "归母净利润", "--cat-5"]];
    const W = 540, H = 224, L = 58, R = 12, T = 14, B = 26, w = W - L - R, h = H - T - B;
    const all = []; years.forEach((y) => keys.forEach(([k]) => { if (isNum(y[k])) all.push(y[k]); }));
    const rawLo = Math.min(0, Math.min.apply(null, all)), rawHi = Math.max(0, Math.max.apply(null, all)) || 1;
    const nt = niceTicks(rawLo, rawHi, 3);
    const lo = nt.lo, hi = nt.hi;
    const yv = (v) => T + (1 - (v - lo) / (hi - lo)) * h, gw = w / years.length, bw = Math.min(15, gw / 5.4);
    let o = `<svg viewBox="0 0 ${W} ${H}">`;
    nt.ticks.forEach((t) => {
      const lab = t === 0 ? "0" : yi(t);
      o += `<line x1="${L}" x2="${L + w}" y1="${yv(t)}" y2="${yv(t)}" stroke="var(--gridline)"/><text x="${L - 6}" y="${yv(t) + 4}" text-anchor="end" font-size="10.5" fill="var(--muted)">${esc(lab)}</text>`;
    });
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
    const minV = Math.min(0, ...rows.map((r) => r.v || 0));
    const maxV = Math.max(0, ...rows.map((r) => r.v || 0));
    const span = Math.max(0.1, maxV - minV);
    const zeroPct = (-minV / span) * 100;
    return `<div class="camp-list">${rows.map((r) => {
      const val = r.v || 0;
      const wPct = Math.max(1.5, Math.abs(val) / span * 100);
      const leftPct = val >= 0 ? zeroPct : zeroPct - wPct;
      const cls = (val >= 0 ? "camp-bar--up" : "camp-bar--down") + (r.open ? " camp-bar--open" : "");
      const t = tipHtml(r.label, [["这一轮收益（按实际投入）", signedText(r.v)], ["详情", r.sub]]);
      return `<div class="camp-row" data-tip="${t}">
        <span class="camp-row__date">${esc(r.label)}</span>
        <div class="camp-track"><span class="camp-zero" style="left:${zeroPct.toFixed(2)}%"></span><span class="camp-bar ${cls}" style="left:${leftPct.toFixed(2)}%;width:${wPct.toFixed(2)}%"></span></div>
        <div class="camp-row__meta"><b class="${val >= 0 ? "up" : "down"}">${esc(signedText(r.v))}</b><span>${esc(r.sub)}</span></div>
      </div>`;
    }).join("")}</div>`;
  }
  function replayChart(el, d) {
    const chart = baseChart(el, 320);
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
      plan.levels.forEach((p, i) => s.createPriceLine({ price: p, color: css("--cat-1"), lineWidth: 1, lineStyle: 2, axisLabelVisible: i === 0, title: i === 0 ? "首格" : "第" + (i + 1) + "格" }));
      if (plan.stop_line_if_full) s.createPriceLine({ price: plan.stop_line_if_full, color: css("--critical"), lineWidth: 1, lineStyle: 1, title: "止损线" });
    } else if (rp.open_position) {
      const op = rp.open_position;
      s.createPriceLine({ price: op.avg_cost, color: css("--cat-5"), lineWidth: 1, lineStyle: 2, title: "均价" });
      if (op.next_add_price) s.createPriceLine({ price: op.next_add_price, color: css("--cat-1"), lineWidth: 1, lineStyle: 2, title: "下一格" });
    }
    if (plan && plan.target_price_at_median) s.createPriceLine({ price: plan.target_price_at_median, color: css("--cat-3"), lineWidth: 1, lineStyle: 2, title: "中位目标" });
    chart.timeScale().fitContent();
  }
  function planRulerSVG(plan) {
    const vals = [plan.price_now].concat(plan.levels || []);
    if (plan.stop_line_if_full) vals.push(plan.stop_line_if_full);
    if (plan.target_price_at_median) vals.push(plan.target_price_at_median);
    const lo = Math.min.apply(null, vals) * 0.96, hi = Math.max.apply(null, vals) * 1.04;
    const pos = (v) => clamp((v - lo) / (hi - lo || 1) * 100, 1, 99);
    const pctDiff = (v) => isNum(v) && isNum(plan.price_now) && plan.price_now > 0 ? `${v >= plan.price_now ? "+" : ""}${((v - plan.price_now) / plan.price_now * 100).toFixed(0)}%` : "";
    const nowP = pos(plan.price_now);
    const stopP = plan.stop_line_if_full ? pos(plan.stop_line_if_full) : null;
    const medP = plan.target_price_at_median ? pos(plan.target_price_at_median) : null;
    const stopAlign = stopP != null && stopP < 16 ? "ruler__flag--left" : "";
    const medAlign = medP != null && medP > 84 ? "ruler__flag--right" : "";
    const stopZone = stopP != null ? `<div class="ruler__zone ruler__zone--stop" style="left:0;width:${stopP.toFixed(2)}%"></div>` : "";
    const upZone = medP != null && medP > nowP ? `<div class="ruler__zone ruler__zone--up" style="left:${nowP.toFixed(2)}%;width:${(medP - nowP).toFixed(2)}%"></div>` : "";
    const ticks = (plan.levels || []).map((v, i) => {
      const p = pos(v);
      return `<div class="ruler__tick" style="left:${p.toFixed(2)}%" data-tip="${tipHtml(i === 0 ? "第 1 格（现价买入）" : `第 ${i + 1} 格`, [["触发价", num(v)], ["相对现价", i === 0 ? "0%" : pctDiff(v)]])}"><i></i><span>${i + 1}</span></div>`;
    }).join("");
    const stopFlag = stopP != null ? `<div class="ruler__flag ruler__flag--stop ${stopAlign}" style="left:${stopP.toFixed(2)}%"><span class="ruler__lbl">止损 <b>${num(plan.stop_line_if_full)}</b><em>${esc(pctDiff(plan.stop_line_if_full))}</em></span><i></i></div>` : "";
    const medFlag = medP != null ? `<div class="ruler__flag ruler__flag--up ${medAlign}" style="left:${medP.toFixed(2)}%"><span class="ruler__lbl">回中位数 <b>${num(plan.target_price_at_median)}</b><em>${esc(pctDiff(plan.target_price_at_median))}</em></span><i></i></div>` : "";
    const nowClose = stopP != null && Math.abs(nowP - stopP) < 15;
    const nowFlag = `<div class="ruler__now${nowClose ? " ruler__now--shift" : ""}" style="left:${nowP.toFixed(2)}%"><span class="ruler__now-lbl">现价 <b>${num(plan.price_now)}</b></span><i></i></div>`;
    return `<div class="ruler"><div class="ruler__stage"><div class="ruler__track">${stopZone}${upZone}</div>${ticks}${stopFlag}${medFlag}${nowFlag}</div></div>`;
  }
  function planLotsHtml(plan) {
    const lots = plan.levels || [];
    if (!lots.length) return "";
    const pct = (v) => isNum(v) && isNum(plan.price_now) && plan.price_now > 0 ? `${v >= plan.price_now ? "+" : ""}${((v - plan.price_now) / plan.price_now * 100).toFixed(0)}%` : "";
    const cells = lots.map((v, i) => `<div class="plan-lot"><span class="plan-lot__k">第 ${i + 1} 格</span><b class="plan-lot__v">${num(v)}</b><span class="plan-lot__sub">${i === 0 ? "现价" : esc(pct(v))}</span></div>`);
    if (isNum(plan.avg_cost_if_full)) cells.push(`<div class="plan-lot plan-lot--avg"><span class="plan-lot__k">买满均价</span><b class="plan-lot__v">${num(plan.avg_cost_if_full)}</b><span class="plan-lot__sub">${esc(pct(plan.avg_cost_if_full))}</span></div>`);
    if (isNum(plan.stop_line_if_full)) cells.push(`<div class="plan-lot plan-lot--stop"><span class="plan-lot__k">买满止损</span><b class="plan-lot__v">${num(plan.stop_line_if_full)}</b><span class="plan-lot__sub">${esc(pct(plan.stop_line_if_full))}</span></div>`);
    return `<div class="plan-lots">${cells.join("")}</div>`;
  }
  function stepFlowHtml(steps) {
    // 每一步一张卡（2×2 网格），状态与判断摘要合在一起，不再重复列一遍清单
    const names = Object.keys(steps);
    return `<div class="step-grid">${names.map((k, i) => {
      const v = steps[k];
      const cls = v.passed === true ? "ok" : v.passed === false ? "no" : "na";
      const badge = v.passed === true ? "通过" : v.passed === false ? "未通过" : "数据不足";
      const tagCls = v.passed === true ? "tag--good" : v.passed === false ? "tag--warn" : "tag--muted";
      return `<div class="step-card step-card--${cls}">
        <div class="step-card__head"><span class="step-card__no">第 ${i + 1} 步</span><span class="tag ${tagCls}">${badge}</span></div>
        <div class="step-card__title">${esc(stepTitle(k))}</div>
        <div class="step-card__sum">${esc(v.summary || "—")}</div></div>`;
    }).join("")}</div>`;
  }
  function monitorHtml(items) {
    if (!items || !items.length) return '<div class="empty">—</div>';
    const bad = items.filter((m) => !m.ok).length;
    return `<div class="monitor-summary monitor-summary--${bad ? "bad" : "ok"}"><i class="lamp${bad ? " lamp--bad" : ""}" style="margin-top:0"></i>${bad ? `${bad} 项需要注意，按规则停止加格` : `${items.length} 项全部正常`}</div>
      <div class="monitor-list">${items.map((m) => `<div class="monitor-row${m.ok ? "" : " monitor-row--bad"}"><i class="lamp${m.ok ? "" : " lamp--bad"}"></i>
        <div class="monitor-row__k">${esc(m.item.replace(/^基本面：/, ""))}<div class="monitor-row__rule">${esc(m.threshold)}</div></div><div class="monitor-row__v">${esc(m.value)}</div></div>`).join("")}</div>`;
  }
  function reasonCardHtml(card) {
    const conf = { low: "低", medium: "中", high: "高" }[card.confidence] || card.confidence;
    const list = (xs) => `<ul>${xs.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
    const hasTilt = (card.temporary || []).length || (card.structural || []).length;
    const brief = card.summary || (card.points || []).length || hasTilt;
    const tilt = hasTilt ? `<div class="rc__tilt">
        <div class="rc__side rc__side--t"><div class="rc__k">偏暂时的理由</div>${(card.temporary || []).length ? list(card.temporary) : '<p class="muted">没有</p>'}</div>
        <div class="rc__side rc__side--s"><div class="rc__k">偏结构的理由</div>${(card.structural || []).length ? list(card.structural) : '<p class="muted">没有</p>'}</div></div>` : "";
    const left = `${card.summary ? `<p class="rc__sum">${esc(card.summary)}</p>` : ""}
      ${(card.points || []).length ? `<div class="rc__pts">${card.points.map((p) => `<div class="rc__pt"><div class="rc__k">${esc(p.label)}</div><div class="rc__v">${esc(p.value)}</div></div>`).join("")}</div>` : ""}
      ${(card.wrong_if || []).length ? `<div class="rc__wrong"><div class="rc__k">什么情况说明判断错了</div>${list(card.wrong_if)}</div>` : ""}`;
    return `<div class="rc">
      <div class="rc__head">${verdictTag({ verdict: card.verdict, verdict_text: card.verdict_text, stale: card.stale })}<span class="muted">把握${esc(conf)} · ${esc(card.updated)} · AI 写</span></div>
      ${hasTilt ? `<div class="rc__cols"><div class="rc__main">${left}</div>${tilt}</div>` : left}
      <div class="rc__folds">
        <details class="fold"${brief ? "" : " open"}><summary>完整分析</summary><div class="md">${md(card.body)}</div></details>
        <details class="fold"><summary>依据 ${card.sources.length} 条</summary><ul class="sources">${card.sources.map((s) => {
          const u = safeUrl(s.url);
          return `<li>${u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(s.title)}</a>` : esc(s.title)} <span class="muted">${esc(s.date)}</span></li>`;
        }).join("")}</ul></details>
      </div></div>`;
  }
  function topicsFor(topics, sym) { return (topics || []).filter((t) => t.symbols.indexOf(sym) >= 0); }
  function topicMini(t) {
    const sup = t.evidence.filter((e) => e.direction === "support").length, ag = t.evidence.filter((e) => e.direction === "against").length;
    return `<div class="stock-card__block" style="margin-bottom:8px"><div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
      <a href="#/research">${esc(t.title)}</a>${t.example ? '<span class="tag tag--muted">示例</span>' : ""}</div>
      <div class="muted" style="font-size:12px">${t.hypotheses.length} 条假设 · 支持证据 ${sup} · 反对证据 ${ag}</div></div>`;
  }

  async function renderStock(sym, focus) {
    setNav("");
    const rec = (RUN.stocks || []).find((s) => s.symbol === sym);
    let d = null, topics = [], hub = null, trData = null;
    try { trData = await getJSON("/api/tracking"); topics = trData.topics; hub = trData.hub; } catch (e) { /* 没有跟踪 */ }
    if (hub) topics = topics.filter((t) => !t.example);
    try { d = await getJSON("/api/stock/" + encodeURIComponent(sym)); } catch (e) { d = null; }
    const tps = topicsFor(topics, sym);
    const bySym = {};
    (RUN.stocks || []).forEach((s) => { bySym[s.symbol] = s; });
    const nm = rec ? rec.name : sym;
    const trackHtml = (card) => {
      if (hub) return `<p class="muted">接入了 Hub，假设和证据写在 Hub 工作区。<a href="${esc(hub.url)}" target="_blank" rel="noopener noreferrer">打开 Hub 看板 ↗</a>，在市场页或信号页点这只股票，能看到挂在它下面的假设和确定性。</p>`;
      const own = tps.filter((t) => t.kind !== "theme"), themes = tps.filter((t) => t.kind === "theme");
      const none = card && card.verdict === "structural" ? `<p class="muted">还没有跟踪。原因卡判断是结构性问题，一般不用再开跟踪。</p>` :
        `<p class="muted">还没有跟踪。看完原因卡觉得值得继续研究，对你的 AI 说「帮我给${esc(nm)}开一个跟踪，先提三条值得验证的假设」。</p>`;
      return (own.length ? own.map((t) => topicCard(t, bySym)).join("") : none) +
        (themes.length ? `<p class="hint" style="margin-top:8px">这只也在主题跟踪里（在「研究」页看）：</p>${themes.map(topicMini).join("")}` : "");
    };
    const conclusionHtml = (sz) => {
      const passed = (RUN.finalists || []).indexOf(sym) >= 0, raw = rec ? liveStatus(rec, trData) : "观察池", st = raw === "观察池" && !passed ? "" : raw;
      if (!st) return `<p class="muted">没通过粗筛，不在观察池。你研究后仍想买，可以对 AI 说「把${esc(nm)}改成研究中」。</p>`;
      const stages = ["观察池", "研究中", "确认可买"];
      const idx = stages.indexOf(st);
      const stepper = `<div class="stage-bar">${stages.map((s, i) => `<div class="stage-step${i === idx ? " on" : i < idx ? " past" : ""}"><span class="stage-step__dot"></span><span>${esc(s)}</span></div>`).join('<span class="stage-arrow">→</span>')}</div>`;
      const sizing = sz ? `<div class="sizing-pills">
        <div class="sizing-pill"><span>单只上限</span><b>${num(sz.total_pct, 1)}%</b></div>
        <div class="sizing-pill"><span>每格约占</span><b>${num(sz.per_lot_pct, 2)}%</b></div>
        <div class="sizing-pill"><span>最多同时</span><b>${esc(sz.max_positions)} 只</b></div>
      </div>` : "";
      return `<div class="conclusion-row"><div class="conclusion-left">${stepper}<p class="hint help" style="margin:8px 0 0">研究完由你定状态。对 AI 说「把${esc(nm)}改成研究中」或「改成确认可买」，它写进 <code>config/decisions.yaml</code>，仓位跟着变。</p></div>${sizing}</div>`;
    };
    const researchPanel = (card, cardBody, sz) => `<section class="stock-sec research" id="research">
      <div class="sec-head"><span class="sec-no">02</span><div><h2>细筛：研究这只股票</h2><p class="hint help">AI 查原因 → 你写假设、AI 找证据 → 你定状态</p></div></div>
      <div class="panel"><h3 class="rs-title"><i class="rs-no">1</i>AI 查的原因</h3>${cardBody}</div>
      <div class="panel"><h3 class="rs-title"><i class="rs-no">2</i>假设和证据</h3>${trackHtml(card)}</div>
      <div class="panel"><h3 class="rs-title"><i class="rs-no">3</i>你的结论与仓位</h3>${conclusionHtml(sz)}</div>
    </section>`;
    if (!d) {
      if (!rec) { app.innerHTML = header(sym, "") + '<div class="panel"><p>找不到这只股票。</p></div>'; return; }
      const pb = view(rec, "pb"), pe = view(rec, "pe_ttm"), ro = roicOf(rec);
      app.innerHTML = header(rec.name, `${esc(sym)} · ${esc(rec.industry || "")}`) + `<a class="back" href="#/all">← 全部股票</a>
        <div class="mini-stats"><div class="mini-stat"><div class="mini-stat__k">走到哪一步</div><div class="mini-stat__v">${stepsHtml(rec)}</div></div>
          <div class="mini-stat"><div class="mini-stat__k">PB</div><div class="mini-stat__v">${num(pb.value)}<small>${isNum(pb.percentile) ? num(pb.percentile, 0) + "% 分位" : ""}</small></div></div>
          <div class="mini-stat"><div class="mini-stat__k">PE</div><div class="mini-stat__v">${isNum(pe.value) && pe.value > 0 ? num(pe.value, 1) : "—"}</div></div>
          <div class="mini-stat"><div class="mini-stat__k">ROIC</div><div class="mini-stat__v">${ro != null ? num(ro, 1) + "%" : "—"}</div></div></div>
        <div class="grid"><div class="panel"><h2>每一步的判断</h2><p class="hint">这只股票没有通过全部筛选，所以没有做回放。</p>${stepFlowHtml(rec.steps)}</div>
          <div class="panel"><h2>PB 区间</h2><div class="svg-wrap" style="max-width:260px;margin:auto">${gaugeSVG(pb, "PB")}</div></div></div>
        ${tps.length || hub ? `<div style="margin-top:var(--panel-gap)">` + researchPanel(null, `<p class="muted">这只没有通过粗筛，AI 不查原因。</p>`, null) + "</div>" : ""}`;
      return;
    }
    const rp = d.replay || {}, sm = rp.summary || {};
    const used = d.metrics_used || [], metrics = Object.keys(d.valuation_paths || {});
    const names = { pb: "PB 市净率", pe_ttm: "PE 市盈率（TTM）" };
    const views = ((d.steps.valuation || {}).metrics || {}).views || {};
    const cf = (d.steps.cashflow || {}).metrics || {};
    const card = d.reason_card, op = rp.open_position, plan = d.plan;
    const ch = RUN.rules.charts || {}, roLine = isNum(ch.quadrant_roic) ? ch.quadrant_roic : 10;
    const valThr = RUN.rules.valuation && isNum(RUN.rules.valuation.max_percentile) ? RUN.rules.valuation.max_percentile : 20;
    const cardHtml = card ? reasonCardHtml(card) :
      `<p class="muted">还没有原因卡。对你的 AI 说「查一下${esc(d.name)}为什么便宜，写成原因卡」，它查完会更新看板。</p>`;
    const first = used[0] && d.valuation_paths[used[0]] ? used[0] : metrics[0];
    const gr = RUN.rules.grid, rightPlan = plan && plan.entry === "right", sz = plan && plan.sizing;
    const pbV = views.pb || {}, peV = views.pe_ttm || {};
    const scorePct = isNum(d.score) ? clamp(d.score, 0, 100) : 0;
    const scoreColor = scorePct >= 75 ? "--good" : scorePct >= 50 ? "--cat-1" : "--warning";
    const pctTag = (p) => isNum(p) ? `<span class="kpi-pill${p <= valThr ? " kpi-pill--good" : ""}">${num(p, 0)}% 分位</span>` : "";
    const roicVal = d.roic && isNum(d.roic.roic) ? d.roic.roic : null;
    const roicAvg = (d.roic_years || []).slice(-5).length ? (d.roic_years.slice(-5).reduce((a, y) => a + y.roic, 0) / d.roic_years.slice(-5).length) : null;
    const fcfRatio = isNum(cf.fcf_to_profit) ? cf.fcf_to_profit : null;
    const alpha = isNum(sm.total_return_on_budget) && isNum(sm.buy_and_hold) ? sm.total_return_on_budget - sm.buy_and_hold : null;
    const rpPills = [
      isNum(sm.max_drawdown) ? `<span class="meta-pill">最大回撤 ${signed(sm.max_drawdown)}</span>` : "",
      sm.campaigns != null ? `<span class="meta-pill">完成 <b>${sm.campaigns}</b> 轮 · 赚钱 <b>${sm.wins == null ? "—" : sm.wins}</b> 轮</span>` : "",
      op ? `<span class="meta-pill meta-pill--accent">持有中 ${op.lots} 格 · 均价 ${num(op.avg_cost)}</span>` : "",
    ].filter(Boolean).join("");

    app.innerHTML = header(d.name, `${esc(d.symbol)} · ${esc(d.industry || "")} ${rec ? decisionTag(liveStatus(rec, trData)) : ""}`) +
      `<div class="stock-nav">
        <a class="back" href="#/">← 总览</a>
        <div class="stock-jumps">
          <button class="jump-btn" data-act="jump" data-target="sec-check"><span>01</span> 估值与体检</button>
          <button class="jump-btn" data-act="jump" data-target="research"><span>02</span> 细筛研究</button>
          <button class="jump-btn" data-act="jump" data-target="sec-plan"><span>03</span> 买卖与回放</button>
        </div>
      </div>
      <div class="mini-stats stock-kpis">
        <div class="mini-stat mini-stat--score">
          <div class="mini-stat__k">综合打分</div>
          <div class="mini-stat__v">${num(d.score, 0)}<small>/ 100</small></div>
          <div class="kpi-bar" style="margin-top:6px"><i style="width:${scorePct}%;background:var(${scoreColor})"></i></div>
        </div>
        <div class="mini-stat">
          <div class="mini-stat__k">PB 市净率</div>
          <div class="mini-stat__v">${num(pbV.value)} ${pctTag(pbV.percentile)}</div>
        </div>
        <div class="mini-stat">
          <div class="mini-stat__k">PE 市盈率</div>
          <div class="mini-stat__v">${isNum(peV.value) && peV.value > 0 ? num(peV.value, 1) : "—"} ${pctTag(peV.percentile)}</div>
        </div>
        <div class="mini-stat">
          <div class="mini-stat__k">最新 ROIC</div>
          <div class="mini-stat__v">${roicVal != null ? num(roicVal, 1) + "%" : "—"} ${d.roic && d.roic.fiscal_year ? `<small>${d.roic.fiscal_year} 年</small>` : ""}</div>
        </div>
        <div class="mini-stat">
          <div class="mini-stat__k">网格回放收益</div>
          <div class="mini-stat__v">${signed(sm.total_return_on_budget)}${alpha != null ? `<small>超额 ${signedText(alpha)}</small>` : ""}</div>
        </div>
        <div class="mini-stat">
          <div class="mini-stat__k">同期一直持有</div>
          <div class="mini-stat__v">${signed(sm.buy_and_hold)}<small>近 ${esc(gr.replay_years)} 年</small></div>
        </div>
      </div>

      <section class="stock-sec" id="sec-check">
        <div class="sec-head"><span class="sec-no">01</span><div><h2>估值与体检</h2><p class="hint help">先看估值处在历史什么位置、赚钱和现金流稳不稳、监控灯亮没亮</p></div></div>
        <div class="panel"><div class="panel__head"><div><h2>估值走廊</h2><p class="hint help">蓝线是估值，蓝色带是每个时点「只用当时以前的数据」算出的 10%~90% 分位区间，虚线是中位数。蓝线贴着带子下沿，就是历史上便宜的时候。${used.length === 1 && metrics.length > 1 ? "这只按规则只看 " + esc(names[used[0]] || used[0]) + "。" : ""}</p></div>
          <div class="seg" id="mseg">${metrics.map((m) => `<button data-m="${esc(m)}" class="${m === first ? "on" : ""}">${esc(names[m] || m)}</button>`).join("")}</div></div>
          <div class="corridor-split"><div class="chart" id="c1"></div><div class="gauge-box svg-wrap" id="gauge"></div></div>
          <div class="legend-row"><div class="legend-items"><span class="legend-item"><i class="swatch" style="background:var(--cat-1)"></i>估值走势</span><span class="legend-item"><i class="swatch" style="background:var(--band-fill);border:1px solid var(--band-edge)"></i>历史 10%–90% 区间</span><span class="legend-item"><i class="swatch" style="height:0;border-top:2px dashed var(--text-secondary)"></i>历史中位数</span></div></div></div>
        <div class="grid">
          <div class="panel"><div class="panel__head"><div><h2>ROIC 逐年</h2><p class="hint help">ROIC = 税后经营利润 ÷（股东权益 + 有息负债）。只用已经公布的年报。悬停看分子分母。</p></div>${roicAvg != null ? `<span class="meta-pill">近 5 年均 <b>${num(roicAvg, 1)}%</b></span>` : ""}</div><div class="svg-wrap">${roicBarsSVG(d.roic_years, roLine)}</div></div>
          <div class="panel"><div class="panel__head"><div><h2>现金流（最近 ${esc(RUN.rules.cashflow.years)} 个财年）</h2><p class="hint help">自由现金流 = 经营现金流 − 资本开支。绿色柱子长期比紫色（利润）矮，说明利润没有变成现金。</p></div>${fcfRatio != null ? `<span class="meta-pill">累计 FCF/利润 <b>${num(fcfRatio, 2)}</b></span>` : ""}</div><div class="svg-wrap">${cashBarsSVG(cf.years)}</div></div>
        </div>
        <div class="grid stock-checks">
          <div class="panel"><h2>粗筛每一步的判断</h2>${stepFlowHtml(d.steps)}</div>
          <div class="panel"><h2>监控清单</h2><p class="hint help">基本面按最新年报计算；任何一盏灯变红，按规则停止加格。</p>${monitorHtml(d.monitor)}</div>
        </div>
      </section>

      ${researchPanel(card, cardHtml, sz)}

      <section class="stock-sec" id="sec-plan">
        <div class="sec-head"><span class="sec-no">03</span><div><h2>买卖计划与回放</h2><p class="hint help">看这套网格过去 ${esc(gr.replay_years)} 年怎么买卖，以及如果今天开始怎么挂单</p></div></div>
        <div class="panel"><h2>网格回放（近 ${esc(gr.replay_years)} 年）</h2><p class="hint help">箭头是回放里的买卖点。${op ? "目前回放中持有，虚线是持仓均价和下一格。" : "虚线是「如果今天开始」的计划格子和止损线。"}青色虚线：估值回到中位数时的大致价格（假设账面或盈利不变）。</p>
          ${rp.ok ? '<div class="chart" id="c2"></div>' : `<div class="empty">${esc(rp.note || "没有回放")}</div>`}
          <div class="replay-subhead"><h3>每一轮赚了多少</h3><div class="meta-pills">${rpPills}</div></div>
          <p class="hint help">按实际投入算。红色赚钱、绿色亏钱（A 股习惯）；虚线框是还没卖的这一轮。</p>
          ${campaignBarsSVG(rp.campaigns, op)}</div>
        ${plan ? `<div class="panel"><h2>如果今天开始</h2><p class="hint">现价 ${num(plan.price_now)}（${esc(plan.price_date)}），${rightPlan ? `右侧买入：等收盘站上 ${esc(gr.right_ma_days)} 日均线再买第 1 格，之后每涨` : "每跌"} ${esc(gr.step_pct)}% 加一格，最多 ${esc(gr.max_lots)} 格。左侧红色为止损以下，右侧绿色为估值回到中位数的空间。</p>
          ${planRulerSVG(plan)}
          ${planLotsHtml(plan)}
          ${sz ? `<p class="plan-sizing">建议仓位：当前状态「<b>${esc(sz.status)}</b>」，最多占总资金 <b>${num(sz.total_pct, 1)}%</b>，每格约 <b>${num(sz.per_lot_pct, 2)}%</b>。</p>` : ""}</div>` : ""}
      </section>`;
    const draw = (m) => {
      clearCharts();
      corridorChart(document.getElementById("c1"), d.valuation_paths[m] || []);
      document.getElementById("gauge").innerHTML = gaugeSVG(views[m], m === "pb" ? "PB" : "PE");
      if (rp.ok) replayChart(document.getElementById("c2"), d);
    };
    if (first) draw(first); else if (rp.ok) replayChart(document.getElementById("c2"), d);
    if (focus) { const r = document.getElementById("research"); if (r) r.scrollIntoView(); }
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
    const W = 1080, rowH = 26, L = 58, R = 18, T = 20, hs = t.hypotheses, H = T + hs.length * rowH + 18, w = W - L - R;
    if (!ev.length) {
      // 空态：每条假设一条虚线轴，等证据落上来
      let o = `<svg viewBox="0 0 ${W} ${H}"><text x="${L}" y="12" font-size="10.5" fill="var(--muted)">证据时间线（还没有证据）</text><text x="${L + w}" y="12" text-anchor="end" font-size="10.5" fill="var(--muted)">今天</text>`;
      hs.forEach((h, i) => {
        const y = T + i * rowH + rowH / 2;
        o += `<text x="${L - 10}" y="${y + 4}" text-anchor="end" font-size="11" font-weight="600" fill="var(--text-secondary)">${esc(h.id)}</text>` +
          `<line x1="${L}" x2="${L + w}" y1="${y}" y2="${y}" stroke="var(--baseline)" stroke-dasharray="4 4"/><circle cx="${L + w}" cy="${y}" r="3.5" fill="var(--baseline)"/>`;
      });
      return o + `<text x="${L}" y="${H - 3}" font-size="10.5" fill="var(--muted)">对你的 AI 说「按这份跟踪的假设找最近的证据」，找到的会按日期落在线上：▲ 支持、▼ 反对。</text></svg>`;
    }
    const d0 = new Date(ev[0].date), d1 = new Date(Math.max(new Date(ev[ev.length - 1].date), new Date()));
    const span = Math.max(1, d1 - d0), xs = (d) => L + (new Date(d) - d0) / span * w;
    let o = `<svg viewBox="0 0 ${W} ${H}"><text x="${L}" y="12" font-size="10.5" fill="var(--muted)">${esc(ev[0].date)}</text><text x="${L + w}" y="12" text-anchor="end" font-size="10.5" fill="var(--muted)">今天</text>`;
    hs.forEach((h, i) => {
      const y = T + i * rowH + rowH / 2;
      o += `<text x="${L - 10}" y="${y + 4}" text-anchor="end" font-size="11" font-weight="600" fill="var(--text-secondary)">${esc(h.id)}</text><line x1="${L}" x2="${L + w}" y1="${y}" y2="${y}" stroke="var(--gridline)" stroke-width="1.5"/>`;
      ev.filter((e) => e.hypothesis === h.id).forEach((e) => {
        const x = xs(e.date), c = `var(${DCOLOR[e.direction]})`;
        const tp = tipHtml(e.title, [["日期", e.date], ["方向", { support: "支持", against: "反对", neutral: "中性" }[e.direction]], ["", e.note], ["来自", e.by === "ai" ? "AI 扫描" : e.by === "me" ? "我自己" : e.by]].concat(e.source ? [["来源", e.source]] : []));
        const shape = e.direction === "support" ? `<path d="M${x} ${y - 6}L${x + 5.5} ${y + 3.5}L${x - 5.5} ${y + 3.5}Z" fill="${c}"/>` :
          e.direction === "against" ? `<path d="M${x} ${y + 6}L${x + 5.5} ${y - 3.5}L${x - 5.5} ${y - 3.5}Z" fill="${c}"/>` : `<circle cx="${x}" cy="${y}" r="4.5" fill="${c}"/>`;
        const u = safeUrl(e.url);
        o += `<g data-tip="${tp}" style="cursor:${u ? "pointer" : "default"}" ${u ? `data-url="${esc(u)}"` : ""}><circle cx="${x}" cy="${y}" r="9" fill="transparent"/>${shape}</g>`;
      });
    });
    const other = ev.filter((e) => !e.hypothesis);
    if (other.length) o += `<text x="${L}" y="${H - 3}" font-size="10.5" fill="var(--muted)">另有 ${other.length} 条没有对应假设的证据</text>`;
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
  function evBar(list) {
    const sup = list.filter((e) => e.direction === "support").length, ag = list.filter((e) => e.direction === "against").length, neu = list.length - sup - ag;
    const tot = Math.max(1, list.length);
    return `<div class="evbar"><i style="width:${sup / tot * 100}%;background:var(--good)"></i><i style="width:${ag / tot * 100}%;background:var(--critical)"></i><i style="width:${neu / tot * 100}%;background:var(--baseline)"></i></div>
      <div class="evcount"><span style="color:var(--good)">支持 ${sup}</span><span style="color:var(--critical)">反对 ${ag}</span><span>中性 ${neu}</span></div>`;
  }
  function evItems(list) {
    return `<ul class="ev-list">${list.slice().reverse().map((e) => {
      const u = safeUrl(e.url);
      return `<li><i class="dot" style="background:var(${DCOLOR[e.direction]})"></i><span class="muted ev-date">${esc(e.date || "")}</span>
        <span>${e.note ? esc(e.note) : ""} <span class="muted">${u ? `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(e.title)}</a>` : esc(e.title)}</span></span></li>`;
    }).join("")}</ul>`;
  }
  function topicCard(t, bySym) {
      const groups = t.hypotheses.map((h) => ({ h, ev: t.evidence.filter((e) => e.hypothesis === h.id) }));
      const other = t.evidence.filter((e) => !e.hypothesis);
      if (other.length) groups.push({ h: { id: "其他", short: "没有对应假设", text: "这些证据没有标对应哪条假设。", status: "open", status_text: "" }, ev: other });
      const shortOf = (h) => h.short || (h.text.length > 16 ? h.text.slice(0, 16) + "…" : h.text);
      const key = (h) => esc(t.id + ":" + h.id);
      const scan = t.scan && t.scan !== "off" ? `<span>AI ${esc({ daily: "每天", weekly: "每周" }[t.scan])}找证据</span>` : "";
      return `<div class="topic"><div class="topic__head"><div><h3 class="topic__title">${esc(t.title)}</h3>
        <div class="topic__meta">${t.example ? '<span class="tag tag--muted">示例</span>' : ""}${t.kind === "theme" ? '<span class="tag tag--muted">主题</span>' : ""}
          <span class="tag ${t.status === "active" ? "tag--good" : "tag--muted"}">${esc({ active: "跟踪中", paused: "暂停", closed: "已结束" }[t.status])}</span>${scan}
          ${t.kind === "theme" ? t.symbols.map((s) => `<a class="chip" href="#/stock/${esc(encodeURIComponent(s))}">${esc((bySym[s] || {}).name || s)}</a>`).join("") : ""}</div></div>
        <div class="topic__sum">${evBar(t.evidence)}</div></div>
        <div class="hgrid">${groups.map(({ h, ev }) => `<button class="hcard" data-act="hyp" data-h="${key(h)}">
          <div class="hcard__top"><b>${esc(h.id)}</b>${h.status_text ? `<span class="tag ${HCOLOR[h.status]}">${esc(h.status_text)}</span>` : ""}</div>
          <div class="hcard__name">${esc(shortOf(h))}</div>${evBar(ev)}</button>`).join("")}</div>
        ${groups.map(({ h, ev }) => `<div class="hdetail" data-h="${key(h)}" hidden>
          <p class="hdetail__text"><b>${esc(h.id)}</b> ${esc(h.text)}</p>
          ${h.verify || h.wrong_if ? `<div class="hdetail__rules">${h.verify ? `<div class="hrule hrule--v"><div class="rc__k">怎么验证</div>${esc(h.verify)}</div>` : ""}${h.wrong_if ? `<div class="hrule hrule--w"><div class="rc__k">什么情况说明想错了</div>${esc(h.wrong_if)}</div>` : ""}</div>` : ""}
          ${ev.length ? evItems(ev) : '<p class="muted">还没有证据。</p>'}</div>`).join("")}
        ${t.kind === "theme" ? linkedStocksSVG(t.symbols, bySym) : ""}
        <div class="svg-wrap" style="margin-top:6px">${timelineSVG(t)}</div>
        ${(t.next || []).length ? `<div class="nextcard"><div class="rc__k">后续建议</div><ul>${t.next.map((n) => `<li>${esc(n)}</li>`).join("")}</ul></div>` : ""}
        ${t.body ? `<details class="fold"><summary>笔记</summary><div class="md">${md(t.body)}</div></details>` : ""}</div>`;
  }

  // 总览副标题：粗筛的步骤按这次结果实际跑的写，改了规则也对得上
  function overviewSteps() {
    const steps = (RUN.funnel || []).map((f) => f.title);
    return (steps.length ? steps.join(" → ") + " → " : "") + "细筛（AI 查原因，你定状态）→ 网格回放和监控";
  }

  // ---------- 研究（细筛进度） ----------
  // 原因卡、跟踪、状态是细筛的三步；这一页按状态列出所有股票，主题跟踪放下面
  async function renderResearch() {
    setNav("research");
    let data = { topics: [], problems: [] };
    try { data = await getJSON("/api/tracking"); } catch (e) { data.problems = [`看板读跟踪和细筛状态时出错（${e.message}）。在项目文件夹运行 check，或对 AI 说「检查一下配置」，看是哪个文件。`]; }
    const hub = data.hub;
    const topics = data.topics.filter((t) => !hub || !t.example);
    const bySym = {};
    (RUN.stocks || []).forEach((s) => { bySym[s.symbol] = s; });
    const fin = finalistRows();
    const cols = { "观察池": [], "研究中": [], "确认可买": [] };
    fin.forEach((s) => { if (liveStatus(s, data) === "观察池") cols["观察池"].push(s); });
    (RUN.stocks || []).forEach((s) => { const st = liveStatus(s, data); if (st === "研究中" || st === "确认可买") cols[st].push(s); });
    const mini = (s) => {
      const own = hub ? [] : topicsFor(topics, s.symbol).filter((t) => t.kind !== "theme");
      const ev = [].concat.apply([], own.map((t) => t.evidence)), hy = own.reduce((n, t) => n + t.hypotheses.length, 0);
      const sup = ev.filter((e) => e.direction === "support").length, ag = ev.filter((e) => e.direction === "against").length;
      const tr = hub ? "" : own.length ? `${hy} 条假设 · 支持 ${sup} · 反对 ${ag}` : "没开跟踪";
      const hot = recentEvidence(own).filter((r) => r.e.direction === "against").length;
      return `<div class="board-card${hot ? " board-card--bad" : ""}" data-href="#/stock/${esc(encodeURIComponent(s.symbol))}/research"><div class="board-card__top"><b>${esc(s.name)}</b><span>${hot ? `<span class="tag tag--bad">近 ${RECENT_DAYS} 天有反对证据</span> ` : ""}${verdictTag(s.reason)}</span></div>
        <div class="board-card__meta">${esc(s.symbol)}${s.rank ? " · 打分第 " + s.rank : ""}${tr ? " · " + tr : ""}</div></div>`;
    };
    const colHint = { "观察池": "粗筛通过，默认在这里", "研究中": "你在研究的", "确认可买": "你研究完、拍板了" };
    const board = `<div class="board">${Object.keys(cols).map((k) => `<div class="board__col"><div class="board__head">${decisionTag(k)} <b>${cols[k].length}</b> 只<span>${colHint[k]}</span></div>
      <div class="board__list">${cols[k].length ? cols[k].map(mini).join("") : '<div class="empty">没有</div>'}</div></div>`).join("")}</div>`;
    const step2 = hub ? `假设和证据写在 Hub 工作区：「给上汽集团建一条假设，按 Hub 的假设模板写，linked_entities 写 600104.SH。」` :
      `「帮我给美的开一个跟踪，先提三条值得验证的假设，每条写清怎么验证、什么情况说明想错了。」之后「按美的的假设，找最近三个月的证据记进去」。想每天自动找：「把美的的跟踪改成每天扫描，再帮我设一个每天收盘后运行的定时任务」。`;
    const howto = `<div class="panel help"><h2>怎么做细筛</h2>
      <p>估值、现金流这些能写成门槛的，粗筛已经做完。剩下「便宜是暂时的还是长期的」「壁垒在变强还是变弱」没法写成门槛，要研究。分三步，每步对你的 AI 说一句：</p>
      <table class="howto"><tbody>
        <tr><td><b>1. 查原因</b></td><td>「把还没有原因卡的股票逐只查清楚为什么便宜，写成原因卡。」AI 上网查公告、财报、新闻，判断是暂时性、结构性还是看不清，每条依据带出处。${RUN.reason_queue ? `现在有 <b>${RUN.reason_queue}</b> 只还没查或已过期。` : ""}</td></tr>
        <tr><td><b>2. 开跟踪</b></td><td>原因卡是暂时性或看不清、你想继续研究的，才开跟踪；判为结构性的一般不用开。${step2}</td></tr>
        <tr><td><b>3. 定状态</b></td><td>「把美的改成研究中」或「改成确认可买」。状态决定仓位档位，只有你说了 AI 才改。</td></tr>
      </tbody></table>
      <p class="hint help">假设成不成立由你决定：AI 只记证据，碰到「什么情况说明想错了」会单独提醒你，不会自己改结论。点下面任一只股票，进个股页的「细筛」区看这三步。</p></div>`;
    const themes = topics.filter((t) => t.kind === "theme");
    const orphan = topics.filter((t) => t.kind !== "theme" && !t.symbols.some((x) => bySym[x]));
    const tcards = themes.concat(orphan).map((t) => topicCard(t, bySym)).join("");
    const probs = [].concat(data.problems || [], RUN.card_problems || []);
    const hubPanel = hub ? `<div class="panel"><h2>假设写在 Hub 里</h2>
        <p>本看板已接入 AI Workspace Hub（<code>${esc(hub.root)}</code>）。假设写在 Hub 工作区的 <code>hypothesis/</code>，确定性写在每条假设文件顶部。在 Hub 看板点开一只股票，能看到挂在它下面的假设、确定性和研究。</p>
        <p><a href="${esc(hub.url)}" target="_blank" rel="noopener noreferrer">打开 Hub 看板 ↗</a>（要先在 Hub 的 hub-ui 文件夹运行 <code>npm start</code>）</p>
        ${topics.length ? `<p class="hint">下面是接入 Hub 前在 tracking/ 里写的跟踪，不会自动搬过去；要搬就让 AI 按 Hub 的假设模板重写。</p>` : ""}</div>` : "";
    app.innerHTML = header("研究", "细筛：AI 查原因 → 你写假设、AI 找证据 → 你定状态") + howto +
      `<div class="panel"><h2>每只股票研究到哪了</h2><p class="hint help">标签是原因卡的判断。点卡片进个股页的细筛区。</p>${board}</div>` + hubPanel +
      (tcards ? `<div class="panel"><h2>主题跟踪</h2><p class="hint help">一个主题关联几只股票，放不进单只股票的页面，所以列在这里。${orphan.length ? "没有出现在这次结果里的个股跟踪也放在这里。" : ""}</p></div>${tcards}
        <div class="legend-items" style="font-size:12px;color:var(--text-secondary)"><span class="legend-item"><i class="dot" style="background:var(--good)"></i>支持（▲）</span><span class="legend-item"><i class="dot" style="background:var(--critical)"></i>反对（▼）</span><span class="legend-item"><i class="dot" style="background:var(--muted)"></i>中性</span></div>` : "") +
      (probs.length ? `<div class="panel"><h2>格式有问题的文件</h2><ul>${probs.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></div>` : "");
  }

  // 细筛状态（config/decisions.yaml）：观察池 / 研究中 / 确认可买
  function decisionTag(st) {
    if (!st) return "";
    const cls = st === "确认可买" ? "tag--good" : st === "研究中" ? "tag--warn" : "tag--muted";
    return `<span class="tag ${cls}" title="细筛状态，写在 config/decisions.yaml，只有你说了 AI 才改">${esc(st)}</span>`;
  }
  // 仓位三档示意：横条长度按占总资金的 %
  function tierBarsHtml(pos) {
    const rows = [["观察池", "观察仓", pos.observe_pct, "--cat-3"], ["研究中", "研究清楚后", pos.research_pct, "--cat-4"], ["确认可买", "信仰仓", pos.confirmed_pct, "--cat-1"]];
    const max = Math.max(pos.max_single_pct, ...rows.map((r) => r[2])) || 1;
    return `<div class="tier-bars">${rows.map((r) => `<div class="tier-row"><span class="tier-row__k">${esc(r[0])}<small>${esc(r[1])}</small></span>
      <span class="tier-row__bar"><i style="width:${Math.min(r[2], pos.max_single_pct) / max * 100}%;background:var(${r[3]})"></i></span><b>${esc(Math.min(r[2], pos.max_single_pct))}%</b></div>`).join("")}
      <div class="tier-row tier-row--cap"><span class="tier-row__k">单只上限</span><span class="tier-row__bar"><i style="width:${pos.max_single_pct / max * 100}%"></i></span><b>${esc(pos.max_single_pct)}%</b></div></div>`;
  }
  function partHead(no, title, sub) {
    return `<div class="part-head"><span class="part-no">${esc(no)}</span><div><h2>${esc(title)}</h2><p>${sub}</p></div></div>`;
  }
  function onOff(on, text) {
    return `<li class="opt ${on ? "opt--on" : ""}"><span class="tag ${on ? "tag--good" : "tag--muted"}">${on ? "开" : "没开"}</span> ${text}</li>`;
  }

  // ---------- 规则：用大白话和示意图讲每一步，改规则交给用户的 AI ----------
  function flatRules(o, pre, out) {
    out = out || {};
    Object.keys(o || {}).forEach((k) => {
      const v = o[k], key = pre ? pre + "." + k : k;
      if (v && typeof v === "object" && !Array.isArray(v)) flatRules(v, key, out); else out[key] = JSON.stringify(v);
    });
    return out;
  }
  function sayAI(text, label) {
    return `<div class="say-ai"><span class="say-ai__k">${esc(label || "想改就对 AI 说")}</span><span class="say-ai__t">「${esc(text)}」</span><button class="say-ai__copy" data-copy="${esc(text)}">复制</button></div>`;
  }
  function ruleBlock(no, title, plain, visual, ask, count) {
    return `<section class="panel rule-block"><div class="rule-block__head"><span class="rule-no">${esc(no)}</span><h2>${esc(title)}</h2>${count || ""}</div>
      <div class="rule-block__body${visual ? "" : " rule-block__body--text"}"><div class="rule-block__text">${plain}</div>${visual ? `<div class="rule-block__viz">${visual}</div>` : ""}</div>${ask ? sayAI(ask) : ""}</section>`;
  }
  // 相关性分组的结果（开了 position.correlation_group 才有）
  function correlationHtml() {
    const gs = RUN.correlation_groups;
    if (!gs) return "";
    if (!gs.length) return `<p class="hint">这次通过筛选的股票里，没有涨跌高度同步的组。</p>`;
    const nm = {}; (RUN.stocks || []).forEach((x) => { nm[x.symbol] = x.name; });
    return `<ul>${gs.map((gr) => `<li>${gr.symbols.map((x) => esc(nm[x] || x)).join("、")}：建议仓位合计 <b>${num(gr.suggested_pct, 1)}%</b>${gr.over ? ' <span class="tag tag--warn">超过上限</span>' : ""}</li>`).join("")}</ul>`;
  }
  // 估值分位尺：0~100，够低的区域、卖出线
  function pctRulerSVG(maxP, exitP) {
    const W = 460, H = 92, L = 14, w = W - 28, xs = (v) => L + clamp(v, 0, 100) / 100 * w, y = 40;
    let o = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="估值分位示意">`;
    o += `<rect x="${L}" y="${y}" width="${w}" height="12" rx="6" fill="var(--surface-3)"/>`;
    o += `<rect x="${L}" y="${y}" width="${xs(maxP) - L}" height="12" rx="6" fill="var(--good)"/>`;
    o += `<text x="${L}" y="${y - 10}" font-size="12" font-weight="650" fill="var(--good)">≤ ${maxP}%：够低，出现买入信号</text>`;
    if (isNum(exitP)) {
      o += `<line x1="${xs(exitP)}" x2="${xs(exitP)}" y1="${y - 4}" y2="${y + 16}" stroke="var(--cat-2)" stroke-width="2.5"/>` +
        `<text x="${xs(exitP)}" y="${y + 32}" text-anchor="middle" font-size="12" font-weight="650" fill="var(--cat-2)">回到 ${exitP}%：回放里卖出</text>`;
    }
    [0, 100].forEach((t) => { o += `<text x="${xs(t)}" y="${H - 4}" text-anchor="${t ? "end" : "start"}" font-size="11" fill="var(--muted)">${t ? "历史最贵" : "历史最便宜"}</text>`; });
    return o + "</svg>";
  }
  // 年份格子：n 年里至少 k 年为正
  function yearBoxes(n, k, label) {
    let cells = "";
    for (let i = 0; i < n; i++) cells += `<i class="${i < k ? "ok" : "free"}" title="${i < k ? "要为正" : "可以为负"}"></i>`;
    return `<div class="year-boxes"><div class="year-boxes__k">${esc(label)}</div><div class="year-boxes__cells">${cells}</div><div class="year-boxes__n">${n} 年里至少 ${k} 年为正</div></div>`;
  }
  function ratioBarSVG(min) {
    const W = 460, H = 58, L = 14, w = W - 28, m = 1.5, xs = (v) => L + clamp(v, 0, m) / m * w, y = 24;
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="自由现金流占利润的门槛">` +
      `<rect x="${L}" y="${y}" width="${w}" height="10" rx="5" fill="var(--surface-3)"/>` +
      `<rect x="${xs(min)}" y="${y}" width="${L + w - xs(min)}" height="10" rx="5" fill="var(--good)"/>` +
      `<text x="${xs(min) + 4}" y="${y - 8}" font-size="12" font-weight="650" fill="var(--good)">≥ ${Math.round(min * 100)}%：利润大多是真金白银，过</text>` +
      `<text x="${xs(1)}" y="${y + 26}" text-anchor="middle" font-size="11" fill="var(--muted)">100%：利润全部变成现金</text>` +
      `<text x="${L}" y="${y + 26}" font-size="11" fill="var(--muted)">0%</text></svg>`;
  }
  function debtBlocksHtml(max) {
    let b = "";
    for (let i = 0; i < Math.ceil(max); i++) b += `<i style="width:${Math.min(1, max - i) * 56}px"></i>`;
    return `<div class="debt-blocks"><div><span class="debt-blocks__k">净负债</span><span class="debt-blocks__bar debt-blocks__bar--debt" style="width:${max * 56 + (Math.ceil(max) - 1) * 4}px"></span></div>
      <div><span class="debt-blocks__k">经营现金流</span><span class="debt-blocks__cells">${b}</span></div>
      <div class="hint" style="margin:4px 0 0">净负债不超过 ${max} 年的经营现金流，也就是不靠借新债，约 ${max} 年能用经营赚的钱还清；手里现金比负债多的公司直接过。</div></div>`;
  }
  function weightBarHtml(rk) {
    const parts = [["估值有多低", rk.weight_valuation_depth, "--cat-1"], ["利润有多少变成现金", rk.weight_cash_quality, "--cat-3"], ["AI 判断原因是不是暂时的", rk.weight_reason, "--cat-5"]];
    const tot = parts.reduce((a, p) => a + (p[1] || 0), 0) || 1;
    const bar = parts.filter((p) => p[1] > 0).map((p) => `<div style="width:${p[1] / tot * 100}%;background:var(${p[2]})" data-tip="${esc(esc(p[0]) + "：" + Math.round(p[1] / tot * 100) + "%")}"></div>`).join("");
    const leg = parts.map((p) => `<span class="legend-item"><i class="swatch" style="background:var(${p[2]})"></i>${esc(p[0])} <b>${Math.round((p[1] || 0) / tot * 100)}%</b></span>`).join("");
    return `<div class="weight-bar">${bar}</div><div class="legend-items" style="margin-top:8px;font-size:12px">${leg}</div>`;
  }
  // 网格示意：股价一路跌、每跌一格加仓，止损线，估值回到中位数卖出
  function gridDiagramSVG(g) {
    const W = 520, H = 250, L = 96, R = 20, T = 22, B = 30, w = W - L - R, h = H - T - B;
    const step = g.step_pct / 100, n = g.max_lots;
    const lots = []; for (let i = 0; i < n; i++) lots.push(100 * (1 - step * i));
    const avg = lots.reduce((a, b) => a + b, 0) / n, stop = isNum(g.stop_loss_pct) ? avg * (1 - g.stop_loss_pct / 100) : null;
    const lo = Math.min(lots[n - 1] - 6, stop != null ? stop - 4 : 999), hi = 118;
    const yv = (v) => T + (1 - (v - lo) / (hi - lo)) * h;
    const xAt = (i) => L + 20 + i * (w * 0.62 / Math.max(1, n - 1));
    let o = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="网格回放示意">`;
    // 价格路径：每格之间先小反弹再跌，最后回升到卖出点
    let d = `M${L} ${yv(103)} L${xAt(0)} ${yv(100)}`;
    for (let i = 1; i < n; i++) d += ` L${(xAt(i - 1) + xAt(i)) / 2} ${yv(lots[i - 1] - step * 30)} L${xAt(i)} ${yv(lots[i])}`;
    const xEnd = L + w - 30;
    d += ` L${xAt(n - 1) + 20} ${yv(lots[n - 1] - 3)} L${(xAt(n - 1) + xEnd) / 2} ${yv(avg)} L${xEnd} ${yv(112)}`;
    lots.forEach((v, i) => {
      o += `<line x1="${L}" x2="${xAt(i)}" y1="${yv(v)}" y2="${yv(v)}" stroke="var(--gridline)" stroke-dasharray="3 3"/>` +
        `<text x="${L - 6}" y="${yv(v) + 4}" text-anchor="end" font-size="11" fill="var(--text-secondary)">第 ${i + 1} 格${i ? " −" + Math.round(step * i * 100) + "%" : ""}</text>`;
    });
    if (stop != null) o += `<line x1="${L}" x2="${L + w}" y1="${yv(stop)}" y2="${yv(stop)}" stroke="var(--warning)" stroke-width="1.5" stroke-dasharray="6 4"/>` +
      `<text x="${L + w}" y="${yv(stop) - 5}" text-anchor="end" font-size="11" font-weight="650" fill="var(--warning)">止损线：比平均成本低 ${g.stop_loss_pct}%</text>`;
    o += `<path d="${d}" fill="none" stroke="var(--text-secondary)" stroke-width="2" stroke-linejoin="round"/>`;
    lots.forEach((v, i) => { o += `<circle cx="${xAt(i)}" cy="${yv(v)}" r="6" fill="var(--cat-1)" stroke="var(--surface-1)" stroke-width="2"/>`; });
    o += `<circle cx="${xEnd}" cy="${yv(112)}" r="6" fill="var(--cat-2)" stroke="var(--surface-1)" stroke-width="2"/>` +
      `<text x="${xEnd - 10}" y="${yv(112) - 10}" text-anchor="end" font-size="11" font-weight="650" fill="var(--cat-2)">估值回到 ${g.exit_percentile}% 分位：全部卖出</text>`;
    o += `<text x="${L}" y="${H - 8}" font-size="11" fill="var(--muted)">时间 →（示意图，不是真实股价）</text>`;
    return o + "</svg>";
  }
  async function renderRules() {
    setNav("rules");
    let r = { text: "", parsed: null };
    try { r = await getJSON("/api/rules"); } catch (e) { /* 用这次结果的规则 */ }
    const used = RUN.rules, R0 = r.parsed || used;
    const fu = flatRules(used), ff = r.parsed ? flatRules(r.parsed) : fu;
    // 没写和写 null 当成一样（新加的可选项在旧结果里没有）
    const same = (x, y) => (x === undefined ? "null" : x) === (y === undefined ? "null" : y);
    const changed = Object.keys(Object.assign({}, fu, ff)).filter((k) => !same(fu[k], ff[k]));
    const v = R0.valuation || {}, sc = R0.sector || {}, cf = R0.cashflow || {}, rk = R0.ranking || {}, g = R0.grid || {}, ch = R0.charts || {};
    const fun = {}; (RUN.funnel || []).forEach((f) => { fun[f.step] = f; });
    const cnt = (step) => fun[step] ? `<span class="rule-count">这次：${fun[step].entered} 只 → <b>${fun[step].passed}</b> 只通过</span>` : "";
    const metricName = { pb: "PB（市净率）", pe_ttm: "PE（滚动市盈率）" };
    const ms = (v.metrics || []).map((m) => metricName[m] || m);
    const chips = (arr, cls) => (arr || []).map((k) => `<span class="kw ${cls || ""}">${esc(k)}</span>`).join("");
    const pipe = R0.pipeline || [];
    const flowNames = { valuation: "估值够低", sector: "行业适用", cashflow: "现金流过关", quality: "赚钱能力稳定" };
    const q = R0.quality || {}, buy = R0.buy || {}, pos = R0.position, rs = R0.respond || g, risk = R0.risk, rep = R0.replay || g;
    const dec = { "研究中": 0, "确认可买": 0 }; (RUN.stocks || []).forEach((x) => { if (dec[x.decision] != null) dec[x.decision]++; });
    const flow = [`<div class="flow-step flow-step--pool"><b>股票池</b><span>${RUN.universe_size} 只</span></div>`]
      .concat(pipe.map((n, i) => `<div class="flow-step"><b>${i + 1}. ${esc(flowNames[n] || stepTitle(n))}</b><span>${fun[n] ? fun[n].passed + " 只通过" : "—"}</span></div>`))
      .concat([`<div class="flow-step flow-step--ai"><b>AI 查原因</b><span>原因卡</span></div>`, `<div class="flow-step flow-step--ai"><b>你拍板</b><span>确认可买 ${dec["确认可买"]} 只</span></div>`])
      .join('<span class="flow-arrow">→</span>');
    const banner = changed.length ? `<div class="panel rule-banner"><b>规则文件改过了，看板上的结果还是旧规则跑的。</b> 改动的项：${changed.slice(0, 6).map((k) => `<code>${esc(k)}</code> ${esc(fu[k] || "无")} → ${esc(ff[k] || "删掉了")}`).join("；")}${changed.length > 6 ? ` 等 ${changed.length} 项` : ""}。${sayAI("用新规则重跑一遍")}</div>` : "";
    const exitOk = isNum(rs.exit_percentile);
    const right = buy.entry === "right";
    app.innerHTML = header("规则", `当前策略：${esc(R0.strategy || "价值回归")}。一套策略分五部分：选股、买入、仓位、应对、风控`) + banner +
      `<div class="panel rule-howto"><div class="rule-howto__icon">AI</div><div><h2>这个页面只用来看，改规则交给你的 AI</h2>
        <p>每一项下面都有一句示范，复制给你的 AI（Claude Code、Codex、Cursor 都行）。它会改规则文件、检查有没有写错，再重跑一遍让看板更新。也可以一次说好几条，比如「估值门槛放宽到 20% 分位，网格每跌 10% 加一格，改完重跑」。</p></div></div>` +
      partHead("1/5", "选股", "粗筛用客观门槛，程序自动跑；细筛是主观判断，AI 帮你查，最后你拍板。") +
      `<div class="panel"><h2>粗筛顺序</h2><p class="hint help">从左到右一关一关过，前一关没过的股票后面不再看。数字是这次运行的结果。</p><div class="flow">${flow}</div></div>` +
      ruleBlock("1", "估值够低", `<p>拿现在的 ${esc(ms.join(" 和 "))}，和这只股票<b>自己过去 ${v.lookback_years} 年</b>比，排个位置（分位）。</p>
        <p>排在最便宜的 <b>${v.max_percentile}%</b> 以内才算够低，也就是比过去 ${100 - v.max_percentile}% 的时候都便宜。${(v.metrics || []).length > 1 ? (v.mode === "all" ? "两个指标<b>都要</b>够低。" : "两个指标<b>任一个</b>够低就算过。") : ""}</p>
        <p>上市不满 <b>${v.min_history_years} 年</b>的不看，历史太短，比不出高低。</p>
        <p>周期股只看 PB：利润在谷底时 PE 反而很高，会看错。行业名里带下面这些词的算周期股：</p><div class="kw-list">${chips(v.cyclical_keywords)}</div>`,
        pctRulerSVG(v.max_percentile, exitOk ? rs.exit_percentile : null), `把估值门槛从 ${v.max_percentile}% 分位放宽到 ${Math.min(50, v.max_percentile * 2)}%`, cnt("valuation")) +
      ruleBlock("2", "行业适用", `<p>下面这些行业<b>直接排除</b>：它们的现金流和负债跟普通公司不是一回事（比如银行的负债就是存款），下一关的现金流标准对它们不适用。</p><p>行业名里带这些词就排除：</p>`,
        `<div class="kw-list kw-list--big">${chips(sc.exclude_keywords, "kw--out")}</div>`, "把地产从排除名单里去掉", cnt("sector")) +
      ruleBlock("3", "现金流过关", `<p>看最近 <b>${cf.years}</b> 个完整财年的年报，四个条件都满足才算过：</p>
        <ol><li>经营现金流：${cf.years} 年里至少 <b>${cf.ocf_positive_min_years}</b> 年为正。</li>
        <li>自由现金流（经营现金流减去资本开支）：至少 <b>${cf.fcf_positive_min_years}</b> 年为正。</li>
        <li>${cf.years} 年加总的自由现金流 ≥ 加总净利润的 <b>${Math.round(cf.fcf_to_profit_min * 100)}%</b>，说明利润是真赚到了钱，不是只在账面上。</li>
        <li>净负债 ≤ <b>${cf.net_debt_to_ocf_max}</b> 倍的年经营现金流。</li></ol>`,
        yearBoxes(cf.years, cf.ocf_positive_min_years, "经营现金流") + yearBoxes(cf.years, cf.fcf_positive_min_years, "自由现金流") + ratioBarSVG(cf.fcf_to_profit_min) + debtBlocksHtml(cf.net_debt_to_ocf_max),
        `自由现金流只要求 ${Math.max(1, cf.fcf_positive_min_years - 1)} 年为正`, cnt("cashflow")) +
      (pipe.includes("quality") ? ruleBlock("4", "赚钱能力稳定", `<p>看最近 <b>${q.years}</b> 个财年的 ROIC（投入资本回报率，怎么算见<a href="${REPO}docs/advanced.md" target="_blank" rel="noopener noreferrer">原理和细节</a>）。</p>
        <p>其中至少 <b>${q.min_good_years}</b> 年 ROIC ≥ <b>${q.roic_min}%</b> 才算过，用来挡掉偶尔赚一年钱的公司。</p>`,
        yearBoxes(q.years, q.min_good_years, `ROIC ≥ ${q.roic_min}%`), `ROIC 门槛从 ${q.roic_min}% 改成 ${q.roic_min + 2}%`, cnt("quality")) : "") +
      ruleBlock("排", "打分排序", `<p>过了粗筛的股票按下面三项打分，满分 100。分数最高的 <b>${rk.top_n}</b> 只标「建议深入研究」。</p>
        <p>AI 原因卡的判断：暂时性的问题得满分，看不清得一半，结构性的问题得 0 分。原因卡还没写的按看不清算。</p>`,
        weightBarHtml(rk), "排序更看重现金流，三项改成 30%、50%、20%") +
      ruleBlock("细", "细筛：你拍板", `<p>动态壁垒在加强还是减弱、空间在变大还是变小，这些没有客观门槛。AI 查原因、写原因卡，帮你研究；<b>结论由你定</b>。</p>
        <ul><li><b>观察池</b>：粗筛通过就是，不用写。</li><li><b>研究中</b>：你开始研究了。</li><li><b>确认可买</b>：你研究完、拍板了。</li></ul>
        <p>状态写在 <code>config/decisions.yaml</code>，决定下面「仓位」给多少。AI 不替你改，你说了才改。每只研究到哪了，看「研究」页。</p>`,
        `<div class="kw-list kw-list--big"><span class="kw">观察池</span><span class="flow-arrow">→</span><span class="kw">研究中 ${dec["研究中"]} 只</span><span class="flow-arrow">→</span><span class="kw">确认可买 ${dec["确认可买"]} 只</span></div>`,
        "把上汽集团改成确认可买") +
      partHead("2/5", "买入", "什么价格算低、什么时机买。") +
      ruleBlock("价", "价格：估值够低", `<p>价格标准就是上面第 1 关：估值在自己过去 ${v.lookback_years} 年里排进最便宜的 <b>${v.max_percentile}%</b>，就出现买入信号。</p>`,
        pctRulerSVG(v.max_percentile, exitOk ? rs.exit_percentile : null), `估值门槛改成 ${Math.max(5, v.max_percentile / 2)}% 分位，更严一些`) +
      ruleBlock("时", right ? "时机：右侧，等企稳再买" : "时机：左侧，越跌越买", right ?
        `<p>出现估值信号后<b>先不买</b>，等收盘价第一次站上 <b>${buy.right_ma_days}</b> 日均线（企稳）再买第 1 格。还没企稳估值就回升了，这次信号作废。</p>
        <p>之后每比上一格的买入价再<b>涨</b> <b>${buy.step_pct}%</b> 加一格，最多 <b>${buy.max_lots}</b> 格，每格金额相同。</p>` :
        `<p>出现估值信号后，第二天开盘买第 1 格。</p><p>之后每比上一格的买入价再<b>跌</b> <b>${buy.step_pct}%</b> 加一格，最多 <b>${buy.max_lots}</b> 格，每格金额相同。</p>
        <p>另一种做法是右侧：等企稳再买、越涨越买。想看两种做法的回放对比，改成右侧重跑一遍。</p>`,
        right ? "" : gridDiagramSVG(g), right ? "改回左侧：信号出现就买，越跌越买" : `改成右侧买入：等收盘站上 20 日均线再买`) +
      partHead("3/5", "仓位", "每只股票买多少，按你给它的细筛状态定。") +
      (pos ? ruleBlock("仓", "三档仓位", `<p>按 <code>config/decisions.yaml</code> 里的状态给建议仓位（占总资金的 %），再平均分到 ${buy.max_lots} 格：</p>
        <ul><li>观察池：<b>${pos.observe_pct}%</b>，每格约 ${num(Math.min(pos.observe_pct, pos.max_single_pct) / buy.max_lots, 2)}%。</li>
        <li>研究中：<b>${pos.research_pct}%</b>。</li><li>确认可买：<b>${pos.confirmed_pct}%</b>。</li></ul>
        <p>单只最多 <b>${pos.max_single_pct}%</b>，最多同时拿 <b>${pos.max_positions}</b> 只。个股页「如果今天开始」按这个给建议。</p>
        <p class="hint">${pos.correlation_group ? `已开相关性分组：过去 ${pos.correlation_group.window_days} 个交易日涨跌相关系数超过 ${pos.correlation_group.threshold} 的算同一组，同一组合计不超过 ${pos.correlation_group.max_group_pct}%。` : "相关性分组没开：开了以后，涨跌高度同步的股票算一组，同一组合计设上限，防止看似分散、其实押同一个因子。"}</p>
        ${correlationHtml()}`,
        tierBarsHtml(pos), pos.correlation_group ? "关掉相关性分组" : "打开相关性分组，同一组合计不超过 30%") :
        `<div class="panel"><p>规则文件里没写仓位（position 段）。${sayAI("按三档仓位设置：观察仓 2%、研究中 5%、确认可买 10%，单只最多 10%")}</p></div>`) +
      partHead("4/5", "应对", "买之前就想好：涨了、跌了、基本面变了怎么办。买入以后人就不客观了。") +
      ruleBlock("应", "卖出和停止加格", `<ul>
        <li>估值分位回到 <b>${rs.exit_percentile}%</b> 以上（${rs.exit_percentile === 50 ? "历史中位数" : "这个位置"}），全部卖出。</li>
        <li>${isNum(rs.stop_loss_pct) ? `收盘价比平均成本低 <b>${rs.stop_loss_pct}%</b>，全部止损。` : "不设止损。"}</li>
        ${rs.halt_on_fundamental_break ? "<li>新年报显示现金流不再过关，就不再加格。</li>" : ""}
        <li>卖出后至少隔 <b>${rs.cooldown_days}</b> 天才重新开始。</li></ul>
        <p>可选项，默认不开：</p><ul class="opts">
        ${onOff(isNum(rs.take_profit_half_percentile), isNum(rs.take_profit_half_percentile) ? `分批止盈：估值分位先回到 <b>${rs.take_profit_half_percentile}%</b> 卖一半，回到 ${rs.exit_percentile}% 再卖剩下的。` : "分批止盈：估值回升到一半先卖一半。")}
        ${onOff(!!rs.sell_on_fundamental_break, "基本面变坏（现金流不再过关）直接卖出，而不只是停止加格。")}
        ${onOff(isNum(rs.max_hold_years), isNum(rs.max_hold_years) ? `时间止损：买入满 <b>${rs.max_hold_years}</b> 年估值还没回到 ${rs.exit_percentile}%，卖出。` : "时间止损：买入满几年估值还没回归就卖出。")}</ul>`,
        "", isNum(rs.take_profit_half_percentile) ? "关掉分批止盈" : "打开分批止盈：估值回到 30% 分位先卖一半") +
      partHead("5/5", "风控", "组合层面的纪律。本项目不模拟整个组合，写下来提醒自己照做。") +
      (risk ? ruleBlock("风", "回撤降仓", `<ul>${risk.drawdown_steps.map((st) => `<li>组合从最高点回撤 <b>${st[0]}%</b>，所有持仓按比例降到 <b>${st[1] / 10}</b> 成。</li>`).join("")}
        <li>回撤收窄到 <b>${risk.recover_within_pct}%</b> 以内，再等 <b>${risk.wait_days}</b> 个交易日，才恢复满仓。</li></ul>`, "", "回撤 12% 才开始降仓") :
        `<div class="panel"><p>没设。要设可以对 AI 说下面这句，它会按「回撤 10% 降到 7 成、回撤 15% 降到 5 成，收窄到 5% 以内再等 20 个交易日恢复」写进去，并问你要不要改数字。</p>${sayAI("帮我设上组合风控")}</div>`) +
      `<div class="grid"><div class="panel"><h2>回放设置</h2><p>回放过去 <b>${rep.replay_years}</b> 年，每一天只用当天以前能看到的数据。年报在财年结束 ${rep.report_lag_days} 天后（A 股按公告日）才算看得到。每笔买卖按单边 <b>${isNum(rep.cost_pct) ? rep.cost_pct : 0}%</b> 扣交易成本。</p>
        <p>回放是一只一只股票的，不是整个组合。想看全股票池每一只按规则回放的结果，对 AI 说「跑一遍回测」。</p>${sayAI("跑一遍回测")}</div>
        <div class="panel"><h2>数据不全时</h2><p>${R0.on_missing === "pass" ? "当作<b>过了</b>，宽松一些。不过回放要求现金流明确过关才买，这类股票在回放里不会买入。" : "当作<b>没过</b>，宁可漏掉也不放进来。全部股票页里这类股票标「数据不足」。"}</p>${sayAI(R0.on_missing === "pass" ? "数据不全的股票当作没过" : "数据不全的股票先放过，我自己看")}</div>
        <div class="panel"><h2>估值地图的分界线</h2><p>只影响画图，不影响筛选。ROIC 高于 <b>${ch.quadrant_roic}%</b> 算回报高；PE 分界线${isNum(ch.quadrant_pe) ? `是 <b>${ch.quadrant_pe}</b>` : "用股票池的中位数"}，PB 分界线${isNum(ch.quadrant_pb) ? `是 <b>${ch.quadrant_pb}</b>` : "用股票池的中位数"}。</p>${sayAI("四象限的 ROIC 分界线改成 15%")}</div></div>
      <details class="panel raw-rules"><summary>看原始规则文件（给 AI 和想自己改的人）</summary><p class="hint help">文件在 config/rules.yaml。每一项上方都有中文注释。</p><pre class="code">${esc(r.text || JSON.stringify(used, null, 2))}</pre></details>`;
  }

  const REPO = "https://github.com/Benboerba620/visual-stock/blob/main/";
  async function renderAbout() {
    setNav("about");
    let ver = null;
    try { ver = await getJSON("/api/version"); } catch (e) { /* 旧看板没有这个接口，就用当前地址 */ }
    const here = location.origin + "/", home = (ver && ver.default_url) || here;
    const cost = (RUN.rules.grid || {}).cost_pct, demo = RUN.serving_mode === "demo";
    const first = (finalistRows()[0] || (RUN.stocks || [])[0]);
    const stockLink = first ? `<a href="#/stock/${esc(encodeURIComponent(first.symbol))}">${esc(first.name)}</a>` : "任意一只股票";
    const canRefresh = REF && REF.available;
    const step = (no, title, body) => `<li><b>${no}. ${title}</b><br>${body}</li>`;
    const page = (href, name, what) => `<tr><td><a href="${href}">${name}</a></td><td>${what}</td></tr>`;
    app.innerHTML = header("新手手册", "第一次用，按顺序看下面四步就够了") + `
      <div class="panel alert"><h2>先加个书签</h2>
      <p>看板的地址固定是 <a href="${esc(home)}"><b>${esc(home)}</b></a>。现在按 <b>Ctrl + D</b>（Windows）或 <b>⌘ + D</b>（Mac）加书签，以后点书签就能打开。</p>
      ${home !== here ? `<p class="muted">你现在开的是 <code>${esc(here)}</code>，这是临时换的端口。平时用上面那个地址。</p>` : ""}
      <p>书签打不开，说明看板没在运行：Mac 双击项目文件夹里的 <code>avr.command</code>，Windows 双击 <code>avr.bat</code>，或者对你的 AI 说「打开看板」。双击弹出的黑色窗口别关，关了看板就停了。</p></div>

      <div class="panel"><h2>第一次用：四步</h2><ol class="manual-steps">
      ${step(1, "看筛出了哪些股票", `打开 <a href="#/">总览</a>。上面是筛选漏斗，下面是通过筛选的股票卡片，按打分排好了。`)}
      ${step(2, "点开一只看细节", `比如 ${stockLink}。个股页分三块：估值在历史什么位置、AI 查的「为什么便宜」、按规则过去几年怎么买卖。`)}
      ${step(3, "研究，定状态", `到 <a href="#/research">研究</a> 页看每只股票研究到哪了。研究完对 AI 说「把某某改成研究中」或「改成确认可买」，建议仓位跟着变。`)}
      ${step(4, "看规则，想改就说", `<a href="#/rules">规则</a> 页列出每一步的门槛。每条下面都有一句可以复制给 AI 的话，改完看板自动更新。`)}
      </ol></div>

      <div class="grid"><div class="panel"><h2>每个页面是干什么的</h2><table class="manual-table">
      ${page("#/", "总览", "筛选漏斗、通过的股票、最近有没有新证据")}
      ${page("#/map", "估值地图", "所有股票的 PE 和 ROIC 画在一张图上，左上角是便宜且回报高的")}
      ${page("#/all", "全部股票", "每只股票被哪一步筛掉、为什么")}
      ${page("#/research", "研究", "细筛进度、你的跟踪假设和证据")}
      ${page("#/rules", "规则", "每一步的门槛，怎么改")}
      </table></div>

      <div class="panel"><h2>常用操作</h2>
      <p><b>更新数据</b>：${canRefresh ? `点这里 <button class="chip chip--btn" data-act="refresh">刷新数据</button>，约 5 分钟，跑的时候可以接着看。不用 AI。` : demo ? "现在是演示数据，不能在看板上刷新。用真实数据要对 AI 说「用真实数据跑一遍」。" : "对 AI 说「用最新数据重跑一遍」。"}</p>
      <p><b>下面这些复制给你的 AI 就行</b>：</p>
      ${sayAI("帮我设成每个工作日收盘后自动更新", "每天自动更新")}
      ${sayAI(`把${first ? first.name : "美的"}改成研究中`, "定状态")}
      ${sayAI(`帮我给${first ? first.name : "美的"}开一个跟踪，先提三条值得验证的假设`, "开跟踪")}
      ${sayAI("跑一遍回测", "全股票池回测")}</div></div>

      <div class="panel"><h2>出问题怎么办</h2><table class="manual-table">
      <tr><td>书签打不开</td><td>看板没在运行。按上面「先加个书签」里的办法重新打开。</td></tr>
      <tr><td>点「刷新数据」失败</td><td>看板会自动再试一次。还不行，页面上会出一句话，复制给 AI，它会找原因并修好。</td></tr>
      <tr><td>打开时说端口被占用</td><td>如果占着的是同一个项目的看板，程序会直接打开它，不用管。如果是别的看板，关掉它的黑色窗口再打开。只有别的软件占着 ${esc(home.split(":").pop().replace("/", ""))} 端口时，才需要换端口。</td></tr>
      <tr><td>Windows 上报「不是 UTF-8」</td><td>报错里写了是哪个文件。用记事本打开它，「另存为」时编码选 UTF-8。</td></tr>
      <tr><td>其他问题</td><td>把报错原文整段复制给你的 AI。</td></tr>
      </table></div>

      <div class="panel"><h2>这个看板做什么</h2>
      <p>把一套投资策略画出来。现在内置的案例是「价值回归」：在 A 股和港股里，找估值跌到自己历史低位、现金流还健康的公司，按规则模拟过去几年怎么买卖。分五部分：</p><ol>
      <li><b>选股</b>：先用门槛粗筛（估值够低、行业适用、现金流过关、赚钱能力稳定），再由你细筛：AI 查清「为什么便宜」，你研究后定状态。</li>
      <li><b>买入</b>：估值够低时买第一格，之后按规则加格。</li>
      <li><b>仓位</b>：按你定的状态（观察池、研究中、确认可买）给建议仓位。</li>
      <li><b>应对</b>：止损、估值回到中位数卖出、基本面变坏停止加格。</li>
      <li><b>风控</b>：组合层面的纪律，默认不设。</li></ol>
      <h2>数据</h2>
      <p>默认用免费的 <a href="https://github.com/akfamily/akshare" target="_blank" rel="noopener noreferrer">AKShare</a>，不是实时的：行情是每天收盘价，估值历史大约每周一个点。</p>
      <h2>要知道的局限</h2><ul>
      <li>回放是一只一只股票按规则模拟过去，不是整个组合的回测。${isNum(cost) && cost > 0 ? `每笔买卖按 ${esc(cost)}% 扣了交易费用。` : ""}</li>
      <li>股票池是今天的成分股，中途被剔除的公司不在里面，回放结果会比真实情况好看。</li>
      <li>这是方法演示，不是投资建议。</li></ul>
      <h2>想看更多</h2><ul>
      <li><a href="${REPO}README.md" target="_blank" rel="noopener noreferrer">项目介绍</a>：怎么安装、常见问题</li>
      <li><a href="${REPO}docs/commands.md" target="_blank" rel="noopener noreferrer">命令参考</a>：不用 AI、自己敲命令时看</li>
      <li><a href="${REPO}docs/advanced.md" target="_blank" rel="noopener noreferrer">原理和细节</a>：数据来源、ROIC 怎么算、怎么接别的数据</li></ul></div>`;
  }


  // ---------- 路由 ----------
  async function route() {
    clearCharts();
    tip.classList.remove("show");
    const h = location.hash || "#/";
    try {
      if (!RUN) RUN = await getJSON("/api/run");
      if (!REF) await loadRefresh();
    } catch (e) {
      app.innerHTML = `<div class="panel"><h2>还没有结果</h2><p>${esc(e.message)}</p></div>`;
      return;
    }
    window.scrollTo(0, 0);
    if (h.startsWith("#/stock/")) {
      const rest = h.slice(8), focus = rest.endsWith("/research");
      return renderStock(decodeURIComponent(focus ? rest.slice(0, -9) : rest), focus);
    }
    if (h === "#/map") return renderMap();
    if (h === "#/all") return renderAll();
    if (h === "#/research" || h === "#/tracking" || h === "#/reasons") return renderResearch();
    if (h === "#/rules") return renderRules();
    if (h === "#/about") return renderAbout();
    return renderHome();
  }
  window.addEventListener("hashchange", route);
  route();
})();
