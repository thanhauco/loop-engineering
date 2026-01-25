// Keystone Studio — drives the real engine over the wire.
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));

const el = {
  stream: $("#streamInput"),
  runBtn: $("#runBtn"),
  resetBtn: $("#resetBtn"),
  spinner: $("#runBtn .spinner"),
  label: $("#runBtn .btn-label"),
  ringStage: $("#ringStage"),
  ringArc: $("#ringArc"),
  ringNodes: $("#ringNodes"),
  ringStatus: $("#ringStatus"),
  runList: $("#runList"),
  runsEmpty: $("#runsEmpty"),
  guardList: $("#guardList"),
  wardList: $("#wardList"),
  guardCount: $("#guardCount"),
  wardCount: $("#wardCount"),
  sTotal: $("#sTotal"),
  sCleared: $("#sCleared"),
  sMended: $("#sMended"),
  sUnresolved: $("#sUnresolved"),
};

const STAGES = ["run", "guard", "fault", "mend", "replay", "ward"];

// --- ring layout ----------------------------------------------------
function placeRingNodes() {
  const items = $$("#ringNodes li");
  const radius = 50; // percent of half-size, positioned via % offsets
  items.forEach((li, i) => {
    const angle = (-90 + (360 / items.length) * i) * (Math.PI / 180);
    const x = 50 + radius * Math.cos(angle);
    const y = 50 + radius * Math.sin(angle);
    li.style.left = `${x}%`;
    li.style.top = `${y}%`;
  });
}

function resetRing() {
  el.ringStage.classList.remove("spin");
  $$("#ringNodes li").forEach((li) => li.classList.remove("lit"));
  el.ringStatus.textContent = "idle";
  el.ringStatus.className = "ring-core-label";
}

async function animateRing() {
  resetRing();
  el.ringStatus.textContent = "running";
  el.ringStatus.className = "ring-core-label busy";
  // force reflow so the arc transition restarts
  void el.ringArc.getBoundingClientRect();
  el.ringStage.classList.add("spin");
  for (let i = 0; i < STAGES.length; i++) {
    const li = el.ringNodes.querySelector(`[data-stage="${STAGES[i]}"]`);
    if (li) li.classList.add("lit");
    await wait(150);
  }
  el.ringStatus.textContent = "closed";
  el.ringStatus.className = "ring-core-label done";
}

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// --- helpers --------------------------------------------------------
function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}
function fmt(v) {
  if (v === null || v === undefined) return "∅";
  return typeof v === "object" ? JSON.stringify(v) : String(v);
}
function toast(msg) {
  let t = $(".toast");
  if (!t) { t = document.createElement("div"); t.className = "toast"; document.body.appendChild(t); }
  t.textContent = msg;
  requestAnimationFrame(() => t.classList.add("show"));
  setTimeout(() => t.classList.remove("show"), 3200);
}
function parseStream() {
  const lines = el.stream.value.split("\n").map((l) => l.trim()).filter(Boolean);
  const out = [];
  for (const line of lines) {
    let obj;
    try { obj = JSON.parse(line); } catch { throw new Error(`Not valid JSON: ${line}`); }
    if (!obj || typeof obj !== "object" || Array.isArray(obj)) throw new Error(`Not an object: ${line}`);
    out.push(obj);
  }
  return out;
}

// --- render ---------------------------------------------------------
function stepEl(s) {
  const d = document.createElement("div");
  d.className = "step" + (s.faulted ? " bad" : "");
  const val = s.faulted ? s.fault : fmt(s.output);
  d.innerHTML = `<span class="d"></span>${esc(s.name)}<span class="arr">→</span><span class="v">${esc(val)}</span>`;
  return d;
}

function mrow(key, val, mono = false) {
  return `<div class="mrow"><span class="mkey">${key}</span><span class="mval ${mono ? "mono" : ""}">${esc(val ?? "—")}</span></div>`;
}

function renderRun(r, i) {
  const card = document.createElement("li");
  card.className = `run s-${r.status}`;
  card.style.animationDelay = `${i * 55}ms`;

  const title = r.run.inputs.title ?? JSON.stringify(r.run.inputs);
  const head = document.createElement("div");
  head.className = "run-head";
  head.innerHTML =
    `<span class="run-i">#${i + 1}</span>` +
    `<span class="run-title">${esc(title)}</span>` +
    `<span class="badge ${r.status}">${r.status}</span>` +
    `<span class="chev">›</span>`;
  card.appendChild(head);

  const body = document.createElement("div");
  body.className = "run-body";
  const wrap = document.createElement("div");
  const detail = document.createElement("div");
  detail.className = "run-detail";

  const steps = document.createElement("div");
  steps.className = "steps";
  r.run.steps.forEach((s) => steps.appendChild(stepEl(s)));
  detail.appendChild(steps);

  if (r.mend) {
    const box = document.createElement("div");
    box.className = "mendbox" + (r.mend.mended ? "" : " unresolved");
    box.innerHTML =
      mrow("root cause", r.mend.root_cause) +
      mrow("mend", r.mend.mend_summary) +
      (r.mend.replay ? mrow("replay", fmt(r.mend.replay.result), true) : "");
    const tag = document.createElement("span");
    if (r.mend.mended && r.mend.case_id) {
      tag.className = "mtag";
      tag.textContent = `✓ warded as ${r.mend.case_id}`;
    } else {
      tag.className = "mtag bad";
      tag.textContent = `✗ unresolved — ${r.mend.notes}`;
    }
    box.appendChild(tag);
    detail.appendChild(box);
  }

  wrap.appendChild(detail);
  body.appendChild(wrap);
  card.appendChild(body);

  head.addEventListener("click", () => card.classList.toggle("open"));
  if (r.status !== "clear") card.classList.add("open");
  return card;
}

function renderGuards(guards) {
  el.guardList.innerHTML = "";
  guards.forEach((name, i) => {
    const li = document.createElement("li");
    const isWard = name.startsWith("ward:");
    li.className = "chip " + (isWard ? "ward" : "base");
    li.style.animationDelay = `${i * 50}ms`;
    li.innerHTML = `<span class="cd"></span>${esc(name)}`;
    el.guardList.appendChild(li);
  });
  el.guardCount.textContent = guards.length;
}

function renderWards(wards) {
  el.wardList.innerHTML = "";
  wards.forEach((w, i) => {
    const li = document.createElement("li");
    li.className = "wardc";
    li.style.animationDelay = `${i * 55}ms`;
    const inp = w.inputs.title ?? JSON.stringify(w.inputs);
    li.innerHTML =
      `<div class="wid">ward ${esc(w.case_id)}</div>` +
      `<div class="win">${esc(inp)}</div>` +
      `<div class="wl"><b>root cause:</b> ${esc(w.root_cause)}</div>` +
      `<div class="wl"><b>mend:</b> ${esc(w.mend_summary)}</div>` +
      `<div class="wl"><b>expects:</b> ${esc(JSON.stringify(w.expectation))}</div>`;
    el.wardList.appendChild(li);
  });
  el.wardCount.textContent = wards.length;
}

function render(data) {
  el.sTotal.textContent = data.summary.total;
  el.sCleared.textContent = data.summary.cleared;
  el.sMended.textContent = data.summary.mended;
  el.sUnresolved.textContent = data.summary.unresolved;

  el.runList.innerHTML = "";
  el.runsEmpty.style.display = data.runs.length ? "none" : "block";
  data.runs.forEach((r, i) => el.runList.appendChild(renderRun(r, i)));

  renderGuards(data.guards);
  renderWards(data.wards);
}

// --- run ------------------------------------------------------------
async function run() {
  let stream;
  try { stream = parseStream(); } catch (e) { toast(e.message); return; }
  if (!stream.length) { toast("Add at least one input line."); return; }

  el.runBtn.disabled = true;
  el.spinner.hidden = false;
  el.label.textContent = "Running…";
  const anim = animateRing();

  try {
    const res = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stream }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    await anim;
    render(data);
    switchTab("runs");
  } catch (e) {
    toast(`Run failed: ${e.message}`);
    resetRing();
  } finally {
    el.runBtn.disabled = false;
    el.spinner.hidden = true;
    el.label.textContent = "Run unattended";
  }
}

// --- tabs -----------------------------------------------------------
function switchTab(name) {
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  $$(".pane").forEach((p) => p.classList.toggle("active", p.id === `pane-${name}`));
}

// --- defaults -------------------------------------------------------
async function loadDefaults() {
  try {
    const res = await fetch("/api/defaults");
    const data = await res.json();
    el.stream.value = data.stream.map((o) => JSON.stringify(o)).join("\n");
  } catch {
    el.stream.value = '{"title": "Hello World"}\n{"title": "Café Mornings"}';
  }
}

// --- wire -----------------------------------------------------------
placeRingNodes();
el.runBtn.addEventListener("click", run);
el.resetBtn.addEventListener("click", loadDefaults);
$$(".tab").forEach((t) => t.addEventListener("click", () => switchTab(t.dataset.tab)));
el.stream.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") run();
});
window.addEventListener("resize", placeRingNodes);
loadDefaults();
