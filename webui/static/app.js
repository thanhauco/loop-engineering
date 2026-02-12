// loop-engineering dashboard — drives the real harness over the wire.
"use strict";

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const els = {
  stream: $("#streamInput"),
  runBtn: $("#runBtn"),
  resetBtn: $("#resetBtn"),
  spinner: $("#runBtn .spinner"),
  btnLabel: $("#runBtn .btn-label"),
  loopFlow: $("#loopFlow"),
  runList: $("#runList"),
  runsEmpty: $("#runsEmpty"),
  suiteList: $("#suiteList"),
  caseList: $("#caseList"),
  suiteCount: $("#suiteCount"),
  casesCount: $("#casesCount"),
  statTotal: $("#statTotal"),
  statPass: $("#statPass"),
  statRepaired: $("#statRepaired"),
  statUnresolved: $("#statUnresolved"),
};

const LOOP_STAGES = ["run", "check", "cause", "fix", "rerun", "lock"];

// --- helpers ---------------------------------------------------------
function fmt(value) {
  if (value === null || value === undefined) return "∅";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

function toast(message) {
  let t = $(".toast");
  if (!t) {
    t = document.createElement("div");
    t.className = "toast";
    document.body.appendChild(t);
  }
  t.textContent = message;
  requestAnimationFrame(() => t.classList.add("show"));
  setTimeout(() => t.classList.remove("show"), 3200);
}

function parseStream() {
  const lines = els.stream.value.split("\n").map((l) => l.trim()).filter(Boolean);
  const stream = [];
  for (const line of lines) {
    try {
      const obj = JSON.parse(line);
      if (obj && typeof obj === "object" && !Array.isArray(obj)) stream.push(obj);
      else throw new Error("not an object");
    } catch {
      throw new Error(`Not valid JSON on a line: ${line}`);
    }
  }
  return stream;
}

// --- loop diagram animation -----------------------------------------
function resetLoop() {
  $$("#loopFlow li").forEach((li) => li.classList.remove("active", "done"));
}

async function animateLoop(stages, perStage = 130) {
  resetLoop();
  for (const stage of stages) {
    const li = els.loopFlow.querySelector(`[data-stage="${stage}"]`);
    if (!li) continue;
    li.classList.add("active");
    await new Promise((r) => setTimeout(r, perStage));
    li.classList.remove("active");
    li.classList.add("done");
  }
}

// --- rendering -------------------------------------------------------
function stepEl(step) {
  const li = document.createElement("div");
  li.className = "step" + (step.failed ? " failed" : "");
  const out = step.failed ? step.error : fmt(step.output);
  li.innerHTML =
    `<span class="s-dot"></span><span class="s-name">${step.name}</span>` +
    `<span class="s-arrow">→</span><span class="s-val">${escapeHtml(String(out))}</span>`;
  return li;
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
  );
}

function renderRun(run, index) {
  const card = document.createElement("li");
  card.className = `run-card status-${run.status}`;
  card.style.animationDelay = `${index * 55}ms`;

  const inputText = run.trace.inputs.text ?? JSON.stringify(run.trace.inputs);
  const pillText = run.status === "pass" ? "pass" : run.status;

  const head = document.createElement("div");
  head.className = "run-head";
  head.innerHTML =
    `<span class="run-index">#${index + 1}</span>` +
    `<span class="run-input">${escapeHtml(String(inputText))}</span>` +
    `<span class="pill ${run.status}">${pillText}</span>` +
    `<span class="chevron">›</span>`;
  card.appendChild(head);

  const body = document.createElement("div");
  body.className = "run-body";
  const inner = document.createElement("div");
  inner.className = "run-body-inner";
  const detail = document.createElement("div");
  detail.className = "run-detail";

  const steps = document.createElement("div");
  steps.className = "steps";
  run.trace.steps.forEach((s) => steps.appendChild(stepEl(s)));
  detail.appendChild(steps);

  if (run.repair) {
    const box = document.createElement("div");
    box.className = "repair-box" + (run.repair.repaired ? "" : " unresolved");
    const rows = [];
    rows.push(repairRow("root cause", run.repair.root_cause, "cause"));
    rows.push(repairRow("fix", run.repair.fix_summary));
    if (run.repair.rerun) {
      rows.push(repairRow("rerun", fmt(run.repair.rerun.result)));
    }
    box.innerHTML = rows.join("");
    if (run.repair.repaired && run.repair.case_id) {
      const tag = document.createElement("span");
      tag.className = "repair-tag";
      tag.textContent = `✓ locked in as regression ${run.repair.case_id}`;
      box.appendChild(tag);
    } else if (!run.repair.repaired) {
      const tag = document.createElement("span");
      tag.className = "repair-tag";
      tag.style.color = "var(--bad)";
      tag.textContent = `✗ unresolved — ${run.repair.notes}`;
      box.appendChild(tag);
    }
    detail.appendChild(box);
  }

  inner.appendChild(detail);
  body.appendChild(inner);
  card.appendChild(body);

  head.addEventListener("click", () => card.classList.toggle("open"));
  if (run.status !== "pass") card.classList.add("open");
  return card;
}

function repairRow(key, val, cls = "") {
  return (
    `<div class="repair-row"><span class="repair-key">${key}</span>` +
    `<span class="repair-val ${cls}">${escapeHtml(String(val ?? "—"))}</span></div>`
  );
}

function renderSuite(suite) {
  els.suiteList.innerHTML = "";
  suite.forEach((name, i) => {
    const li = document.createElement("li");
    const isRegression = name.startsWith("regression:");
    li.className = "chip " + (isRegression ? "regression" : "baseline");
    li.style.animationDelay = `${i * 50}ms`;
    li.innerHTML = `<span class="c-dot"></span>${escapeHtml(name)}`;
    els.suiteList.appendChild(li);
  });
  els.suiteCount.textContent = suite.length;
}

function renderCases(cases) {
  els.caseList.innerHTML = "";
  cases.forEach((c, i) => {
    const li = document.createElement("li");
    li.className = "case-card";
    li.style.animationDelay = `${i * 55}ms`;
    const inputText = c.inputs.text ?? JSON.stringify(c.inputs);
    li.innerHTML =
      `<div class="case-id">regression ${escapeHtml(c.case_id)}</div>` +
      `<div class="case-input">${escapeHtml(String(inputText))}</div>` +
      `<div class="case-line"><b>root cause:</b> ${escapeHtml(c.root_cause)}</div>` +
      `<div class="case-line"><b>fix:</b> ${escapeHtml(c.fix_summary)}</div>` +
      `<div class="case-line"><b>expects:</b> ${escapeHtml(JSON.stringify(c.expectation))}</div>`;
    els.caseList.appendChild(li);
  });
  els.casesCount.textContent = cases.length;
}

function renderReport(data) {
  els.statTotal.textContent = data.summary.total;
  els.statPass.textContent = data.summary.passed_first_try;
  els.statRepaired.textContent = data.summary.repaired;
  els.statUnresolved.textContent = data.summary.unresolved;

  els.runList.innerHTML = "";
  els.runsEmpty.style.display = data.runs.length ? "none" : "block";
  data.runs.forEach((run, i) => els.runList.appendChild(renderRun(run, i)));

  renderSuite(data.suite);
  renderCases(data.cases);
}

// --- run -------------------------------------------------------------
async function run() {
  let stream;
  try {
    stream = parseStream();
  } catch (err) {
    toast(err.message);
    return;
  }
  if (!stream.length) {
    toast("Add at least one input line.");
    return;
  }

  els.runBtn.disabled = true;
  els.spinner.hidden = false;
  els.btnLabel.textContent = "Running…";
  animateLoop(LOOP_STAGES, 150);

  try {
    const res = await fetch("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stream }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    renderReport(data);
    switchTab("runs");
  } catch (err) {
    toast(`Run failed: ${err.message}`);
  } finally {
    els.runBtn.disabled = false;
    els.spinner.hidden = true;
    els.btnLabel.textContent = "Run unattended";
  }
}

// --- tabs ------------------------------------------------------------
function switchTab(name) {
  $$(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  $$(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === `pane-${name}`));
}

// --- defaults --------------------------------------------------------
async function loadDefaults() {
  try {
    const res = await fetch("/api/defaults");
    const data = await res.json();
    els.stream.value = data.stream.map((o) => JSON.stringify(o)).join("\n");
  } catch {
    els.stream.value = '{"text": "amount: 42"}\n{"text": "amount: $1200"}';
  }
}

// --- wire up ---------------------------------------------------------
els.runBtn.addEventListener("click", run);
els.resetBtn.addEventListener("click", loadDefaults);
$$(".tab").forEach((t) => t.addEventListener("click", () => switchTab(t.dataset.tab)));
els.stream.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") run();
});

loadDefaults();
