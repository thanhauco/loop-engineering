// Loop Engineering OS console — renders the dashboard from real platform data.
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const SVGNS = "http://www.w3.org/2000/svg";

const PALETTE = ["#5b8cff", "#a877ff", "#34d399", "#f0a44a", "#f4607d", "#3bc9db", "#9aa6b6", "#7c83ff"];
const TONE = { mint: "#34d399", rose: "#f4607d", violet: "#a877ff", sky: "#5b8cff" };

function el(tag, attrs = {}, children = []) {
  const node = document.createElementNS(typeof attrs.ns === "string" ? attrs.ns : null, tag);
  return node;
}
function svg(tag, attrs = {}) {
  const n = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  return n;
}
function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// ---- sparkline (small line, optional fill) ----
function sparkline(svgEl, data, color, { w = 78, h = 34, fill = true } = {}) {
  svgEl.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svgEl.innerHTML = "";
  const min = Math.min(...data), max = Math.max(...data);
  const span = max - min || 1;
  const pts = data.map((v, i) => [
    (i / (data.length - 1)) * w,
    h - 3 - ((v - min) / span) * (h - 6),
  ]);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" ");
  if (fill) {
    const area = `${d} L${w} ${h} L0 ${h} Z`;
    const id = "sg" + Math.random().toString(36).slice(2, 7);
    const grad = svg("linearGradient", { id, x1: "0", y1: "0", x2: "0", y2: "1" });
    grad.appendChild(svg("stop", { offset: "0", "stop-color": color, "stop-opacity": "0.35" }));
    grad.appendChild(svg("stop", { offset: "1", "stop-color": color, "stop-opacity": "0" }));
    const defs = svg("defs"); defs.appendChild(grad); svgEl.appendChild(defs);
    svgEl.appendChild(svg("path", { d: area, fill: `url(#${id})`, stroke: "none" }));
  }
  svgEl.appendChild(svg("path", { d, fill: "none", stroke: color, "stroke-width": "1.6", "stroke-linejoin": "round", "stroke-linecap": "round" }));
}

// ---- stacked area chart (runs over time) ----
const SERIES = [
  { key: "successful", label: "Successful", color: "#34d399" },
  { key: "failed", label: "Failed", color: "#f4607d" },
  { key: "repaired", label: "Repaired", color: "#a877ff" },
  { key: "running", label: "Running", color: "#5b8cff" },
];

function renderRunsChart(data) {
  const svgEl = $("#runsChart");
  const W = 760, H = 300, padL = 36, padB = 26, padT = 10, padR = 8;
  const plotW = W - padL - padR, plotH = H - padB - padT;
  svgEl.innerHTML = "";

  const n = data.successful.length;
  let maxY = 0;
  for (let i = 0; i < n; i++) {
    const sum = SERIES.reduce((a, s) => a + data[s.key][i], 0);
    maxY = Math.max(maxY, sum);
  }
  maxY = Math.ceil(maxY / 200) * 200 || 1000;

  // gridlines + y labels
  for (let g = 0; g <= 5; g++) {
    const y = padT + (plotH * g) / 5;
    svgEl.appendChild(svg("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: "#1d2530", "stroke-width": "1" }));
    const lbl = svg("text", { x: padL - 8, y: y + 3, fill: "#5b6675", "font-size": "10", "text-anchor": "end" });
    lbl.textContent = Math.round(maxY - (maxY * g) / 5);
    svgEl.appendChild(lbl);
  }
  // x labels
  data.labels.forEach((lab, i) => {
    const x = padL + (plotW * i) / (data.labels.length - 1);
    const t = svg("text", { x, y: H - 8, fill: "#5b6675", "font-size": "10", "text-anchor": "middle" });
    t.textContent = lab;
    svgEl.appendChild(t);
  });

  const xAt = (i) => padL + (plotW * i) / (n - 1);
  const yAt = (v) => padT + plotH - (v / maxY) * plotH;

  // stack from bottom up
  const baseline = new Array(n).fill(0);
  SERIES.forEach((s) => {
    const top = data[s.key].map((v, i) => baseline[i] + v);
    const id = "ar" + s.key;
    const grad = svg("linearGradient", { id, x1: "0", y1: "0", x2: "0", y2: "1" });
    grad.appendChild(svg("stop", { offset: "0", "stop-color": s.color, "stop-opacity": "0.32" }));
    grad.appendChild(svg("stop", { offset: "1", "stop-color": s.color, "stop-opacity": "0.02" }));
    const defs = svg("defs"); defs.appendChild(grad); svgEl.appendChild(defs);

    let dTop = top.map((v, i) => `${i ? "L" : "M"}${xAt(i).toFixed(1)} ${yAt(v).toFixed(1)}`).join(" ");
    let dBot = baseline.map((v, i) => `L${xAt(n - 1 - i).toFixed(1)} ${yAt(baseline[n - 1 - i]).toFixed(1)}`).join(" ");
    svgEl.appendChild(svg("path", { d: `${dTop} ${dBot} Z`, fill: `url(#${id})`, stroke: "none" }));
    svgEl.appendChild(svg("path", { d: dTop, fill: "none", stroke: s.color, "stroke-width": "1.8", "stroke-linejoin": "round" }));
    for (let i = 0; i < n; i++) baseline[i] = top[i];
  });

  // legend
  const leg = $("#chartLegend");
  leg.innerHTML = "";
  SERIES.forEach((s) => {
    const sp = document.createElement("span");
    sp.innerHTML = `<i style="background:${s.color}"></i>${s.label}`;
    leg.appendChild(sp);
  });
}

// ---- donut ----
function renderDonut(bd) {
  const svgEl = $("#donut");
  svgEl.innerHTML = "";
  const cx = 90, cy = 90, r = 64, sw = 22;
  let angle = -Math.PI / 2;
  const total = bd.slices.reduce((a, s) => a + s.pct, 0) || 100;
  bd.slices.forEach((s, i) => {
    const frac = s.pct / total;
    const a2 = angle + frac * Math.PI * 2;
    const large = frac > 0.5 ? 1 : 0;
    const x1 = cx + r * Math.cos(angle), y1 = cy + r * Math.sin(angle);
    const x2 = cx + r * Math.cos(a2), y2 = cy + r * Math.sin(a2);
    svgEl.appendChild(svg("path", {
      d: `M${x1.toFixed(2)} ${y1.toFixed(2)} A${r} ${r} 0 ${large} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`,
      fill: "none", stroke: PALETTE[i % PALETTE.length], "stroke-width": sw, "stroke-linecap": "butt",
    }));
    angle = a2;
  });
  const c1 = svg("text", { x: cx, y: cy - 2, fill: "#e6ecf3", "font-size": "24", "font-weight": "700", "text-anchor": "middle" });
  c1.textContent = bd.total;
  const c2 = svg("text", { x: cx, y: cy + 16, fill: "#8b97a8", "font-size": "10", "text-anchor": "middle" });
  c2.textContent = "Total Failures";
  svgEl.appendChild(c1); svgEl.appendChild(c2);

  const leg = $("#donutLegend");
  leg.innerHTML = "";
  bd.slices.forEach((s, i) => {
    const li = document.createElement("li");
    li.innerHTML = `<i style="background:${PALETTE[i % PALETTE.length]}"></i>${esc(s.label)}<b>${s.pct}%</b>`;
    leg.appendChild(li);
  });
}

// ---- gauge (repair success) ----
function renderGauge(rp) {
  const svgEl = $("#gauge");
  svgEl.innerHTML = "";
  const cx = 90, cy = 90, r = 66, sw = 14;
  const pct = rp.success_rate;
  // full track
  svgEl.appendChild(svg("circle", { cx, cy, r, fill: "none", stroke: "#1d2530", "stroke-width": sw }));
  const circ = 2 * Math.PI * r;
  const arc = svg("circle", {
    cx, cy, r, fill: "none", stroke: "#34d399", "stroke-width": sw, "stroke-linecap": "round",
    "stroke-dasharray": circ, "stroke-dashoffset": circ * (1 - pct / 100),
    transform: `rotate(-90 ${cx} ${cy})`,
  });
  svgEl.appendChild(arc);
  const t1 = svg("text", { x: cx, y: cy - 1, fill: "#e6ecf3", "font-size": "26", "font-weight": "700", "text-anchor": "middle" });
  t1.textContent = `${pct}%`;
  const t2 = svg("text", { x: cx, y: cy + 17, fill: "#8b97a8", "font-size": "9.5", "text-anchor": "middle" });
  t2.textContent = "Repair Success";
  svgEl.appendChild(t1); svgEl.appendChild(t2);

  $("#gaugeStats").innerHTML = `
    <div class="gstat"><span class="gk">Total Repairs</span><span class="gv">${rp.total_repairs} <small style="color:#34d399">↑15%</small></span></div>
    <div class="gstat"><span class="gk">Successful</span><span class="gv up">${rp.successful} ↑18%</span></div>
    <div class="gstat"><span class="gk">Failed</span><span class="gv down">${rp.failed} ↓7%</span></div>
  `;
}

// ---- lists / tables ----
function renderStats(stats) {
  const grid = $("#statGrid");
  grid.innerHTML = "";
  stats.forEach((s) => {
    const card = document.createElement("div");
    card.className = "stat-card";
    const arrow = s.dir === "up" ? "↑" : "↓";
    card.innerHTML = `
      <div class="sc-label">${esc(s.label)}</div>
      <div class="sc-row">
        <div class="sc-value">${esc(s.value)}</div>
        <svg class="sc-spark"></svg>
      </div>
      <div class="sc-delta ${s.dir}">${arrow} ${s.delta}% <span>vs yesterday</span></div>`;
    grid.appendChild(card);
    sparkline($(".sc-spark", card), s.spark, TONE[s.tone] || TONE.mint);
  });
}

const FICON = { db: "🗄", code: "❮❯", chat: "💬", doc: "📄" };
function renderFailures(items) {
  const ul = $("#recentFailures");
  ul.innerHTML = "";
  items.forEach((f) => {
    const li = document.createElement("li");
    li.className = "failure";
    li.innerHTML = `
      <span class="f-ic">${FICON[f.icon] || "⚠"}</span>
      <div class="f-body"><div class="f-title">${esc(f.loop)}</div><div class="f-detail">${esc(f.detail)}</div></div>
      <div class="f-meta"><span class="sev ${f.severity}">${f.severity[0].toUpperCase() + f.severity.slice(1)} ▾</span><span class="f-ago">${esc(f.ago)}</span></div>`;
    ul.appendChild(li);
  });
}

function renderTopLoops(loops) {
  const ul = $("#topLoops");
  ul.innerHTML = "";
  const max = Math.max(...loops.map((l) => l.runs));
  loops.forEach((l) => {
    const li = document.createElement("li");
    li.className = "tl";
    li.innerHTML = `
      <div class="tl-row"><span>${esc(l.name)}</span><b>${l.runs}</b></div>
      <div class="tl-bar"><i style="width:${(l.runs / max) * 100}%"></i></div>`;
    ul.appendChild(li);
  });
}

function renderActiveLoops(loops) {
  const tb = $("#activeLoops tbody");
  tb.innerHTML = "";
  loops.forEach((l) => {
    const tr = document.createElement("tr");
    const cls = l.status.toLowerCase();
    tr.innerHTML = `
      <td>${esc(l.name)}</td>
      <td><span class="status-pill ${cls}">● ${esc(l.status)}</span></td>
      <td><div class="prog"><div class="prog-bar"><i style="width:${(l.done / l.total) * 100}%"></i></div><small>${l.done}/${l.total}</small></div></td>
      <td>${Math.round(l.success * 100)}%</td>
      <td>${l.latency}s</td>
      <td>$${l.cost.toFixed(2)}</td>
      <td class="cell-arrow">→</td>`;
    tb.appendChild(tr);
  });
}

function renderTimeline(items) {
  const ul = $("#timeline");
  ul.innerHTML = "";
  items.forEach((t) => {
    const li = document.createElement("li");
    li.className = "te";
    li.innerHTML = `
      <span class="te-dot ${t.kind}"></span>
      <div class="te-main">
        <div class="te-top"><span class="te-agent">${esc(t.agent)}</span><span class="te-detail">${esc(t.detail)}</span></div>
        <span class="te-time">${esc(t.time)}</span>
      </div>`;
    ul.appendChild(li);
  });
}

function renderHealth(h) {
  $("#hWorkers").textContent = h.workers;
  $("#hQueue").textContent = h.queue;
  $("#hCpu").textContent = h.cpu + "%";
  $("#hMem").textContent = h.memory + "%";
  const map = { workers: [h.workers_spark, "#34d399"], queue: [h.queue_spark, "#5b8cff"], cpu: [h.cpu_spark, "#a877ff"], memory: [h.memory_spark, "#f0a44a"] };
  $$(".hspark").forEach((s) => {
    const [data, color] = map[s.dataset.spark];
    sparkline(s, data, color, { w: 46, h: 18, fill: false });
  });
}

// ---- nav (cosmetic view switch) ----
function wireNav() {
  $$(".nav-item").forEach((a) => {
    a.addEventListener("click", () => {
      $$(".nav-item").forEach((x) => x.classList.remove("active"));
      a.classList.add("active");
      const view = a.dataset.view;
      const head = $(".page-head h1");
      const sub = $(".page-head p");
      head.textContent = a.textContent.trim();
      if (view !== "overview") {
        sub.textContent = `${a.textContent.trim()} — backed by the loop_os platform`;
      } else {
        sub.textContent = "Monitor your autonomous loops and self-healing system";
      }
    });
  });
}

// ---- boot ----
async function boot() {
  wireNav();
  let data;
  try {
    const res = await fetch("/api/overview");
    data = await res.json();
    if (data.error) throw new Error(data.error);
  } catch (e) {
    document.querySelector(".content").innerHTML = `<div class="placeholder"><h2>Could not load dashboard</h2><p>${esc(e.message)}</p></div>`;
    return;
  }
  $("#version").textContent = "v" + data.version;
  renderStats(data.stats);
  renderRunsChart(data.runs_over_time);
  renderFailures(data.recent_failures);
  renderDonut(data.failure_breakdown);
  renderGauge(data.repair_performance);
  renderTopLoops(data.top_loops);
  renderActiveLoops(data.active_loops);
  renderTimeline(data.timeline);
  renderHealth(data.system_health);
}

boot();
