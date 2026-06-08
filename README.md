# loop-engineering

A reference implementation of **loop engineering** and the **self-repairing agent harness** pattern.

> everyone's saying the same thing this week. you don't prompt agents anymore, you design loops that prompt them.

Loop engineering takes you off prompting, off curating context, off babysitting a single run.
It does **not** take you off debugging. It moves the debugging somewhere worse: into runs you
were never watching, with far too much of it to read through by hand.

A loop running unattended is also a loop failing unattended. You can only walk away from a loop
if you trust the thing checking it. This repo builds that checker **from your real failures**
instead of guessing at it up front.

## The idea

Make debugging its own loop:

```
failure  ->  root cause  ->  proposed fix  ->  rerun against the exact inputs that broke  ->  regression test
```

Every break you debug makes the loop a little harder to break next time.

```
                 trace        fail
   ┌──────────┐ ──────▶ ╱╲ ──────▶ ┌──────────────────┐
   │ Agent run│        ╱  ╲        │ Capture trace +  │
   │          │◀────── ╲  ╱        │ inputs           │
   └──────────┘  pass   ╲╱ Checker └────────┬─────────┘
        ▲                                    │
        │                                    ▼
        │                          ┌──────────────────┐
        │                          │ Root-cause       │◀────────┐
        │                          │ analysis         │         │
        │                          └────────┬─────────┘         │
        │                                   │                   │
        │                                   ▼                   │
        │                          ┌──────────────────┐         │
        │                          │ Propose diff     │         │ still fails
        │                          └────────┬─────────┘         │
        │                            human  │ approves          │
        │                                   ▼                   │
        │                          ┌──────────────────┐         │
        │                          │ Apply fix        │         │
        │                          └────────┬─────────┘         │
        │                                   │                   │
        │                                   ▼                   │
        │                          ┌──────────────────┐         │
        │                          │ Rerun exact      │ ────────┘
        │                          │ failing inputs   │
        │                          └────────┬─────────┘
        │                                   │ passes
        │                                   ▼
        │                          ┌──────────────────┐
        └───────────────────────── │ Lock as          │
                                    │ regression test  │
                                    └──────────────────┘
```

## What's here

| Module | Responsibility |
| --- | --- |
| `loop_engineering/harness.py` | The unattended run loop with a pluggable checker. |
| `loop_engineering/trace.py` | Captures every step, input, and output of a run. |
| `loop_engineering/checker.py` | The `Checker` protocol + a growing suite of checks. |
| `loop_engineering/repair.py` | The debug loop: root cause -> proposed fix -> rerun -> regression test. |
| `loop_engineering/regression.py` | Turns a debugged failure into a permanent test. |
| `loop_engineering/store.py` | Persists traces and regression cases to disk. |
| `examples/flaky_extractor.py` | A runnable agent that fails in realistic ways. |
| `examples/run_demo.py` | Drives the whole loop end to end. |
| `webui/server.py` | A zero-dependency web dashboard over the real harness. |

## Quick start

Run the loop in your terminal:

```bash
python -m examples.run_demo
```

Or open the dashboard and watch it happen in the browser:

```bash
python -m webui.server
# then open http://localhost:8000
```

Run the tests:

```bash
python -m pytest
```

## Dashboard

A modern, framework-free UI (Python stdlib server + a single-page frontend, no
`pip install` required) that drives the **real** harness over a stream you type
in, then visualizes the whole loop:

- per-run cards showing each captured step, color-coded pass / repaired / unresolved
- for every repair: root cause, the proposed fix, the rerun result, and the
  regression case it gets locked into
- the **checker suite growing live** as failures are debugged
- the regression cases accumulating on disk

The loop diagram on the left animates through `run -> check -> root cause -> fix
-> rerun -> regression test` on each run. Tip: `Ctrl/Cmd + Enter` in the input
box runs the harness.

## Why this shape

The leverage point moved from *prompting* to *designing loops*. One job survives every layer
you stack up (prompt, context, harness, loop): **closing the loop on failure.** This codebase
is structured so that the only thing a human does is approve a diff. Everything else — capturing
the failing inputs, re-running them, and locking them out for good — is automated.

---

## Keystone — the standalone, vendor-neutral version

`keystone/` is a second, self-contained implementation of the same idea with its
own identity and vocabulary, depending on no external service. Recovery becomes
its own loop:

```
fault  ->  diagnosis  ->  mend  ->  replay the exact inputs  ->  ward
```

Every fault you mend becomes a **ward** — a guard compiled from a real failure —
so the loop grows harder to break the longer it runs.

| Module | Responsibility |
| --- | --- |
| `keystone/run.py` | Captures every run (`RunRecord`, `Step`). |
| `keystone/guard.py` | The `Guard` protocol + a growing `GuardSuite`. |
| `keystone/diagnose.py` | The `Analyst` that reads a fault and proposes a mend. |
| `keystone/mend.py` | The mend loop: fault -> diagnosis -> mend -> replay -> ward. |
| `keystone/ward.py` | Compiles a mended fault into a permanent guard. |
| `keystone/ledger.py` | Durable JSON memory of runs and wards. |
| `keystone/engine.py` | Runs the agent unattended, routes faults to the mend loop. |
| `examples/slug_agent.py` | A runnable agent that faults in realistic ways. |
| `examples/keystone_demo.py` | Drives the whole loop end to end. |
| `studio/server.py` | **Keystone Studio** — a beautiful, framework-free web console. |

### The Self-Healing Agent OS (all five subsystems, implemented)

On top of the core loop, Keystone ships the full architecture from
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) as working, tested code:

| Subsystem | Module | What it does |
| --- | --- | --- |
| Loop Runtime | `keystone/graph.py` | LangGraph-style `WorkflowGraph` you can execute. |
| Loop Observatory | `keystone/observe.py`, `keystone/tracing.py` | Cost/token/hallucination metrics + a vendor-neutral `TraceSink` (Opik-ready). |
| Loop Repair Engine | `keystone/mend.py` | RCA + patch + replay. |
| Loop Learning Engine | `keystone/learning.py`, `keystone/knowledge.py` | Failure knowledge graph (Neo4j-ready), pattern mining, auto-generated guards. |
| Loop Evolution Engine | `keystone/evolution.py` | A/B prompts + harness/architecture search. |
| Claude-style loop stack | `keystone/pipeline.py` | The eight-loop pipeline. |
| Orchestrator | `keystone/os.py` | `SelfHealingOS` composes them; `subsystems()` reports live status. |

Run it:

```bash
python -m examples.keystone_demo     # core loop, terminal
python -m examples.os_demo           # all five subsystems, end to end
python -m studio.server              # then open http://localhost:8200
```

**Keystone Studio** renders the loop as an animated ring (`run -> guard ->
diagnose -> mend -> replay -> ward`), with per-run cards, a live-growing guard
suite, and the ward ledger — all driving the real engine. See
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full repair workflow,
knowledge-graph model, and the self-healing agent operating system.

---

## Loop Engineering OS v2 — Agent Reliability Platform

The [loop_os](loop_os) package takes the idea to fleet scale: not *"can an agent
complete a task?"* but **"can 10,000 agents run for 30 days without human
supervision?"** It implements the reliability, observability, and evolution
layers as real, tested code on top of Keystone.

| Subsystem | Module | What it does |
| --- | --- | --- |
| Loop DSL | `loop_os/dsl.py` | Loops as data; `parse_loop` builds a DAG. |
| Loop runtime | `loop_os/runtime.py` | Async `LoopEngine` state machine + retries + checkpoints. |
| Spans | `loop_os/spans.py` | OpenTelemetry-style nested tracing. |
| Failure taxonomy | `loop_os/taxonomy.py` | 14 categories + classifier. |
| Repair pipeline | `loop_os/repair_pipeline.py` | RCA → patch → replay → eval → regression → KG. |
| Replay engine | `loop_os/replay.py` | Reproduce a failure exactly. |
| Evaluator factory | `loop_os/evaluator_factory.py` | Generate evaluators from real failures. |
| Observatory | `loop_os/observatory.py` | Datadog-for-agents dashboard metrics. |
| Evolution | `loop_os/evolution.py` | Architecture / prompt / workflow search (AutoML for agents). |
| Platform | `loop_os/platform.py` | `AgentReliabilityPlatform` — runs unattended and heals itself. |

```bash
python -m examples.v2_demo     # every v2 subsystem, end to end
```

`AgentReliabilityPlatform.run(stream)` answers the endgame question — *can my AI
system run unattended, detect its own failures, explain, repair, test, and become
more reliable after every incident?* — and `answers_the_question()` is `True`
only when the whole fleet ran unattended and every incident was resolved. See
[docs/V2.md](docs/V2.md).

### The console (mission-control dashboard)

[console/](console) is a production-style dark dashboard — sidebar navigation,
live stat cards with sparklines, a stacked loop-runs-over-time chart, failure
taxonomy donut, repair-system gauge, top loops, recent failures, an agent system
timeline, and an active-loops table — all rendered with vanilla JS + inline SVG
(no frameworks, no build step) and **backed by the real `loop_os` platform**:

```bash
python -m console.server        # then open http://localhost:8300
```

![Loop Engineering OS console — Overview](docs/images/console-overview.png)

Every nav item is a live view driven by real subsystem data. A few highlights:

| Failures — 14-category taxonomy | Repair Center — multi-agent pipeline |
| --- | --- |
| ![Failures](docs/images/console-failures.png) | ![Repair Center](docs/images/console-repair.png) |

| Knowledge Graph — Neo4j-ready | Agents — loop & repair |
| --- | --- |
| ![Knowledge Graph](docs/images/console-knowledge-graph.png) | ![Agents](docs/images/console-agents.png) |

The fleet data is ingested through the **real** pipeline: every mock fault is
classified by the actual `FailureClassifier`, and repaired incidents are recorded
in a real `KnowledgeGraph` (with generated Cypher) and ledger — so the
categories, wards, and graph you see are genuinely computed, not hard-coded.

The console is a real control surface — every link, button, and view works:

- **Go Live (SSE)** — streams the platform run incident-by-incident into the timeline.
- **Interactive Knowledge Graph** — force-directed SVG of `Failure → RootCause → Patch → RegressionTest`.
- **Replay Center** — the *Replay* button re-runs a captured trace server-side and shows the before/after.
- **Loop Builder** — drag nodes from the palette to compose a DAG, then run it through the real `LoopEngine`.
- **Alerts** — cost-budget, fault-rate, token-spike, and hallucination alerts from the `Observatory`.
- **Export** — download the wards as a runnable **pytest** suite, **CSV**, or **Cypher**.
- **Global search** — the ⌘K box queries incidents, wards, and traces.
- **Per-loop drill-down** — click any loop in the fleet table for its health, taxonomy, and incidents.
- **Range selector + light/dark theme** toggle.

## CLI & CI integration

Keystone ships a CLI so your regression net runs in CI with nothing but `pytest`:

```bash
# Fail the build if any debugged failure regressed:
keystone check  --ledger .keystone --driver examples.slug_agent:slugify_agent \
                --reset examples.slug_agent:reset_config

# Emit portable artifacts from the accumulated wards:
keystone export --ledger .keystone --pytest tests/test_wards.py --csv wards.csv --cypher graph.cypher
```

`keystone check` replays every stored ward and exits non-zero on regression.
`keystone export` turns wards into a **runnable pytest suite** (each test locks in
one real failure), a **CSV**, and **Neo4j Cypher**.

## More backend capabilities

| Capability | Module | What it gives you |
| --- | --- | --- |
| Durable history | `keystone/sqlite_ledger.py` | `SQLiteLedger` — ledger-compatible store + ward-growth trends that survive restarts. |
| Alerts | `keystone/alerts.py` | `AlertEngine` — cost budgets, fault-rate thresholds, token-spike anomalies, hallucination flags. |
| Model-backed analyst | `keystone/llm_analyst.py` | `LLMAnalyst` — plug any `complete(prompt) -> str`; the model *explains*, deterministic code *fixes*; offline fallback so CI never needs a key. |
| Export | `keystone/export.py` | `wards_to_pytest` / `wards_to_csv` / `graph_to_cypher`. |
| Live Neo4j | `keystone/knowledge.py` | `Neo4jGraph.connect(uri, user, pw)` writes the failure graph to a real Neo4j (optional `pip install loop-engineering[neo4j]`). |
| Live Opik | `keystone/tracing.py` | `OpikSink.connect(project_name=...)` ships run/fault/mend events to Comet Opik (optional `pip install loop-engineering[opik]`). |

See [ARCHITECTURE.md](ARCHITECTURE.md) for ASCII diagrams of the whole stack.

## License

Apache-2.0. See [LICENSE](LICENSE).
