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

// ---- view router ----
let OVERVIEW_HTML = null;       // cached original overview markup
let OVERVIEW_DATA = null;       // cached overview payload

function pageHead(title, subtitle) {
  return `<div class="page-head"><div><h1>${esc(title)}</h1><p>${esc(subtitle)}</p></div>
    <div class="page-actions"><span class="realtime">● Live</span></div></div>`;
}

function severityPill(sev) {
  const s = sev || "low";
  return `<span class="sev ${s}">${s[0].toUpperCase() + s.slice(1)}</span>`;
}

// ---- per-view renderers (return HTML string) ----
const RENDER = {
  loops(d) {
    const nodes = d.definition.nodes
      .map((n) => `<span class="dag-node${n === d.definition.entry ? " entry" : ""}">${esc(n)}</span>`)
      .join('<span class="dag-arr">→</span>');
    const failure = d.definition.failure
      .map((e) => `<code>${esc(e.from)} → ${esc(e.to)}</code>`).join(", ");
    const fleet = d.fleet.map((l) => `<tr class="loop-link" data-loop="${esc(l.name)}"><td>${esc(l.name)} <span class="drill">↗</span></td><td>${l.runs}</td>
      <td>${Math.round(l.success * 100)}%</td><td>${l.latency}s</td><td>$${l.cost.toFixed(2)}</td></tr>`).join("");
    const active = d.active.map((l) => `<tr><td>${esc(l.name)}</td>
      <td><span class="status-pill ${l.status.toLowerCase()}">● ${esc(l.status)}</span></td>
      <td>${l.done}/${l.total}</td><td>${Math.round(l.success * 100)}%</td></tr>`).join("");
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>Loop Definition · ${esc(d.definition.name)} (DAG)</h2></div>
        <div class="dag">${nodes}</div>
        <p class="muted" style="margin-top:12px">failure route: ${failure || "—"}</p></section>
      <section class="row row-2" style="margin-top:14px">
        <div class="panel"><div class="panel-head"><h2>Fleet</h2><span class="muted">click a loop to drill in</span></div>
          <table class="loops-table"><thead><tr><th>Loop</th><th>Runs</th><th>Success</th><th>Latency</th><th>Cost</th></tr></thead><tbody>${fleet}</tbody></table></div>
        <div class="panel"><div class="panel-head"><h2>Active</h2></div>
          <table class="loops-table"><thead><tr><th>Loop</th><th>Status</th><th>Progress</th><th>Success</th></tr></thead><tbody>${active}</tbody></table></div>
      </section>`;
  },

  loopdetail(d) {
    const f = d.fleet;
    const tax = Object.entries(d.taxonomy).sort((a, b) => b[1] - a[1]);
    const max = Math.max(1, ...tax.map(([, n]) => n));
    const bars = tax.length ? tax.map(([cat, n]) => `<div class="tl">
      <div class="tl-row"><span>${esc(cat)}</span><b>${n}</b></div>
      <div class="tl-bar"><i style="width:${(n / max) * 100}%"></i></div></div>`).join("")
      : `<p class="muted">No failures for this loop.</p>`;
    const rows = d.rows.map((r) => `<tr><td>${esc(r.input)}</td>
      <td><span class="chip-cat">${esc(r.category)}</span></td>
      <td>${severityPill(r.severity)}</td>
      <td class="muted">${esc(r.root_cause)}</td>
      <td>${r.ward_id ? `<code>${esc(r.ward_id)}</code>` : "—"}</td>
      <td><span class="status-pill ${r.status === "repaired" ? "running" : "idle"}">${esc(r.status)}</span></td></tr>`).join("");
    return `<div class="page-head"><div><h1>${esc(d.title)} <a class="link" id="backLoops">‹ all loops</a></h1><p>${esc(d.subtitle)}</p></div><div class="page-actions"><span class="realtime">● Live</span></div></div>
      <section class="stat-grid" style="grid-template-columns:repeat(5,1fr)">
        <div class="stat-card"><div class="sc-label">Runs (24h)</div><div class="sc-value">${f.runs}</div></div>
        <div class="stat-card"><div class="sc-label">Success</div><div class="sc-value">${Math.round((f.success || 0) * 100)}%</div></div>
        <div class="stat-card"><div class="sc-label">Avg latency</div><div class="sc-value">${f.latency}s</div></div>
        <div class="stat-card"><div class="sc-label">Cost</div><div class="sc-value">$${(f.cost || 0).toFixed(2)}</div></div>
        <div class="stat-card"><div class="sc-label">Incidents</div><div class="sc-value">${d.incident_count}</div></div>
      </section>
      <section class="row row-2" style="margin-top:14px">
        <div class="panel"><div class="panel-head"><h2>Failure Taxonomy</h2><span class="muted">${d.repaired} repaired · ${d.unresolved} unresolved</span></div><div class="top-loops">${bars}</div></div>
        <div class="panel"><div class="panel-head"><h2>Incidents</h2></div>
          <table class="loops-table"><thead><tr><th>Input</th><th>Category</th><th>Severity</th><th>Root cause</th><th>Ward</th><th>Status</th></tr></thead>
          <tbody>${rows || '<tr><td colspan="6" class="muted">no incidents</td></tr>'}</tbody></table></div>
      </section>`;
  },

  traces(d) {
    const path = d.path.map((p) => `<span class="dag-node${p === d.failed_at ? " fail" : ""}">${esc(p)}</span>`)
      .join('<span class="dag-arr">→</span>');
    const spans = d.spans.map((s) => `<li class="span-row ${s.status}">
      <span class="span-dot"></span>
      <span class="span-name">${esc(s.name)}</span>
      <span class="span-dur">${s.duration_ms.toFixed(2)} ms</span>
      <span class="span-status ${s.status}">${s.status}</span></li>`).join("");
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>Trace ${esc(d.trace_id)}</h2>
        <span class="muted">failed at: ${esc(d.failed_at || "—")}</span></div>
        <div class="dag">${path}</div>
        <ul class="span-list">${spans}</ul></section>`;
  },

  failures(d) {
    const tax = Object.entries(d.taxonomy).sort((a, b) => b[1] - a[1]);
    const max = Math.max(1, ...tax.map(([, n]) => n));
    const bars = tax.length ? tax.map(([cat, n]) => `<div class="tl filter-cat" data-cat="${esc(cat)}">
      <div class="tl-row"><span>${esc(cat)}</span><b>${n}</b></div>
      <div class="tl-bar"><i style="width:${(n / max) * 100}%"></i></div></div>`).join("")
      : `<p class="muted">No failures classified this run.</p>`;
    const rows = d.rows.map((r) => `<tr data-cat="${esc(r.category)}"><td>${esc(r.loop || "—")}</td><td>${esc(r.input)}</td>
      <td><span class="chip-cat">${esc(r.category)}</span></td>
      <td>${severityPill(r.severity)}</td>
      <td class="muted">${esc(r.root_cause)}</td>
      <td><span class="status-pill ${r.status === "repaired" ? "running" : "idle"}">${esc(r.status)}</span></td></tr>`).join("");
    return pageHead(d.title, d.subtitle) + `
      <section class="row row-2">
        <div class="panel"><div class="panel-head"><h2>Failure Taxonomy</h2><span class="muted">${d.rows.length} incidents · click to filter</span></div><div class="top-loops">${bars}</div></div>
        <div class="panel"><div class="panel-head"><h2>Incidents</h2></div>
          <table class="loops-table"><thead><tr><th>Loop</th><th>Input</th><th>Category</th><th>Severity</th><th>Root cause</th><th>Status</th></tr></thead>
          <tbody id="failRows">${rows || '<tr><td colspan="6" class="muted">none</td></tr>'}</tbody></table></div>
      </section>`;
  },

  evaluations(d) {
    const guards = d.guards.map((g) => `<span class="chip ${g.kind}">${esc(g.name)}</span>`).join("");
    const gen = d.generated.length
      ? d.generated.map((g) => `<div class="card-row"><b>${esc(g.name)}</b>
          <span class="chip-cat">${esc(g.category)}</span><p class="muted">${esc(g.rationale)}</p></div>`).join("")
      : `<p class="muted">No generated evaluators yet.</p>`;
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>Guard Suite (${d.guards.length})</h2></div>
        <div class="chips">${guards}</div></section>
      <section class="panel" style="margin-top:14px"><div class="panel-head"><h2>Auto-generated Evaluators</h2></div>${gen}</section>`;
  },

  replay(d) {
    const rows = d.rows.map((r) => `<tr><td><code>${esc(r.trace_id)}</code></td>
      <td>${esc((r.inputs && (r.inputs.task || r.inputs.title)) || JSON.stringify(r.inputs))}</td>
      <td><span class="chip-cat">${esc(r.category || "—")}</span></td>
      <td><span class="status-pill ${r.reproducible ? "running" : "idle"}">${r.reproducible ? "● reproducible" : "not reproducible"}</span></td>
      <td class="muted">${esc(r.fault)}</td>
      <td><button class="mini-btn" data-replay="${esc(r.trace_id)}">Replay ↺</button></td></tr>`).join("");
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>Captured Failures</h2><span class="muted">${d.rows.length} traces</span></div>
        <table class="loops-table"><thead><tr><th>Trace</th><th>Input</th><th>Category</th><th>Reproducible</th><th>Fault</th><th></th></tr></thead>
        <tbody>${rows || '<tr><td colspan="6" class="muted">none</td></tr>'}</tbody></table></section>`;
  },

  repair(d) {
    const pipe = d.stages.map((s, i) => `<span class="stage">${i + 1}. ${esc(s)}</span>`)
      .join('<span class="dag-arr">→</span>');
    const rows = d.rows.map((r) => `<tr><td>${esc(r.loop || "—")}</td><td>${esc(r.input)}</td>
      <td><span class="chip-cat">${esc(r.category || "—")}</span></td>
      <td class="muted">${esc(r.root_cause)}</td>
      <td>${r.ward_id ? `<code>${esc(r.ward_id)}</code>` : "—"}</td>
      <td><span class="status-pill ${r.status === "repaired" ? "running" : "idle"}">${esc(r.status)}</span></td></tr>`).join("");
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>Repair Pipeline</h2>
        <span class="muted">repair rate ${Math.round(d.summary.repair_rate * 100)}% · ${d.summary.repaired} repaired · ${d.summary.unresolved} unresolved</span></div>
        <div class="dag">${pipe}</div></section>
      <section class="panel" style="margin-top:14px"><div class="panel-head"><h2>Incidents</h2></div>
        <table class="loops-table"><thead><tr><th>Loop</th><th>Input</th><th>Category</th><th>Root cause</th><th>Ward</th><th>Status</th></tr></thead>
        <tbody>${rows || '<tr><td colspan="6" class="muted">none</td></tr>'}</tbody></table></section>`;
  },

  regression(d) {
    const cards = d.rows.length ? d.rows.map((r) => `<div class="ward-card">
      <div class="wid">ward ${esc(r.case_id)}</div>
      <div class="win">${esc(r.input)}</div>
      <div class="wl"><b>root cause:</b> ${esc(r.root_cause)}</div>
      <div class="wl"><b>fix:</b> ${esc(r.fix)}</div>
      <div class="wl"><b>expects:</b> <code>${esc(JSON.stringify(r.expectation))}</code></div></div>`).join("")
      : `<p class="muted">No wards yet.</p>`;
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>Regression Wards (${d.rows.length})</h2>
        <span class="export-bar">
          <a class="mini-btn" href="/api/export/pytest" download>⬇ pytest</a>
          <a class="mini-btn" href="/api/export/csv" download>⬇ CSV</a>
          <a class="mini-btn" href="/api/export/cypher" download>⬇ Cypher</a>
        </span></div><div class="ward-grid">${cards}</div></section>`;
  },

  kg(d) {
    const cypher = d.cypher.slice(0, 12).map((c) => esc(c)).join("\n");
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>Graph (${d.nodes.length} nodes · ${d.edges.length} edges)</h2>
        <a class="mini-btn" href="/api/export/cypher" download>⬇ Cypher</a></div>
        <svg id="kgCanvas" class="kg-canvas" viewBox="0 0 760 420"></svg>
        <p class="muted" style="margin-top:8px">Failure → RootCause → Patch → RegressionTest · drag to explore</p></section>
      <section class="panel" style="margin-top:14px"><div class="panel-head"><h2>Cypher (Neo4j-ready)</h2></div>
        <pre class="code">${cypher || "// no statements"}</pre></section>`;
  },

  alerts(d) {
    const sev = d.by_severity || {};
    const chips = `<span class="ds-stat bad">${sev.high || 0} high</span>
      <span class="ds-stat warn">${sev.medium || 0} medium</span>
      <span class="ds-stat ok">${sev.low || 0} low</span>`;
    const rows = d.alerts.length ? d.alerts.map((a) => `<div class="alert-row sev-${a.severity}">
      <span class="alert-kind">${esc(a.kind)}</span>
      <span class="alert-msg">${esc(a.message)}</span>
      <span class="sev ${a.severity}">${a.severity}</span></div>`).join("")
      : `<p class="muted">No alerts — all within budget and thresholds.</p>`;
    const o = d.observatory || {};
    return pageHead(d.title, d.subtitle) + `
      <section class="stat-grid" style="grid-template-columns:repeat(4,1fr)">
        <div class="stat-card"><div class="sc-label">Alerts</div><div class="sc-value">${d.count}</div></div>
        <div class="stat-card"><div class="sc-label">Fault rate</div><div class="sc-value">${Math.round((o.fault_rate || 0) * 100)}%</div></div>
        <div class="stat-card"><div class="sc-label">Est. cost</div><div class="sc-value">$${(o.total_cost_usd || 0).toFixed(4)}</div></div>
        <div class="stat-card"><div class="sc-label">Tokens</div><div class="sc-value">${o.total_tokens || 0}</div></div>
      </section>
      <section class="panel" style="margin-top:14px"><div class="panel-head"><h2>Active Alerts</h2><span>${chips}</span></div>
        <div class="alert-list">${rows}</div></section>`;
  },

  loopbuilder(d) {
    const def = d.definition;
    const nodes = def.nodes.map((n) => `<span class="dag-node${n === def.entry ? " entry" : ""}" data-node="${esc(n)}">${esc(n)}</span>`)
      .join('<span class="dag-arr">→</span>');
    const palette = d.palette.map((p) => `<span class="palette-chip" data-add="${esc(p)}">+ ${esc(p)}</span>`).join("");
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>Loop · ${esc(def.name)}</h2>
        <button class="mini-btn" id="runLoopBtn">▶ Run loop</button></div>
        <div class="dag" id="loopDag">${nodes}</div>
        <p class="muted" style="margin-top:10px">failure route: ${def.failure.map((e) => `<code>${esc(e.from)} → ${esc(e.to)}</code>`).join(", ") || "—"}</p>
        <div class="palette">${palette}</div>
        <div id="loopResult" class="loop-result"></div></section>`;
  },

  kg_OLD_REMOVED(d) { return ""; },

  prompt(d) {
    const max = Math.max(...d.scores.map((s) => s.pass_rate), 1);
    const bars = d.scores.map((s) => `<div class="tl">
      <div class="tl-row"><span>${esc(s.label)}${s.label === d.winner ? ' <span class="chip ward">winner</span>' : ""}</span><b>${Math.round(s.pass_rate * 100)}%</b></div>
      <div class="tl-bar"><i style="width:${(s.pass_rate / max) * 100}%"></i></div></div>`).join("");
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>A/B Result · winner: ${esc(d.winner)}</h2></div>
        <div class="top-loops">${bars}</div></section>`;
  },

  agents(d) {
    const card = (a) => `<div class="agent-card"><span class="agent-dot ${a.status}"></span>
      <b>${esc(a.name)}</b><span class="status-pill ${a.status === "active" ? "running" : "idle"}">${esc(a.status)}</span>
      <p class="muted">${esc(a.role)}</p></div>`;
    return pageHead(d.title, d.subtitle) + `
      <section class="panel"><div class="panel-head"><h2>Loop Agents</h2></div>
        <div class="agent-grid">${d.loop_agents.map(card).join("")}</div></section>
      <section class="panel" style="margin-top:14px"><div class="panel-head"><h2>Repair Agents</h2></div>
        <div class="agent-grid">${d.repair_agents.map(card).join("")}</div></section>`;
  },

  datasets(d) {
    const cards = d.streams.map((s) => `<div class="panel"><div class="panel-head"><h2>${esc(s.name)}</h2>
      <span class="muted">${s.size} items</span></div>
      <div class="ds-stats"><span class="ds-stat ok">${s.cleared} cleared</span>
        <span class="ds-stat warn">${s.repaired} repaired</span>
        <span class="ds-stat bad">${s.unresolved} unresolved</span></div>
      <div class="chips" style="margin-top:12px">${s.items.map((i) => `<span class="chip baseline">${esc(i || "·")}</span>`).join("")}</div></div>`).join("");
    return pageHead(d.title, d.subtitle) + cards;
  },

  settings(d) {
    const cfg = Object.entries(d.config).map(([k, v]) => `<div class="set-row"><span>${esc(k)}</span>
      <span class="toggle ${v ? "on" : "off"}">${v ? "ON" : "OFF"}</span></div>`).join("");
    const ver = Object.entries(d.versions).map(([k, v]) => `<div class="set-row"><span>${esc(k)}</span><code>v${esc(v)}</code></div>`).join("");
    return pageHead(d.title, d.subtitle) + `
      <section class="row row-2">
        <div class="panel"><div class="panel-head"><h2>Agent Config</h2></div>${cfg}</div>
        <div class="panel"><div class="panel-head"><h2>Versions</h2></div>${ver}</div>
      </section>`;
  },
};

async function showView(view) {
  $$(".nav-item").forEach((x) => x.classList.toggle("active", x.dataset.view === view));
  const content = $(".content");

  if (view === "overview") {
    content.innerHTML = OVERVIEW_HTML;
    renderOverview(OVERVIEW_DATA);
    return;
  }

  content.innerHTML = `<div class="placeholder"><h2>Loading…</h2></div>`;
  try {
    const res = await fetch(`/api/view/${view}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    const r = RENDER[view];
    content.innerHTML = r ? r(data) : `<div class="placeholder"><h2>${esc(data.title || view)}</h2><p>${esc(data.subtitle || "")}</p></div>`;
    wireViewActions();
    if (view === "kg") renderKgGraph(data);
    if (view === "loopbuilder") wireLoopBuilder(data);
  } catch (e) {
    content.innerHTML = `<div class="placeholder"><h2>Could not load ${esc(view)}</h2><p>${esc(e.message)}</p></div>`;
  }
}

function wireNav() {
  $$(".nav-item").forEach((a) => {
    a.addEventListener("click", (e) => { e.preventDefault(); showView(a.dataset.view); });
  });
}

// per-loop drill-down
async function showLoop(name) {
  $$(".nav-item").forEach((x) => x.classList.remove("active"));
  const content = $(".content");
  content.innerHTML = `<div class="placeholder"><h2>Loading…</h2></div>`;
  try {
    const res = await fetch(`/api/loop/${encodeURIComponent(name)}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    content.innerHTML = RENDER.loopdetail(data);
    const back = $("#backLoops");
    if (back) back.addEventListener("click", () => showView("loops"));
  } catch (e) {
    content.innerHTML = `<div class="placeholder"><h2>Could not load loop</h2><p>${esc(e.message)}</p></div>`;
  }
}

// in-view buttons (e.g. replay) + cross-view links
function wireViewActions() {
  // Replay Center: real server-side replay with before/after.
  $$("[data-replay]").forEach((b) => b.addEventListener("click", async () => {
    const id = b.dataset.replay;
    b.textContent = "Replaying…";
    b.disabled = true;
    try {
      const res = await fetch(`/api/replay/${id}`);
      const r = await res.json();
      if (r.error) throw new Error(r.error);
      b.textContent = r.fixed ? "Fixed ✓" : (r.reproduced ? "Reproduced" : "Clean");
      b.classList.add("done");
      const row = b.closest("tr");
      if (row) {
        const cell = document.createElement("div");
        cell.className = "replay-detail";
        cell.innerHTML = `before: <code>${esc(r.before.fault || "ok")}</code> → after: <code>${esc(JSON.stringify(r.after.result))}</code>`;
        b.appendChild(cell);
      }
    } catch (e) {
      b.textContent = "Error";
      toast(e.message);
    }
  }));
  // Failures: click a taxonomy bar to filter the incident table.
  let activeCat = null;
  $$(".filter-cat").forEach((bar) => bar.addEventListener("click", () => {
    const cat = bar.dataset.cat;
    activeCat = activeCat === cat ? null : cat;
    $$(".filter-cat").forEach((b) => b.classList.toggle("sel", b.dataset.cat === activeCat));
    $$("#failRows tr").forEach((tr) => {
      tr.style.display = !activeCat || tr.dataset.cat === activeCat ? "" : "none";
    });
  }));
  // Loops: click a fleet row to drill into that loop.
  $$(".loop-link").forEach((tr) => tr.addEventListener("click", () => showLoop(tr.dataset.loop)));
}

// ---- interactive knowledge graph (force-directed) ----
function renderKgGraph(data) {
  const svg = $("#kgCanvas");
  if (!svg) return;
  const W = 760, H = 420;
  const COLORS = { Failure: "#f4607d", RootCause: "#f0a44a", Patch: "#5b8cff", RegressionTest: "#34d399" };
  // limit for legibility
  const nodes = data.nodes.slice(0, 40).map((n, i) => ({
    id: n.label + ":" + n.key, label: n.label,
    x: W / 2 + Math.cos(i) * 120 + (Math.random() - 0.5) * 80,
    y: H / 2 + Math.sin(i) * 90 + (Math.random() - 0.5) * 80,
    vx: 0, vy: 0,
  }));
  const idx = new Map(nodes.map((n, i) => [n.id, i]));
  const links = data.edges.filter((e) => idx.has(e.src) && idx.has(e.dst))
    .map((e) => ({ s: idx.get(e.src), t: idx.get(e.dst), rel: e.rel }));

  // simple force simulation
  for (let iter = 0; iter < 120; iter++) {
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        let dx = nodes[i].x - nodes[j].x, dy = nodes[i].y - nodes[j].y;
        let d2 = dx * dx + dy * dy + 0.01;
        let f = 900 / d2;
        let d = Math.sqrt(d2);
        nodes[i].vx += (dx / d) * f; nodes[i].vy += (dy / d) * f;
        nodes[j].vx -= (dx / d) * f; nodes[j].vy -= (dy / d) * f;
      }
    }
    links.forEach((l) => {
      let a = nodes[l.s], b = nodes[l.t];
      let dx = b.x - a.x, dy = b.y - a.y, d = Math.sqrt(dx * dx + dy * dy) + 0.01;
      let f = (d - 70) * 0.02;
      a.vx += (dx / d) * f; a.vy += (dy / d) * f;
      b.vx -= (dx / d) * f; b.vy -= (dy / d) * f;
    });
    nodes.forEach((n) => {
      n.x += Math.max(-6, Math.min(6, n.vx)); n.y += Math.max(-6, Math.min(6, n.vy));
      n.vx *= 0.85; n.vy *= 0.85;
      n.x = Math.max(20, Math.min(W - 20, n.x)); n.y = Math.max(20, Math.min(H - 20, n.y));
    });
  }

  let html = "";
  links.forEach((l) => {
    const a = nodes[l.s], b = nodes[l.t];
    html += `<line x1="${a.x.toFixed(1)}" y1="${a.y.toFixed(1)}" x2="${b.x.toFixed(1)}" y2="${b.y.toFixed(1)}" stroke="#2a3340" stroke-width="1"/>`;
  });
  nodes.forEach((n) => {
    const c = COLORS[n.label] || "#888";
    html += `<circle cx="${n.x.toFixed(1)}" cy="${n.y.toFixed(1)}" r="6" fill="${c}"><title>${esc(n.id)}</title></circle>`;
  });
  // legend
  let lx = 14;
  Object.entries(COLORS).forEach(([label, c]) => {
    html += `<circle cx="${lx}" cy="14" r="5" fill="${c}"/><text x="${lx + 10}" y="18" fill="#8b97a8" font-size="11">${label}</text>`;
    lx += 30 + label.length * 7;
  });
  svg.innerHTML = html;
}

// ---- loop builder ----
function wireLoopBuilder(data) {
  const def = data.definition;
  let nodes = [...def.nodes];
  const dag = $("#loopDag");

  $$(".palette-chip").forEach((chip) => chip.addEventListener("click", () => {
    const n = chip.dataset.add + (nodes.includes(chip.dataset.add) ? "_" + nodes.length : "");
    nodes.push(n);
    redraw();
  }));

  function redraw() {
    dag.innerHTML = nodes.map((n, i) =>
      `<span class="dag-node${i === 0 ? " entry" : ""}">${esc(n)}</span>`
    ).join('<span class="dag-arr">→</span>');
  }

  const runBtn = $("#runLoopBtn");
  if (runBtn) runBtn.addEventListener("click", async () => {
    const edges = [];
    for (let i = 0; i < nodes.length - 1; i++) edges.push({ from: nodes[i], to: nodes[i + 1] });
    const spec = {
      name: def.name, nodes,
      edges,
      failure: [{ from: nodes[nodes.length - 1], to: "repair" }],
      fail_node: nodes[nodes.length - 1],
    };
    runBtn.textContent = "Running…";
    try {
      const res = await fetch("/api/loopbuilder/run", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(spec),
      });
      const r = await res.json();
      if (r.error) throw new Error(r.error);
      $("#loopResult").innerHTML = `<div class="loop-out">
        <b>path:</b> ${r.path.map(esc).join(" → ")}<br/>
        <b>failed at:</b> ${esc(r.failed_at || "—")} · <b>route:</b> ${esc(r.failure_route || "—")}
        <div class="spans-inline">${r.spans.map((s) => `<span class="step">${esc(s.name)} · ${s.duration_ms.toFixed(2)}ms</span>`).join("")}</div></div>`;
    } catch (e) {
      toast(e.message);
    } finally {
      runBtn.textContent = "▶ Run loop";
    }
  });
}

// "View all" / "Go to ..." links on the overview jump to the right view.
function wireOverviewLinks() {
  const map = [
    ["Recent Failures", "failures"], ["View all failures", "failures"],
    ["Go to Repair Center", "repair"], ["View all loops", "loops"],
    ["View full trace", "traces"], ["View all", "loops"],
  ];
  $$(".content .link").forEach((link) => {
    const txt = link.textContent.trim();
    const hit = map.find(([label]) => txt.startsWith(label));
    if (hit) link.addEventListener("click", () => showView(hit[1]));
  });
  // panel headers: clicking the Recent Failures / Active Loops titles too
  $$(".content .panel-head h2").forEach((h) => {
    const t = h.textContent.trim();
    const target = t.includes("Failure") ? "failures" : t.includes("Repair") ? "repair"
      : t.includes("Loops") ? "loops" : t.includes("Timeline") ? "traces" : null;
    if (target) { h.style.cursor = "pointer"; h.addEventListener("click", () => showView(target)); }
  });
}

// ---- overview rendering ----
function renderOverview(data) {
  $("#version") && ($("#version").textContent = "v" + data.version);
  renderStats(data.stats);
  renderRunsChart(data.runs_over_time);
  renderFailures(data.recent_failures);
  renderDonut(data.failure_breakdown);
  renderGauge(data.repair_performance);
  renderTopLoops(data.top_loops);
  renderActiveLoops(data.active_loops);
  renderTimeline(data.timeline);
  renderHealth(data.system_health);
  wireOverviewLinks();
}

// ---- boot ----
async function boot() {
  OVERVIEW_HTML = $(".content").innerHTML; // capture template before first render
  wireNav();
  wireSearch();
  try {
    const res = await fetch("/api/overview");
    OVERVIEW_DATA = await res.json();
    if (OVERVIEW_DATA.error) throw new Error(OVERVIEW_DATA.error);
  } catch (e) {
    $(".content").innerHTML = `<div class="placeholder"><h2>Could not load dashboard</h2><p>${esc(e.message)}</p></div>`;
    return;
  }
  $("#version").textContent = "v" + OVERVIEW_DATA.version;
  renderHealth(OVERVIEW_DATA.system_health);
  renderOverview(OVERVIEW_DATA);
  wireExtras();
}

// search now queries the backend (incidents/wards/traces) on Enter.
function wireSearch() {
  const input = $(".search input");
  if (!input) return;
  input.addEventListener("input", () => {
    const q = input.value.trim().toLowerCase();
    $$(".nav-item").forEach((a) => {
      const match = a.textContent.toLowerCase().includes(q);
      a.style.display = match || !q ? "" : "none";
    });
  });
  input.addEventListener("keydown", async (e) => {
    if (e.key !== "Enter") return;
    const q = input.value.trim();
    if (!q) return;
    // First try a global content search; fall back to nav navigation.
    try {
      const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
      const data = await res.json();
      if (data.total > 0) { renderSearchResults(data); return; }
    } catch {}
    const first = $$(".nav-item").find((a) => a.style.display !== "none");
    if (first) showView(first.dataset.view);
  });
}

function renderSearchResults(data) {
  $$(".nav-item").forEach((x) => x.classList.remove("active"));
  const r = data.results;
  const sect = (title, count, rows) => count
    ? `<div class="panel" style="margin-top:14px"><div class="panel-head"><h2>${title} (${count})</h2></div>${rows}</div>` : "";
  const inc = r.incidents.map((i) => `<div class="card-row"><b>${esc(i.input)}</b> <span class="chip-cat">${esc(i.category || "—")}</span> <span class="muted">${esc(i.loop || "")} · ${esc(i.status)}</span></div>`).join("");
  const wards = r.wards.map((w) => `<div class="card-row"><code>${esc(w.case_id)}</code> ${esc(w.input || "")} <span class="muted">${esc(w.root_cause || "")}</span></div>`).join("");
  const traces = r.traces.map((t) => `<div class="card-row"><code>${esc(t.trace_id)}</code> ${esc(t.input || "")} <span class="chip-cat">${esc(t.category || "—")}</span></div>`).join("");
  $(".content").innerHTML = pageHead(`Search: "${data.query}"`, `${data.total} matches across incidents, wards, and traces`) +
    (sect("Incidents", r.incidents.length, inc) + sect("Wards", r.wards.length, wards) + sect("Traces", r.traces.length, traces) || `<div class="placeholder"><h2>No matches</h2></div>`);
}

// Go-Live (SSE), range selector, theme toggle.
let _liveSource = null;
function wireExtras() {
  const liveBtn = $("#liveBtn");
  if (liveBtn) liveBtn.addEventListener("click", () => {
    if (_liveSource) { _liveSource.close(); _liveSource = null; liveBtn.textContent = "● Go Live"; liveBtn.classList.remove("on"); return; }
    showView("overview");
    liveBtn.textContent = "■ Stop"; liveBtn.classList.add("on");
    const es = new EventSource("/api/stream");
    _liveSource = es;
    es.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.type === "incident") {
        $("#statTotal") && ($("#statTotal").textContent = m.i);
        flashTimeline(m);
      } else if (m.type === "done") {
        es.close(); _liveSource = null; liveBtn.textContent = "● Go Live"; liveBtn.classList.remove("on");
        toast(`Live run done: ${m.repaired} repaired, ${m.unresolved} unresolved`);
      }
    };
    es.onerror = () => { es.close(); _liveSource = null; liveBtn.textContent = "● Go Live"; liveBtn.classList.remove("on"); };
  });

  const range = $("#rangeSel");
  if (range) range.addEventListener("click", () => {
    const opts = ["1h", "24h", "7d", "30d"];
    const cur = range.dataset.range || "24h";
    const next = opts[(opts.indexOf(cur) + 1) % opts.length];
    range.dataset.range = next;
    const label = { "1h": "Last hour", "24h": "Last 24h", "7d": "Last 7 days", "30d": "Last 30 days" }[next];
    range.textContent = label + " ▾";
    toast(`Range: ${label}`);
  });

  const theme = $("#themeToggle");
  if (theme) {
    const saved = localStorage.getItem("loopos-theme");
    if (saved === "light") document.body.classList.add("light");
    theme.addEventListener("click", () => {
      document.body.classList.toggle("light");
      const t = document.body.classList.contains("light") ? "light" : "dark";
      localStorage.setItem("loopos-theme", t);
      theme.textContent = t === "light" ? "☀" : "☾";
    });
  }
}

function flashTimeline(m) {
  const tl = $("#timeline");
  if (!tl) return;
  const li = document.createElement("li");
  li.className = "te";
  const kind = m.status === "repaired" ? "repair" : m.status === "unresolved" ? "error" : "ok";
  li.innerHTML = `<span class="te-dot ${kind}"></span><div class="te-main">
    <div class="te-top"><span class="te-agent">${esc(m.input)}</span><span class="te-detail">${esc(m.status)}${m.ward_id ? " · " + esc(m.ward_id) : ""}</span></div>
    <span class="te-time">${esc(m.loop || "")}</span></div>`;
  tl.insertBefore(li, tl.firstChild);
  while (tl.children.length > 8) tl.removeChild(tl.lastChild);
}

boot();

