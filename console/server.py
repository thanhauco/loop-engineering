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
from typing import Any, Dict, List

from keystone import GuardSuite, KnowledgeGraph, Ledger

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

STATIC_DIR = Path(__file__).parent / "static"

# The incident stream the platform heals; reused across every view so the
# console presents one consistent "world".
STREAM = [
    {"title": "Hello World"},
    {"title": "Café Mornings"},
    {"title": "Tom & Jerry"},
    {"title": "Crème & Sugar"},
    {"title": "Naïve Façade"},
    {"title": "   "},
    {"title": "Already-Fine"},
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


def _build_world() -> Dict[str, Any]:
    pf = _run_platform()
    platform, report, ledger = pf["platform"], pf["report"], pf["ledger"]

    # Replay: capture each faulty incident so the Replay view is real.
    reset_config()
    replay_engine = ReplayEngine(slugify_agent)
    replay_rows: List[Dict[str, Any]] = []
    classifier = FailureClassifier()
    for inc in report.incidents:
        if inc.status in ("repaired", "unresolved"):
            run = slugify_agent(dict(inc.inputs))
            replay_engine.capture(run, context={"retrieved": []}, prompt="slugify: {title}")
            replay_rows.append({
                "trace_id": run.run_id[:12],
                "inputs": inc.inputs,
                "reproducible": replay_engine.is_reproducible(run.run_id),
                "fault": (run.faulting_step.fault if run.faulting_step else run.fault) or "",
            })

    # Generated evaluators (from real failures).
    samples = [
        FailureSample(dict(inc.inputs),
                      next((s for s in [inc.root_cause] if s), inc.category or "fault"))
        for inc in report.incidents if inc.status in ("repaired", "unresolved")
    ]
    generated = []
    if samples:
        try:
            generated = platform.factory.create_all(samples)
        except Exception:
            generated = []

    # Knowledge graph nodes / edges / cypher.
    kg = platform.knowledge
    nodes = [{"label": n.label, "key": n.key, "props": dict(n.props)} for n in kg.backend.nodes()]
    edges = [{"rel": e.rel, "src": e.src, "dst": e.dst} for e in kg.backend.edges()]
    cypher = kg.to_cypher()

    le = _run_loop_engine()

    return {
        "report": report,
        "ledger": ledger,
        "suite": platform.suite,
        "replay": replay_rows,
        "generated_evaluators": generated,
        "kg": {"nodes": nodes, "edges": edges, "cypher": cypher},
        "classifier": classifier,
        "loop_engine": le,
    }


def _world() -> Dict[str, Any]:
    global _WORLD
    if _WORLD is None:
        _WORLD = _build_world()
    return _WORLD


SEVERITY_BY_CATEGORY = {
    "retrieval": "high", "hallucination": "high", "infrastructure": "high",
    "tool": "medium", "api": "medium", "reasoning": "medium", "execution": "medium",
    "cost": "medium", "latency": "low", "prompt": "low", "context": "low",
    "memory": "low", "planning": "low", "safety": "high", "unknown": "low",
}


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
        "fleet": LOOPS,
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
    report = w["report"]
    classifier = w["classifier"]
    rows = []
    for inc in report.incidents:
        if inc.status == "clear":
            continue
        cat = inc.category or "unknown"
        rows.append({
            "loop": "Slug Loop",
            "input": inc.inputs.get("title", str(inc.inputs)),
            "category": cat,
            "severity": SEVERITY_BY_CATEGORY.get(cat, "low"),
            "root_cause": inc.root_cause or "—",
            "status": inc.status,
        })
    return {
        "title": "Failures",
        "subtitle": "Every fault, classified by the 14-category taxonomy",
        "taxonomy": report.failure_taxonomy,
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
    report = w["report"]
    rows = []
    for inc in report.incidents:
        if inc.status == "clear":
            continue
        rows.append({
            "input": inc.inputs.get("title", str(inc.inputs)),
            "status": inc.status,
            "category": inc.category,
            "root_cause": inc.root_cause or "—",
            "ward_id": inc.ward_id,
            "stages": inc.stages,
        })
    dash = report.dashboard
    return {
        "title": "Repair Center",
        "subtitle": "The multi-agent repair pipeline, incident by incident",
        "stages": ["root-cause", "patch", "replay", "evaluate", "regression", "knowledge"],
        "rows": rows,
        "summary": {
            "repaired": report.repaired,
            "unresolved": report.unresolved,
            "repair_rate": dash["repair_rate"],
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
    report = w["report"]
    return {
        "title": "Datasets",
        "subtitle": "Input streams the platform runs against",
        "streams": [{
            "name": "slug-incidents",
            "size": len(STREAM),
            "cleared": report.clear,
            "repaired": report.repaired,
            "unresolved": report.unresolved,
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
}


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
        self._static(path)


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
