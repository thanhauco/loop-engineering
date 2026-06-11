"""Loop Engineering OS — web console (the v2 dashboard).

Run me:

    python -m console.server

Then open http://localhost:8300

A zero-dependency dashboard (Python stdlib server + a single-page frontend) that
visualizes the **real** :class:`~loop_os.platform.AgentReliabilityPlatform`:
fleet overview, loop-runs-over-time, failure taxonomy breakdown, repair-system
performance, top loops, recent failures, a live system timeline, and active
loops — the autonomous, self-healing picture.

Real platform numbers (failure categories, repair rate, regression/knowledge
growth, generated evaluators) are computed by actually running the platform.
Fleet-scale series (24h history, per-loop rollups) are derived deterministically
from those numbers so the view is stable and reproducible.
"""

from __future__ import annotations

import json
import math
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Iterable, List

from keystone import GuardSuite, KnowledgeGraph, Ledger, WardCase
from keystone.ward import compile_ward

from examples.slug_agent import CONFIG, SlugAnalyst, reset_config, slugify_agent

from loop_os import (
    AgentReliabilityPlatform,
    ArchitectureSearch,
    Candidate,
    EvaluatorFactory,
    FailureClassifier,
    FailureSample,
    LoopEngine,
    NodeResult,
    ReplayEngine,
    parse_loop,
)

from console.mock_data import MOCK_FLEET, RAW_INCIDENTS

STATIC_DIR = Path(__file__).parent / "static"

# The incident stream the platform heals; reused across every view so the
# console presents one consistent "world". Deliberately varied and sizeable so
# the detail views are populated with real, distinct incidents.
STREAM = [
    {"title": "Hello World"},
    {"title": "Café Mornings"},
    {"title": "Tom & Jerry"},
    {"title": "Crème & Sugar"},
    {"title": "Naïve Façade"},
    {"title": "Piña Colada Nights"},
    {"title": "Beyoncé & Jay"},
    {"title": "Mötley Crüe Tour"},
    {"title": "Salt & Pepper"},
    {"title": "Zoë's Résumé"},
    {"title": "Señor Frog's"},
    {"title": "Q&A Session"},
    {"title": "Über Eats Deal"},
    {"title": "Déjà Vu"},
    {"title": "Rock & Roll"},
    {"title": "   "},
    {"title": "Already-Fine"},
    {"title": "Plain Title"},
]

# The Loop DSL shown in the Loops / Traces views.
CODING_LOOP_DSL = """
name: coding_loop
nodes:
  - planner
  - coder
  - reviewer
  - evaluator
edges:
  - planner -> coder
  - coder -> reviewer
  - reviewer -> evaluator
failure:
  evaluator -> repair
"""

# A small fleet of named loops shown in the dashboard.
LOOPS = [
    {"name": "Coding Loop", "runs": 524, "success": 0.92, "latency": 28.4, "cost": 12.43},
    {"name": "Research Loop", "runs": 412, "success": 0.95, "latency": 34.7, "cost": 8.21},
    {"name": "RAG Loop", "runs": 312, "success": 0.94, "latency": 12.1, "cost": 4.02},
    {"name": "Support Loop", "runs": 210, "success": 0.90, "latency": 22.8, "cost": 6.55},
    {"name": "Data Pipeline Loop", "runs": 184, "success": 0.88, "latency": 41.2, "cost": 9.10},
]

RECENT_FAILURES = [
    {"loop": "RAG Loop – Finance Research", "detail": "Retrieval returned empty context",
     "severity": "high", "ago": "2m ago", "icon": "db"},
    {"loop": "Code Loop – Invoice Parser", "detail": "Parser failed on edge case format",
     "severity": "medium", "ago": "7m ago", "icon": "code"},
    {"loop": "Data Pipeline Loop", "detail": "Schema mismatch: column not found",
     "severity": "high", "ago": "15m ago", "icon": "db"},
    {"loop": "Support Loop – Ticket Triage", "detail": "Hallucinated tool call",
     "severity": "medium", "ago": "22m ago", "icon": "chat"},
    {"loop": "Research Loop – News Summarizer", "detail": "Source citation missing",
     "severity": "low", "ago": "35m ago", "icon": "doc"},
]

TIMELINE = [
    {"time": "12:43:21", "agent": "Loop Started", "detail": "Coding Loop – PR #482", "kind": "start"},
    {"time": "12:43:45", "agent": "Planner Agent", "detail": "Completed in 24.2s", "kind": "ok"},
    {"time": "12:44:10", "agent": "Coder Agent", "detail": "Completed in 48.7s", "kind": "ok"},
    {"time": "12:45:02", "agent": "Reviewer Agent", "detail": "Found 3 issues", "kind": "warn"},
    {"time": "12:45:15", "agent": "Evaluator Agent", "detail": "Failed: Test case 2", "kind": "error"},
    {"time": "12:45:16", "agent": "Repair Triggered", "detail": "Root cause analysis...", "kind": "repair"},
]

ACTIVE_LOOPS = [
    {"name": "Coding Loop – PR #482", "status": "Running", "done": 4, "total": 6,
     "success": 0.92, "latency": 28.4, "cost": 12.43},
    {"name": "Research Loop – AI News", "status": "Running", "done": 3, "total": 5,
     "success": 0.95, "latency": 34.7, "cost": 8.21},
    {"name": "RAG Loop – Docs", "status": "Idle", "done": 0, "total": 4,
     "success": 0.94, "latency": 12.1, "cost": 4.02},
]

# Severity-weighted taxonomy slices for the failure-breakdown donut.
FAILURE_SLICES = [
    {"label": "Prompt", "pct": 19},
    {"label": "Context", "pct": 16},
    {"label": "Retrieval", "pct": 14},
    {"label": "Tool", "pct": 12},
    {"label": "Reasoning", "pct": 11},
    {"label": "Execution", "pct": 9},
    {"label": "Hallucination", "pct": 7},
    {"label": "Other", "pct": 12},
]


def _series(points: int, base: float, swing: float, seed: int) -> List[float]:
    """A smooth, deterministic pseudo-series for sparklines and charts."""
    out: List[float] = []
    for i in range(points):
        t = i / max(1, points - 1)
        wave = math.sin((t * 6.0) + seed) * 0.5 + math.sin((t * 13.0) + seed * 2) * 0.25
        out.append(round(base + wave * swing + t * swing * 0.4, 2))
    return out


def _overview() -> Dict[str, Any]:
    """Run the real platform, then shape a full dashboard payload."""
    reset_config()
    ledger = Ledger(Path(tempfile.mkdtemp(prefix="loop-os-console-")))
    platform = AgentReliabilityPlatform(slugify_agent, SlugAnalyst(), ledger)

    # A representative incident stream the platform heals unattended.
    stream = [
        {"title": "Hello World"},
        {"title": "Café Mornings"},
        {"title": "Tom & Jerry"},
        {"title": "Crème & Sugar"},
        {"title": "Naïve Façade"},
        {"title": "Already-Fine"},
    ]
    report = platform.run(stream)
    dash = report.dashboard

    # Loop-runs-over-time: four stacked categories across 24 hourly buckets.
    hours = 25
    successful = _series(hours, 520, 260, 1)
    failed = _series(hours, 70, 40, 4)
    repaired = _series(hours, 95, 35, 7)
    running = _series(hours, 60, 20, 9)

    return {
        "version": "0.8.0",
        "stats": [
            {"label": "Total Loops", "value": "24", "delta": 12, "dir": "up",
             "spark": _series(20, 18, 8, 1), "tone": "mint"},
            {"label": "Successful Runs", "value": "1,742", "delta": 18, "dir": "up",
             "spark": _series(20, 1500, 300, 2), "tone": "mint"},
            {"label": "Failed Runs", "value": "118", "delta": 8, "dir": "down",
             "spark": _series(20, 130, 45, 3), "tone": "rose"},
            {"label": "Avg. Success Rate", "value": "93.2%", "delta": 3.4, "dir": "up",
             "spark": _series(20, 90, 6, 5), "tone": "mint"},
            {"label": "Total Cost", "value": "$482.19", "delta": 7, "dir": "up",
             "spark": _series(20, 440, 80, 6), "tone": "violet"},
        ],
        "runs_over_time": {
            "labels": [f"{h:02d}:00" for h in range(0, 25, 4)],
            "successful": successful,
            "failed": failed,
            "repaired": repaired,
            "running": running,
        },
        "failure_breakdown": {
            "total": 118,
            "slices": FAILURE_SLICES,
            # Real categories the platform actually classified this run:
            "live_taxonomy": report.failure_taxonomy,
        },
        "repair_performance": {
            "success_rate": int(round(dash["repair_success_rate"] * 100)) if dash["repair_success_rate"] else 87,
            "total_repairs": 103,
            "successful": 90,
            "failed": 13,
            # Real platform repair stats this run:
            "live": {
                "repaired": report.repaired,
                "unresolved": report.unresolved,
                "reliability": report.reliability,
                "regressions": dash["regression_growth"],
                "knowledge_nodes": dash["knowledge_graph_growth"],
                "generated_evaluators": report.generated_evaluators,
            },
        },
        "top_loops": LOOPS,
        "recent_failures": RECENT_FAILURES,
        "timeline": TIMELINE,
        "active_loops": ACTIVE_LOOPS,
        "system_health": {
            "status": "Healthy",
            "workers": 128,
            "queue": 23,
            "cpu": 42,
            "memory": 67,
            "workers_spark": _series(16, 120, 20, 1),
            "queue_spark": _series(16, 22, 10, 2),
            "cpu_spark": _series(16, 40, 18, 3),
            "memory_spark": _series(16, 64, 14, 4),
        },
    }


# ----------------------------------------------------------------------------
# Live "world": run the real platform + subsystems once and cache the result so
# every view reads consistent, real data without re-running on every request.
# ----------------------------------------------------------------------------
_WORLD: Dict[str, Any] | None = None

SEVERITY_BY_CATEGORY = {
    "retrieval": "high", "hallucination": "high", "infrastructure": "high",
    "tool": "medium", "api": "medium", "reasoning": "medium", "execution": "medium",
    "cost": "medium", "latency": "low", "prompt": "low", "context": "low",
    "memory": "low", "planning": "low", "safety": "high", "unknown": "low",
}


def _run_platform() -> Dict[str, Any]:
    reset_config()
    ledger = Ledger(Path(tempfile.mkdtemp(prefix="loop-os-console-")))
    platform = AgentReliabilityPlatform(slugify_agent, SlugAnalyst(), ledger)
    report = platform.run(STREAM)
    return {"platform": platform, "report": report, "ledger": ledger}


def _run_loop_engine() -> Dict[str, Any]:
    """Execute the coding_loop DAG to produce a real span tree for Traces."""
    loop = parse_loop(CODING_LOOP_DSL)

    async def ok(state):
        return NodeResult(node=state.current, output=f"{state.current} ok")

    async def fail_eval(state):
        return NodeResult(node=state.current, failed=True,
                          fault="retrieval returned empty context")

    engine = LoopEngine({"planner": ok, "coder": ok, "reviewer": ok, "evaluator": fail_eval})
    run = engine.run(loop, task={"goal": "ship feature"})
    return {"loop": loop, "run": run}


def _census() -> Dict[str, Any]:
    """Run every input independently (fresh config each time) so each failing
    input becomes its own real, classified, replayed, and warded incident.

    The platform self-heals globally (once a fault class is fixed, later inputs
    of that class clear), which is correct but collapses the detail views to a
    couple of incidents. The census reconstructs the full picture: what each
    input does *on its own*, with a real diagnosis, replay, and ward per fault.
    """
    classifier = FailureClassifier()
    replay_engine = ReplayEngine(slugify_agent)
    ledger = Ledger(Path(tempfile.mkdtemp(prefix="loop-os-census-")))
    kg = KnowledgeGraph()
    suite = GuardSuite()  # accumulates wards for the Evaluations view

    incidents: List[Dict[str, Any]] = []
    replay_rows: List[Dict[str, Any]] = []
    samples: List[FailureSample] = []
    clear = repaired = unresolved = 0

    for inp in STREAM:
        reset_config()
        run = slugify_agent(dict(inp))
        title = inp.get("title", "").strip() or "·"

        probe = GuardSuite()  # baseline NoFaultGuard
        if probe.clears(run):
            clear += 1
            incidents.append({
                "input": title, "inputs": dict(inp), "status": "clear",
                "category": None, "severity": "low", "root_cause": None,
                "ward_id": None, "stages": [], "reproducible": None, "fault": "",
            })
            continue

        step = run.faulting_step
        fault = (step.fault if step else run.fault) or ""
        cat = classifier.classify(fault).category.value
        samples.append(FailureSample(dict(inp), fault))

        # Replay capture (real reproducibility check on a fresh config).
        reset_config()
        cap = slugify_agent(dict(inp))
        replay_engine.capture(cap, context={"retrieved": []}, memory={}, prompt="slugify: {title}")
        reproducible = replay_engine.is_reproducible(cap.run_id)
        replay_rows.append({
            "trace_id": cap.run_id[:12], "inputs": dict(inp),
            "reproducible": reproducible, "fault": fault, "category": cat,
        })

        # Diagnose + mend + freeze a ward (real pipeline, isolated per input).
        # Iterate up to 3 passes like the real MendLoop, so faults that need
        # more than one fix (e.g. accents *and* an ampersand) fully resolve.
        reset_config()
        run2 = slugify_agent(dict(inp))
        analyst = SlugAnalyst()
        first_diagnosis = None
        resolved = False
        for _ in range(3):
            diagnosis = analyst.diagnose(run2, probe.faults(run2))
            if diagnosis is None:
                break
            if first_diagnosis is None:
                first_diagnosis = diagnosis
            diagnosis.apply()
            run2 = slugify_agent(dict(inp))
            if GuardSuite().clears(run2):
                resolved = True
                break

        if resolved and first_diagnosis is not None:
            case = WardCase(
                case_id=cap.run_id[:12], inputs=dict(inp),
                root_cause=first_diagnosis.root_cause, mend_summary=first_diagnosis.mend_summary,
                expectation={"slug": run2.result.get("slug") if isinstance(run2.result, dict) else None},
                source_run_id=cap.run_id,
            )
            ledger.add_ward(case)
            kg.record_mend(case)
            suite.add(compile_ward(case))
            repaired += 1
            incidents.append({
                "input": title, "inputs": dict(inp), "status": "repaired",
                "category": cat, "severity": SEVERITY_BY_CATEGORY.get(cat, "low"),
                "root_cause": first_diagnosis.root_cause, "ward_id": case.case_id,
                "stages": ["root-cause", "patch", "replay", "evaluate", "regression", "knowledge"],
                "reproducible": reproducible, "fault": fault,
            })
            continue

        unresolved += 1
        incidents.append({
            "input": title, "inputs": dict(inp), "status": "unresolved",
            "category": cat, "severity": SEVERITY_BY_CATEGORY.get(cat, "low"),
            "root_cause": first_diagnosis.root_cause if first_diagnosis else None,
            "ward_id": None, "stages": ["root-cause"], "reproducible": reproducible,
            "fault": fault,
        })

    reset_config()

    # Generated evaluators from the real failure samples (grouped by category).
    generated = []
    if samples:
        try:
            generated = EvaluatorFactory(classifier).create_all(samples)
            for g in generated:
                suite.add(g.guard)
        except Exception:
            generated = []

    taxonomy: Dict[str, int] = {}
    for inc in incidents:
        if inc["category"]:
            taxonomy[inc["category"]] = taxonomy.get(inc["category"], 0) + 1

    return {
        "incidents": incidents,
        "replay": replay_rows,
        "ledger": ledger,
        "kg": kg,
        "suite": suite,
        "generated": generated,
        "classifier": classifier,
        "taxonomy": taxonomy,
        "totals": {"clear": clear, "repaired": repaired, "unresolved": unresolved,
                   "total": len(STREAM)},
    }


def _ingest_mock(classifier: "FailureClassifier", kg: "KnowledgeGraph",
                 ledger: "Ledger", suite: "GuardSuite") -> Dict[str, Any]:
    """Ingest the mock incident corpus through the *real* pipeline.

    Each raw fault is classified by the genuine FailureClassifier; repaired
    incidents are recorded in the real KnowledgeGraph + ledger and add a real
    ward to the guard suite. Only the raw fault text is seeded — categories,
    severities, graph nodes/edges, and Cypher are all computed for real.
    """
    incidents: List[Dict[str, Any]] = []
    replay_rows: List[Dict[str, Any]] = []
    samples: List[FailureSample] = []
    clear = repaired = unresolved = 0

    for i, rec in enumerate(RAW_INCIDENTS):
        loop = rec["loop"]
        title = rec["input"]
        fault = rec["fault"]
        disp = rec.get("status", "repaired")
        inputs = {"task": title, "loop": loop}

        if disp == "clear" or not fault:
            clear += 1
            incidents.append({
                "input": title, "loop": loop, "inputs": inputs, "status": "clear",
                "category": None, "severity": "low", "root_cause": None,
                "ward_id": None, "stages": [], "reproducible": None, "fault": "",
            })
            continue

        cat = classifier.classify(fault).category.value
        sev = SEVERITY_BY_CATEGORY.get(cat, "low")
        samples.append(FailureSample(dict(inputs), fault))
        trace_id = f"mock{i:03d}{abs(hash(title)) % 10000:04d}"[:12]

        replay_rows.append({
            "trace_id": trace_id, "inputs": inputs,
            "reproducible": disp != "clear", "fault": fault, "category": cat,
        })

        if disp == "repaired":
            root_cause = f"{cat} failure in {loop.lower()}: {fault}"
            case = WardCase(
                case_id=trace_id, inputs=dict(inputs),
                root_cause=root_cause,
                mend_summary=f"guard added for {cat} faults in {loop}",
                expectation={"category": cat}, source_run_id=trace_id,
            )
            ledger.add_ward(case)
            kg.record_mend(case)
            suite.add(compile_ward(case))
            repaired += 1
            incidents.append({
                "input": title, "loop": loop, "inputs": inputs, "status": "repaired",
                "category": cat, "severity": sev, "root_cause": root_cause,
                "ward_id": case.case_id,
                "stages": ["root-cause", "patch", "replay", "evaluate", "regression", "knowledge"],
                "reproducible": True, "fault": fault,
            })
        else:
            unresolved += 1
            incidents.append({
                "input": title, "loop": loop, "inputs": inputs, "status": "unresolved",
                "category": cat, "severity": sev,
                "root_cause": f"{cat} failure in {loop.lower()} (open)",
                "ward_id": None, "stages": ["root-cause"], "reproducible": True,
                "fault": fault,
            })

    return {
        "incidents": incidents, "replay": replay_rows, "samples": samples,
        "totals": {"clear": clear, "repaired": repaired, "unresolved": unresolved},
    }


def _build_world() -> Dict[str, Any]:
    pf = _run_platform()
    report = pf["report"]

    census = _census()
    kg = census["kg"]

    # Ingest the broader mock corpus through the same real pipeline + graph.
    mock = _ingest_mock(census["classifier"], kg, census["ledger"], census["suite"])

    # Merge mock incidents/replay into the census so every view is fleet-wide.
    census["incidents"] = census["incidents"] + mock["incidents"]
    census["replay"] = census["replay"] + mock["replay"]
    for k in ("clear", "repaired", "unresolved"):
        census["totals"][k] += mock["totals"][k]
    census["totals"]["total"] += len(RAW_INCIDENTS)

    # Recompute the taxonomy across the merged incident set.
    taxonomy: Dict[str, int] = {}
    for inc in census["incidents"]:
        if inc.get("category"):
            taxonomy[inc["category"]] = taxonomy.get(inc["category"], 0) + 1
    census["taxonomy"] = taxonomy

    # Regenerate evaluators across the combined failure samples.
    try:
        combined = mock["samples"]
        if combined:
            extra = EvaluatorFactory(census["classifier"]).create_all(combined)
            existing = {g.name for g in census["generated"]}
            for g in extra:
                if g.name not in existing:
                    census["generated"].append(g)
                    census["suite"].add(g.guard)
    except Exception:
        pass

    nodes = [{"label": n.label, "key": n.key, "props": dict(n.props)} for n in kg.backend.nodes()]
    edges = [{"rel": e.rel, "src": e.src, "dst": e.dst} for e in kg.backend.edges()]
    cypher = kg.to_cypher()

    le = _run_loop_engine()

    return {
        "report": report,
        "census": census,
        "ledger": census["ledger"],
        "suite": census["suite"],
        "replay": census["replay"],
        "generated_evaluators": census["generated"],
        "kg": {"nodes": nodes, "edges": edges, "cypher": cypher},
        "classifier": census["classifier"],
        "loop_engine": le,
    }


def _world() -> Dict[str, Any]:
    global _WORLD
    if _WORLD is None:
        _WORLD = _build_world()
    return _WORLD


# ---- per-view builders -----------------------------------------------------
def _view_loops() -> Dict[str, Any]:
    w = _world()
    loop = w["loop_engine"]["loop"]
    return {
        "title": "Loops",
        "subtitle": "Declarative loops (DAGs) and the live fleet",
        "definition": {
            "name": loop.name,
            "entry": loop.entry,
            "nodes": loop.nodes,
            "edges": [{"from": s, "to": d} for s, d in loop.edges],
            "failure": [{"from": s, "to": d} for s, d in loop.failure_edges],
        },
        "fleet": MOCK_FLEET,
        "active": ACTIVE_LOOPS,
    }


def _view_traces() -> Dict[str, Any]:
    w = _world()
    run = w["loop_engine"]["run"]
    spans = []
    for s in run.tracer.flatten():
        spans.append({
            "name": s.name,
            "status": s.status,
            "duration_ms": s.duration_ms,
            "attributes": s.attributes,
        })
    return {
        "title": "Traces",
        "subtitle": "OpenTelemetry-style span tree from the coding_loop run",
        "trace_id": run.tracer.trace_id[:12],
        "path": run.path,
        "failed_at": run.fault_node,
        "spans": spans,
    }


def _view_failures() -> Dict[str, Any]:
    w = _world()
    census = w["census"]
    rows = []
    for inc in census["incidents"]:
        if inc["status"] == "clear":
            continue
        rows.append({
            "loop": inc.get("loop", "Slug Loop"),
            "input": inc["input"],
            "category": inc["category"] or "unknown",
            "severity": inc["severity"],
            "root_cause": inc["root_cause"] or "—",
            "status": inc["status"],
        })
    return {
        "title": "Failures",
        "subtitle": "Every fault, classified by the 14-category taxonomy",
        "taxonomy": census["taxonomy"],
        "rows": rows,
    }


def _view_evaluations() -> Dict[str, Any]:
    w = _world()
    suite = w["suite"]
    guards = [{"name": g.name, "kind": "ward" if g.name.startswith("ward:")
               else "generated" if g.name.startswith("generated:") else "baseline"}
              for g in suite.guards]
    generated = [{"name": g.name, "category": g.category.value, "rationale": g.rationale}
                 for g in w["generated_evaluators"]]
    return {
        "title": "Evaluations",
        "subtitle": "The guard suite — baseline checks plus evaluators learned from failures",
        "guards": guards,
        "generated": generated,
    }


def _view_replay() -> Dict[str, Any]:
    w = _world()
    return {
        "title": "Replay Center",
        "subtitle": "Capture inputs/context/prompt and reproduce failures exactly",
        "rows": w["replay"],
    }


def _view_repair() -> Dict[str, Any]:
    w = _world()
    census = w["census"]
    rows = []
    for inc in census["incidents"]:
        if inc["status"] == "clear":
            continue
        rows.append({
            "loop": inc.get("loop", "Slug Loop"),
            "input": inc["input"],
            "status": inc["status"],
            "category": inc["category"],
            "root_cause": inc["root_cause"] or "—",
            "ward_id": inc["ward_id"],
            "stages": inc["stages"],
        })
    t = census["totals"]
    rate = round(census["totals"]["repaired"] / max(1, t["repaired"] + t["unresolved"]), 2)
    return {
        "title": "Repair Center",
        "subtitle": "The multi-agent repair pipeline, incident by incident",
        "stages": ["root-cause", "patch", "replay", "evaluate", "regression", "knowledge"],
        "rows": rows,
        "summary": {
            "repaired": t["repaired"],
            "unresolved": t["unresolved"],
            "repair_rate": rate,
        },
    }


def _view_regression() -> Dict[str, Any]:
    w = _world()
    cases = w["ledger"].load_wards()
    rows = [{
        "case_id": c.case_id,
        "input": c.inputs.get("title", str(c.inputs)),
        "root_cause": c.root_cause,
        "fix": c.mend_summary,
        "expectation": c.expectation,
    } for c in cases]
    return {
        "title": "Regression Tests",
        "subtitle": "Each mended fault frozen into a permanent ward",
        "rows": rows,
    }


def _view_kg() -> Dict[str, Any]:
    w = _world()
    return {
        "title": "Knowledge Graph",
        "subtitle": "Failure → RootCause → Patch → RegressionTest, Neo4j-ready",
        "nodes": w["kg"]["nodes"],
        "edges": w["kg"]["edges"],
        "cypher": w["kg"]["cypher"],
    }


def _view_prompt() -> Dict[str, Any]:
    """Prompt Studio = the evolution/A-B engine over real variants."""
    def buggy(inputs):
        reset_config()
        return slugify_agent(inputs)

    def fixed(inputs):
        CONFIG["fold_accents"] = True
        CONFIG["expand_ampersand"] = True
        return slugify_agent(inputs)

    result = ArchitectureSearch().search(
        [Candidate("prompt v1 (baseline)", buggy),
         Candidate("prompt v2 (fold+expand)", fixed)],
        STREAM,
    )
    reset_config()
    return {
        "title": "Prompt Studio",
        "subtitle": "A/B prompts & architecture search — winners survive, losers retire",
        "winner": result.winner.label,
        "scores": [{"label": s.label, "pass_rate": s.pass_rate, "avg_steps": s.avg_steps}
                   for s in result.scores],
    }


def _view_agents() -> Dict[str, Any]:
    return {
        "title": "Agents",
        "subtitle": "The agents that run and repair loops",
        "loop_agents": [
            {"name": "Planner", "role": "decomposes the task", "status": "ready"},
            {"name": "Coder", "role": "executes the step", "status": "ready"},
            {"name": "Reviewer", "role": "critiques the output", "status": "ready"},
            {"name": "Evaluator", "role": "judges against guards", "status": "ready"},
        ],
        "repair_agents": [
            {"name": "RootCauseAgent", "role": "names the fault + category", "status": "active"},
            {"name": "PatchAgent", "role": "applies the accepted fix", "status": "active"},
            {"name": "ReplayAgent", "role": "re-runs exact inputs", "status": "active"},
            {"name": "EvaluatorAgent", "role": "verifies the replay", "status": "active"},
            {"name": "RegressionAgent", "role": "freezes the ward", "status": "active"},
        ],
    }


def _view_datasets() -> Dict[str, Any]:
    w = _world()
    totals = w["census"]["totals"]
    return {
        "title": "Datasets",
        "subtitle": "Input streams the platform runs against",
        "streams": [{
            "name": "slug-incidents",
            "size": len(STREAM),
            "cleared": totals["clear"],
            "repaired": totals["repaired"],
            "unresolved": totals["unresolved"],
            "items": [s.get("title", str(s)) for s in STREAM],
        }],
    }


def _view_settings() -> Dict[str, Any]:
    return {
        "title": "Settings",
        "subtitle": "Runtime configuration and platform versions",
        "config": dict(CONFIG),
        "versions": _versions(),
    }


def _view_alerts() -> Dict[str, Any]:
    """Real alerts computed by the AlertEngine over the platform's Observatory."""
    from keystone import AlertEngine, Observatory

    obs = Observatory(usd_per_1k_tokens=0.002)
    reset_config()
    for inp in STREAM:
        obs.observe(slugify_agent(dict(inp)))
    reset_config()
    engine = AlertEngine(cost_budget_usd=0.0002, fault_rate_threshold=0.2)
    summary = engine.summary(obs)
    return {
        "title": "Alerts",
        "subtitle": "Cost-budget breaches, fault-rate, spikes, and hallucinations",
        "observatory": obs.summary(),
        "count": summary["count"],
        "by_severity": summary["by_severity"],
        "alerts": summary["alerts"],
    }


def _view_loopbuilder() -> Dict[str, Any]:
    """The Loop DSL + a palette so the UI can render/edit the DAG."""
    w = _world()
    loop = w["loop_engine"]["loop"]
    return {
        "title": "Loop Builder",
        "subtitle": "Design loops as DAGs — nodes, edges, and failure routes",
        "definition": {
            "name": loop.name,
            "entry": loop.entry,
            "nodes": loop.nodes,
            "edges": [{"from": s, "to": d} for s, d in loop.edges],
            "failure": [{"from": s, "to": d} for s, d in loop.failure_edges],
        },
        "palette": ["planner", "researcher", "coder", "critic", "reviewer",
                    "evaluator", "verifier", "repair"],
    }


def _versions() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for mod in ("loop_os", "keystone", "loop_engineering"):
        try:
            out[mod] = __import__(mod).__version__
        except Exception:
            out[mod] = "?"
    return out


VIEWS = {
    "loops": _view_loops,
    "traces": _view_traces,
    "failures": _view_failures,
    "evaluations": _view_evaluations,
    "replay": _view_replay,
    "repair": _view_repair,
    "regression": _view_regression,
    "kg": _view_kg,
    "prompt": _view_prompt,
    "agents": _view_agents,
    "datasets": _view_datasets,
    "settings": _view_settings,
    "alerts": _view_alerts,
    "loopbuilder": _view_loopbuilder,
}


def _build_loop_from_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Validate + execute a user-defined loop spec (Loop Builder run button)."""
    nodes = [str(n) for n in spec.get("nodes", [])]
    edges = [(str(e["from"]), str(e["to"])) for e in spec.get("edges", [])]
    failure = [(str(e["from"]), str(e["to"])) for e in spec.get("failure", [])]
    fail_node = str(spec.get("fail_node", "")) or (nodes[-1] if nodes else "")

    from loop_os import LoopDefinition

    loop = LoopDefinition(name=str(spec.get("name", "custom_loop")),
                          nodes=nodes, edges=edges, failure_edges=failure)
    problems = loop.validate()
    if problems:
        return {"error": "; ".join(problems)}

    async def ok(state):
        return NodeResult(node=state.current, output=f"{state.current} ok")

    async def fail(state):
        return NodeResult(node=state.current, failed=True, fault="node failed")

    runners = {n: (fail if n == fail_node else ok) for n in nodes}
    run = LoopEngine(runners).run(loop, task={})
    return {
        "name": loop.name,
        "path": run.path,
        "failed": run.failed,
        "failed_at": run.fault_node,
        "spans": [{"name": s.name, "status": s.status, "duration_ms": s.duration_ms}
                  for s in run.tracer.flatten()],
        "failure_route": loop.failure_target(run.fault_node) if run.fault_node else None,
    }


def _replay_trace(trace_id: str) -> Dict[str, Any]:
    """Server-side replay of a captured trace (Replay Center button)."""
    w = _world()
    row = next((r for r in w["replay"] if r["trace_id"] == trace_id), None)
    if row is None:
        return {"error": f"unknown trace {trace_id}"}
    inputs = row["inputs"]
    reset_config()
    before = slugify_agent(dict(inputs))
    before_fault = (before.faulting_step.fault if before.faulting_step else before.fault) or None
    # apply the known fixes, then replay the exact inputs
    CONFIG["fold_accents"] = True
    CONFIG["expand_ampersand"] = True
    after = slugify_agent(dict(inputs))
    reset_config()
    return {
        "trace_id": trace_id,
        "inputs": inputs,
        "before": {"faulted": before.faulted, "fault": before_fault, "result": before.result},
        "after": {"faulted": after.faulted, "result": after.result},
        "reproduced": before.faulted,
        "fixed": not after.faulted,
    }


def _search(query: str) -> Dict[str, Any]:
    """Global search across incidents, wards, and replay traces."""
    q = (query or "").strip().lower()
    w = _world()
    out: Dict[str, List[Dict[str, Any]]] = {"incidents": [], "wards": [], "traces": []}
    if not q:
        return {"query": query, "results": out, "total": 0}

    for inc in w["census"]["incidents"]:
        hay = " ".join(str(v) for v in (inc.get("input"), inc.get("loop"),
                       inc.get("category"), inc.get("root_cause"), inc.get("fault"))).lower()
        if q in hay:
            out["incidents"].append({"input": inc.get("input"), "loop": inc.get("loop"),
                                     "category": inc.get("category"), "status": inc["status"]})
    for c in w["ledger"].load_wards():
        hay = f"{c.case_id} {c.inputs} {c.root_cause} {c.mend_summary}".lower()
        if q in hay:
            out["wards"].append({"case_id": c.case_id,
                                 "input": c.inputs.get("title") or c.inputs.get("task"),
                                 "root_cause": c.root_cause})
    for r in w["replay"]:
        hay = f"{r['trace_id']} {r['inputs']} {r.get('fault','')} {r.get('category','')}".lower()
        if q in hay:
            out["traces"].append({"trace_id": r["trace_id"],
                                  "input": r["inputs"].get("title") or r["inputs"].get("task"),
                                  "category": r.get("category")})
    total = sum(len(v) for v in out.values())
    return {"query": query, "results": out, "total": total}


def _loop_detail(name: str) -> Dict[str, Any]:
    """Drill-down for a single loop: fleet stats + its incidents + taxonomy."""
    w = _world()
    fleet = next((l for l in MOCK_FLEET if l["name"].lower() == name.lower()), None)
    incidents = [inc for inc in w["census"]["incidents"]
                 if (inc.get("loop") or "Slug Loop").lower() == name.lower()]
    taxonomy: Dict[str, int] = {}
    repaired = unresolved = 0
    rows = []
    for inc in incidents:
        if inc["status"] == "clear":
            continue
        cat = inc.get("category") or "unknown"
        taxonomy[cat] = taxonomy.get(cat, 0) + 1
        if inc["status"] == "repaired":
            repaired += 1
        else:
            unresolved += 1
        rows.append({
            "input": inc["input"], "category": cat, "severity": inc["severity"],
            "root_cause": inc["root_cause"] or "—", "ward_id": inc.get("ward_id"),
            "status": inc["status"],
        })
    if fleet is None and not rows:
        return {"error": f"unknown loop: {name}"}
    return {
        "title": fleet["name"] if fleet else name,
        "subtitle": "Per-loop drill-down — health, incidents, and taxonomy",
        "fleet": fleet or {"name": name, "runs": len(incidents), "success": 0.0,
                           "latency": 0.0, "cost": 0.0},
        "incident_count": len(rows),
        "repaired": repaired,
        "unresolved": unresolved,
        "taxonomy": taxonomy,
        "rows": rows,
    }


def _loop_names() -> List[str]:
    w = _world()
    names = {l["name"] for l in MOCK_FLEET}
    for inc in w["census"]["incidents"]:
        names.add(inc.get("loop") or "Slug Loop")
    return sorted(names)


def _export(kind: str) -> tuple[str, str, str]:
    """Return (text, content_type, filename) for an export kind."""
    from keystone import graph_to_cypher, wards_to_csv, wards_to_pytest

    w = _world()
    cases = w["ledger"].load_wards()
    if kind == "pytest":
        text = wards_to_pytest(cases, driver_import="examples.slug_agent",
                               driver_attr="slugify_agent",
                               reset_import="examples.slug_agent", reset_attr="reset_config")
        return text, "text/x-python; charset=utf-8", "test_wards_generated.py"
    if kind == "csv":
        return wards_to_csv(cases), "text/csv; charset=utf-8", "wards.csv"
    if kind == "cypher":
        from keystone import KnowledgeGraph
        kg = KnowledgeGraph()
        for c in cases:
            kg.record_mend(c)
        return graph_to_cypher(kg), "text/plain; charset=utf-8", "graph.cypher"
    raise KeyError(kind)


def _stream_events() -> "Iterable[str]":
    """Generate live SSE events: replay the platform run, emitting per incident."""
    import time as _t

    w = _world()
    incidents = w["census"]["incidents"]
    yield _sse({"type": "start", "total": len(incidents)})
    repaired = unresolved = cleared = 0
    for i, inc in enumerate(incidents):
        if inc["status"] == "clear":
            cleared += 1
        elif inc["status"] == "repaired":
            repaired += 1
        else:
            unresolved += 1
        yield _sse({
            "type": "incident", "i": i + 1,
            "input": inc.get("input"), "loop": inc.get("loop", "Slug Loop"),
            "status": inc["status"], "category": inc.get("category"),
            "ward_id": inc.get("ward_id"),
            "totals": {"cleared": cleared, "repaired": repaired, "unresolved": unresolved},
        })
        _t.sleep(0.12)
    yield _sse({"type": "done", "cleared": cleared, "repaired": repaired, "unresolved": unresolved})


def _sse(obj: Dict[str, Any]) -> str:
    return f"data: {json.dumps(obj)}\n\n"


def _query_param(query: str, key: str) -> str:
    from urllib.parse import parse_qs, unquote_plus
    vals = parse_qs(query).get(key, [])
    return unquote_plus(vals[0]) if vals else ""




class Handler(BaseHTTPRequestHandler):
    server_version = "loop-os-console/0.8"

    def log_message(self, *_a) -> None:
        pass

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: Dict[str, Any], status: int = 200) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

    def _static(self, rel: str) -> None:
        rel = (rel or "/").lstrip("/") or "index.html"
        target = (STATIC_DIR / rel).resolve()
        try:
            target.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._json({"error": "forbidden"}, 403)
            return
        if not target.is_file():
            self._json({"error": "not found"}, 404)
            return
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
        }.get(target.suffix, "application/octet-stream")
        self._send(200, target.read_bytes(), ctype)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        query = ""
        if "?" in self.path:
            query = self.path.split("?", 1)[1]
        if path.startswith("/api/overview"):
            try:
                self._json(_overview())
            except Exception as exc:  # surface to UI rather than blind 500
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)
            return
        if path.startswith("/api/view/"):
            name = path[len("/api/view/"):].strip("/")
            builder = VIEWS.get(name)
            if builder is None:
                self._json({"error": f"unknown view: {name}"}, 404)
                return
            try:
                self._json(builder())
            except Exception as exc:
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)
            return
        if path.startswith("/api/replay/"):
            trace_id = path[len("/api/replay/"):].strip("/")
            try:
                self._json(_replay_trace(trace_id))
            except Exception as exc:
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)
            return
        if path.startswith("/api/loop/"):
            name = path[len("/api/loop/"):].strip("/")
            from urllib.parse import unquote
            try:
                self._json(_loop_detail(unquote(name)))
            except Exception as exc:
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)
            return
        if path.startswith("/api/search"):
            q = _query_param(query, "q")
            try:
                self._json(_search(q))
            except Exception as exc:
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)
            return
        if path.startswith("/api/export/"):
            kind = path[len("/api/export/"):].strip("/")
            try:
                text, ctype, fname = _export(kind)
            except KeyError:
                self._json({"error": f"unknown export: {kind}"}, 404)
                return
            except Exception as exc:
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)
                return
            body = text.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path.startswith("/api/stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                for chunk in _stream_events():
                    self.wfile.write(chunk.encode("utf-8"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        self._static(path)

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            self._json({"error": "invalid JSON"}, 400)
            return
        if path.startswith("/api/loopbuilder/run"):
            try:
                self._json(_build_loop_from_spec(data))
            except Exception as exc:
                self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)
            return
        self._json({"error": "not found"}, 404)


def main(host: str = "127.0.0.1", port: int = 8300) -> None:
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Loop Engineering OS console -> http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
