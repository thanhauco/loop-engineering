# Changelog

All notable changes to this project are documented here. This project adheres to
[Semantic Versioning](https://semver.org/).

## [1.0.0] — 2026-06-09

First stable release. Two complete, dependency-free implementations of the
loop-engineering / self-healing-agent-loop pattern, both fully tested.

### `loop_engineering` — the self-repairing harness

- `Trace` / `Step` run capture (`trace.py`).
- `Checker` protocol + growing `CheckSuite` (`checker.py`).
- The repair loop: failure → root cause → fix → rerun → regression test (`repair.py`).
- `RegressionCheck` compiled from real failures (`regression.py`).
- JSON-backed `Store` for traces and regression cases (`store.py`).
- Unattended `Harness` that routes failures into the repair loop (`harness.py`).
- `webui/` — a zero-dependency dashboard over the real harness.

### `keystone` — the self-healing agent operating system

Core loop (`fault → diagnosis → mend → replay → ward`):

- `RunRecord` / `Step` (`run.py`), `Guard` / `GuardSuite` (`guard.py`).
- `Analyst` → `Diagnosis` (`diagnose.py`), `MendLoop` (`mend.py`).
- `Ward` compiled from real failures (`ward.py`), durable `Ledger` (`ledger.py`).
- Unattended `Engine` (`engine.py`).

All five architecture subsystems, implemented and tested:

- **Loop Runtime** — executable LangGraph-style `WorkflowGraph` (`graph.py`).
- **Loop Observatory** — cost/token/hallucination `Observatory` (`observe.py`) and a
  vendor-neutral `TraceSink` with an import-guarded `OpikSink` (`tracing.py`).
- **Loop Repair Engine** — `MendLoop` (RCA + patch + replay).
- **Loop Learning Engine** — `KnowledgeGraph` (Neo4j-ready Cypher, `knowledge.py`),
  pattern mining and auto-generated guards (`learning.py`).
- **Loop Evolution Engine** — A/B prompts and harness/architecture search (`evolution.py`).
- **Claude-style loop stack** — the eight-loop pipeline (`pipeline.py`).
- **Orchestrator** — `SelfHealingOS` composes every subsystem with live status (`os.py`).
- `studio/` — **Keystone Studio**, a framework-free web console with an animated loop ring.

### Examples

- `examples/run_demo.py` — the harness end to end.
- `examples/keystone_demo.py` — the Keystone core loop end to end.
- `examples/os_demo.py` — all five subsystems end to end.

### Docs & tooling

- `docs/ARCHITECTURE.md` — the full repair workflow, LangGraph graph, failure
  knowledge graph, Opik seam, Claude loop style, ultimate architecture, and the
  implemented subsystem status table.
- Packaging includes `loop_engineering`, `keystone`, `studio`, and `webui`.
- **38 tests**, no third-party runtime dependencies.

[1.0.0]: https://example.com/loop-engineering/releases/tag/v1.0.0
