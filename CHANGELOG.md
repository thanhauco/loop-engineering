# Changelog

All notable changes to this project are documented here. This project adheres to
[Semantic Versioning](https://semver.org/).

## [2.2.0] — 2026-06-09

Live backends and per-loop drill-down.

### Added

- `Neo4jGraph.connect(uri, user, password)` — write the failure knowledge graph
  to a real Neo4j database (import-guarded; optional `[neo4j]` extra).
- `OpikSink.connect(project_name=...)` — ship run/fault/mend events to Comet Opik
  (import-guarded; optional `[opik]` extra).
- Console **per-loop drill-down**: `/api/loop/<name>` + clickable fleet rows show a
  loop's health, failure taxonomy, and incidents.
- +6 tests (now 94), covering the connect guards and the drill-down.

## [2.1.0] — 2026-06-09

A batch of capabilities across the backend, a CLI, and the console.

### Added — keystone

- `keystone/export.py` — `wards_to_pytest` (runnable regression suite), `wards_to_csv`, `graph_to_cypher`.
- `keystone/cli.py` + `python -m keystone` — `check` (CI: non-zero exit on regression) and `export` commands; `keystone` console script.
- `keystone/sqlite_ledger.py` — `SQLiteLedger`, a durable ledger-compatible store with ward-growth trends.
- `keystone/alerts.py` — `AlertEngine`/`Alert`: cost-budget, fault-rate, token-spike anomaly, and hallucination alerts over the `Observatory`.
- `keystone/llm_analyst.py` — `LLMAnalyst`: a model-backed analyst seam (model explains, deterministic code fixes) with an offline fallback and no SDK dependency.

### Added — console

- Live **SSE** stream (`/api/stream`) wired to a "Go Live" button.
- Server-side **Replay** endpoint + button (before/after).
- Interactive **force-directed Knowledge Graph** (SVG).
- **Loop Builder** visual DAG editor (`POST /api/loopbuilder/run`).
- **Alerts** view and **Loop Builder** view.
- **Export** buttons (pytest / CSV / Cypher) and global **search** (`/api/search`).
- Range selector, working cross-view links, and a light/dark **theme** toggle.

### Tests

- +29 tests (now 88): `tests/test_features_v21.py`, `tests/test_console.py`.

## [2.0.0] — 2026-06-09

**Loop Engineering OS v2 — an Agent Reliability Platform.** A new `loop_os`
package implements the reliability/observability/evolution layers on top of
Keystone, fully runnable and tested (no third-party runtime dependencies).

### `loop_os` — the v2 platform

- **Loop DSL** (`dsl.py`) — loops as data; `parse_loop` builds a `LoopDefinition` DAG.
- **Loop runtime** (`runtime.py`) — async `LoopEngine` state machine with retries,
  checkpointing, and span-traced node execution; routes node failures to repair.
- **OpenTelemetry-style spans** (`spans.py`) — nested `Tracer`/`Span` trees.
- **Failure taxonomy** (`taxonomy.py`) — 14 categories + keyword `FailureClassifier`.
- **Multi-agent repair pipeline** (`repair_pipeline.py`) — explicit
  RootCause → Patch → Replay → Evaluator → Regression agents + knowledge graph.
- **Replay engine** (`replay.py`) — capture inputs/context/memory/tools/prompt and
  replay a failure exactly; `is_reproducible`.
- **Evaluator factory** (`evaluator_factory.py`) — generate guards from real failures.
- **Agent observatory** (`observatory.py`) — Datadog-for-agents dashboard metrics.
- **Evolution system** (`evolution.py`) — `ArchitectureSearch`, `PromptEvolution`,
  `WorkflowEvolution` (AutoML for agents).
- **Agent Reliability Platform** (`platform.py`) — orchestrates everything;
  `answers_the_question()` is `True` only when a fleet runs unattended and every
  incident is resolved.

### Added

- `examples/v2_demo.py` — exercises every v2 subsystem end to end.
- `docs/V2.md` — the v2 architecture, repository shape, and tech-stack mapping.
- Packaging now includes `loop_os`; **59 tests** total.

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

[2.0.0]: https://example.com/loop-engineering/releases/tag/v2.0.0
[1.0.0]: https://example.com/loop-engineering/releases/tag/v1.0.0
