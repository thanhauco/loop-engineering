# Architecture

This repository is one idea — **make recovery its own loop** — implemented at
three escalating scopes, plus a web console. Everything is dependency-free Python
(standard library only) and fully tested.

```
              ┌──────────────────────────────────────────────────────────┐
              │                  loop-engineering repo                    │
              └──────────────────────────────────────────────────────────┘

   scope 1            scope 2                    scope 3            surface
 ┌──────────┐     ┌──────────────┐        ┌──────────────────┐  ┌──────────┐
 │   loop_  │     │   keystone   │        │     loop_os      │  │ console/ │
 │engineering│ ─▶ │ self-healing │  ─────▶ │ Agent Reliability│ ─▶│ dashboard│
 │ harness  │     │  agent OS    │        │    Platform      │  │  (web)   │
 └──────────┘     └──────────────┘        └──────────────────┘  └──────────┘
   trace/           run/guard/mend/          DSL/runtime/spans/    12 live
   checker/         ward/ledger/engine        taxonomy/replay/      views over
   repair/          + 5 subsystems            pipeline/platform     real data
   regression
```

---

## The core loop (shared by every scope)

Every layer implements the same shape: a failure becomes a permanent guard.

```
   ┌────────────┐   pass    ┌──────────────────────────────────────────┐
   │  agent run │ ────────▶ │ checker / guard suite (you must trust it) │
   └────────────┘           └───────────────┬──────────────────────────┘
         ▲                          fail     │
         │                                   ▼
         │                          ┌──────────────────┐
         │                          │ capture inputs   │
         │                          │ + trace          │
         │                          └────────┬─────────┘
         │                                   ▼
         │                          ┌──────────────────┐   still fails
         │              ┌────────── │ root cause       │ ◀────────────┐
         │              │           └────────┬─────────┘              │
         │              │                    ▼                        │
         │              │           ┌──────────────────┐              │
         │       human  │           │ propose fix      │              │
         │       approves           └────────┬─────────┘              │
         │              │                    ▼                        │
         │              │           ┌──────────────────┐              │
         │              └─────────▶ │ apply fix        │              │
         │                          └────────┬─────────┘              │
         │                                   ▼                        │
         │                          ┌──────────────────┐              │
         │                          │ replay EXACT     │ ─────────────┘
         │                          │ failing inputs   │
         │                          └────────┬─────────┘
         │                                   │ passes
         │                                   ▼
         │                          ┌──────────────────┐
         └───────────────────────── │ lock as          │
                                     │ regression/ward  │
                                     └──────────────────┘
```

---

## Scope 1 — `loop_engineering` (the harness)

The minimal self-repairing harness: run unattended, route failures into a debug
loop, lock each one in.

```
  Harness.run(stream)
        │
        ▼
   ┌─────────┐   Trace    ┌──────────┐  fail   ┌────────────┐
   │ runner  │ ─────────▶ │ Checker  │ ──────▶ │ RepairLoop │
   └─────────┘            │ Suite    │         └─────┬──────┘
                          └────┬─────┘               │ root cause → fix
                          pass │                     │ → rerun → test
                               ▼                     ▼
                            (done)            RegressionCheck added
                                                     │
                                                     ▼
                                                  Store (JSON)
```

Modules: `trace.py` `checker.py` `repair.py` `regression.py` `store.py` `harness.py`.

---

## Scope 2 — `keystone` (self-healing agent OS)

Same loop with richer vocabulary (run/guard/mend/ward/ledger/engine) plus five
subsystems that turn it into an operating system.

```
            ┌───────────────────────── SelfHealingOS ─────────────────────────┐
            │                                                                  │
   stream ─▶│  Engine ─▶ GuardSuite ─(fault)─▶ MendLoop ─▶ Ward ─▶ Ledger      │
            │     │           ▲                   │           │                │
            │     ▼           │                   ▼           ▼                │
            │  Observatory  Analyst          KnowledgeGraph  (durable)         │
            │ (cost/tokens) (RCA+patch)      (Neo4j-ready)                     │
            └──────────────────────────────────────────────────────────────────┘

   five subsystems
   ─────────────────────────────────────────────────────────────────────────
   Loop Runtime        Engine + WorkflowGraph (LangGraph-style, executable)
   Loop Observatory    Observatory + TraceSink (Opik-ready, vendor-neutral)
   Loop Repair Engine  MendLoop = root cause → patch → replay
   Loop Learning       LearningEngine + KnowledgeGraph (pattern mining,
                       auto-generated guards)
   Loop Evolution      EvolutionEngine (A/B prompts, architecture search)
```

### New in this batch (v2.1 features)

```
   keystone/export.py        wards  ─▶ runnable pytest │ CSV │ Cypher
   keystone/cli.py           `keystone check`  (CI: non-zero exit on regression)
                             `keystone export` (emit artifacts)
   keystone/sqlite_ledger.py durable history + ward-growth trends (SQLite)
   keystone/alerts.py        AlertEngine: cost budget, fault-rate, spikes,
                             hallucinations  ◀── reads Observatory metrics
   keystone/llm_analyst.py   LLMAnalyst: model explains, deterministic code
                             fixes (offline fallback, no SDK dependency)
```

```
  CI flow:
     pytest (unit)  +  keystone check --ledger .ks --driver pkg:fn
                              │
                              ▼
                    replays every ward; exit 1 if any regressed
```

---

## Scope 3 — `loop_os` (Agent Reliability Platform)

Fleet scale: *can 10,000 agents run unattended for 30 days?* Loops become data
(DAGs), runs become spans, faults get a 14-category taxonomy.

```
   LoopDefinition (DSL)            AgentReliabilityPlatform.run(stream)
   ───────────────────            ────────────────────────────────────
   name: coding_loop                  │
   planner → coder →                  ▼
   reviewer → evaluator      ┌───────────────────────────────────────┐
   failure: evaluator        │ for each incident:                    │
            → repair         │   classify (14-cat taxonomy)          │
        │                    │   replay (reproduce exactly)          │
        ▼                    │   RootCause→Patch→Replay→Eval→Regress  │
   LoopEngine (async)        │   → KnowledgeGraph                    │
   state machine +           └───────────────┬───────────────────────┘
   retries + checkpoints                     ▼
        │                          Observatory dashboard + Alerts
        ▼
   Tracer → span tree (OpenTelemetry-style)
```

Multi-agent repair pipeline:

```
  Trace ─▶ RootCauseAgent ─▶ PatchAgent ─▶ ReplayAgent ─▶ EvaluatorAgent
                                                              │
                                                              ▼
                                  KnowledgeGraph ◀── RegressionAgent
```

Modules: `dsl.py` `runtime.py` `spans.py` `taxonomy.py` `replay.py`
`repair_pipeline.py` `evaluator_factory.py` `observatory.py` `evolution.py`
`platform.py`.

---

## The console (web surface)

A zero-dependency dashboard (stdlib HTTP server + vanilla JS + inline SVG) over
the **real** platform. Every nav item is a live view; the "world" is computed
once by actually running the platform and ingesting a mock fleet corpus through
the genuine classifier + knowledge graph.

```
  Browser ──HTTP──▶ console/server.py ──▶ loop_os + keystone (real run)
     │                    │
     │   GET /api/view/<name>      12 views: overview, loops, traces,
     │   GET /api/overview         evaluations, failures, alerts, replay,
     │   GET /api/replay/<id>      repair, regression, kg, loopbuilder,
     │   GET /api/search?q=        prompt, agents, datasets, settings
     │   GET /api/export/<kind>    (pytest | csv | cypher)
     │   GET /api/stream  (SSE) ──▶ live incident-by-incident feed
     │   POST /api/loopbuilder/run ▶ execute a user-drawn DAG
     ▼
  Features: force-directed Knowledge Graph, server-side Replay (before/after),
  cost/fault Alerts, Loop Builder (drag a DAG, run it), global search,
  export buttons, range selector, light/dark theme.
```

Data flow for one view:

```
  click nav ─▶ fetch /api/view/X ─▶ RENDER[X](json) ─▶ DOM
                       │
                       └─ json built from the cached "world":
                          real census + ingested mock fleet
                          (44 incidents · 14 categories · 126 KG nodes)
```

---

## Layering (who depends on whom)

```
   console      ─────depends on────▶  loop_os, keystone, examples
   loop_os      ─────depends on────▶  keystone
   keystone     ─────depends on────▶  (stdlib only)
   loop_engineering ─────────────────  (stdlib only, standalone)
```

No third-party runtime dependencies anywhere. `pytest` is the only dev extra.
