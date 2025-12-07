# Keystone — Agent Repair Workflow & Architecture

This document maps the **self-healing agent loop** to a concrete, staged
workflow and sketches where Keystone goes next. Keystone's vocabulary lines up
with the generic stages like this:

| Generic stage        | Keystone term                              |
| -------------------- | ------------------------------------------ |
| Trace / run capture  | `RunRecord` ([run.py](../keystone/run.py)) |
| Evaluator / checker  | `Guard` / `GuardSuite` ([guard.py](../keystone/guard.py)) |
| Root-cause + patch   | `Analyst` → `Diagnosis` ([diagnose.py](../keystone/diagnose.py)) |
| Replay + validate    | `MendLoop` ([mend.py](../keystone/mend.py)) |
| Regression test      | `Ward` ([ward.py](../keystone/ward.py))    |
| Knowledge base       | `Ledger` ([ledger.py](../keystone/ledger.py)) |

---

# Agent Repair Workflow

## Step 1 — Production loop fails

```python
result = loop.run(task)

if result.failed:
    trigger_repair_pipeline()
```

Keystone equivalent:

```python
result = engine.run_one(task)

if not result.ok:
    # the engine does not page you — it hands the run to the mend loop
    mend_loop.mend(result.run)
```

---

## Step 2 — Root Cause Agent

Input:

```json
{
  "task": "Generate SQL",
  "prompt": "...",
  "output": "...",
  "error": "column not found"
}
```

Output:

```json
{
  "root_cause": "schema mismatch"
}
```

In Keystone this is the `Analyst` reading a faulted `RunRecord` and returning a
`Diagnosis`:

```json
{
  "task": "slugify title",
  "inputs": { "title": "Café Mornings" },
  "output": "café-mornings",
  "fault": "invalid slug; offending chars: ['é']"
}
```

```json
{ "root_cause": "accented characters reached the slug because fold_accents was off" }
```

---

## Step 3 — Repair Agent

```python
class RepairAgent:

    def propose_fix(self, trace):
        return llm.invoke(
            repair_prompt(trace)
        )
```

Output (a diff):

```diff
- SELECT user_name
+ SELECT username
```

Keystone's `Analyst.diagnose` returns a `Diagnosis` carrying an `apply` callable
(the accepted change) plus the expectation the replay must satisfy:

```python
class Analyst:
    def diagnose(self, run, faults):
        return Diagnosis(
            root_cause="accents survived into the slug",
            mend_summary="enable fold_accents in the transform step",
            apply=lambda: CONFIG.__setitem__("fold_accents", True),
            expectation={"slug": expected_slug(run)},
        )
```

```diff
- text = title.lower()
+ text = title.lower().translate(FOLD_ACCENTS)
```

---

## Step 4 — Replay Agent

```python
def replay(trace):
    return loop.run(trace.input)
```

Keystone replays the **exact** inputs that broke — never a paraphrase:

```python
def replay(run):
    return driver(dict(run.inputs))
```

---

## Step 5 — Evaluator

```python
score = evaluator.score(replay_output)

if score > threshold:
    approve_fix()
```

Keystone's evaluator is the `GuardSuite`: the fix is approved only when **every**
guard clears the replay.

```python
remaining = suite.faults(replay_run)

if not remaining:        # every guard clears
    freeze_ward()        # approve the fix
```

---

## Step 6 — Regression Generator

Creates:

```python
def test_username_query():
    output = agent.run(sample_input)
    assert output.success
```

Keystone freezes the mended fault into a **ward** — a guard compiled from the
real failure that locks it out for good:

```python
def test_cafe_mornings_slug():
    reset_config()                       # start from the broken state
    run = slugify_agent({"title": "Café Mornings"})
    assert not suite.faults(run)         # the ward catches any regression
```

---

# LangGraph Workflow

> **Implemented** as an executable graph engine in
> [keystone/graph.py](../keystone/graph.py) — `WorkflowGraph` +
> `build_repair_workflow`. Run it via [examples/os_demo.py](../examples/os_demo.py).

```
Task
 │
 ▼
Planner
 │
 ▼
Executor
 │
 ▼
Evaluator
 │
 ├─────────────── Success
 │
 ▼
Failure
 │
 ▼
Root Cause Agent
 │
 ▼
Repair Agent
 │
 ▼
Replay Agent
 │
 ▼
Validation Agent
 │
 ▼
Regression Generator
 │
 ▼
Knowledge Base
```

Keystone maps onto this graph directly: `Executor` → `RunRecord`, `Evaluator` /
`Validation Agent` → `GuardSuite`, `Root Cause`+`Repair` → `Analyst`/`Diagnosis`,
`Replay` → `MendLoop` driver, `Regression Generator` → `Ward`, `Knowledge Base`
→ `Ledger`.

---

# Failure Knowledge Graph

> **Implemented** in [keystone/knowledge.py](../keystone/knowledge.py) —
> `KnowledgeGraph` with an `InMemoryGraph` default and a `Neo4jGraph` backend
> that emits the exact Cypher below (no `neo4j` hard dependency).

Store every failure.

Neo4j:

```
Failure
   │
caused_by
   │
Root Cause
   │
fixed_by
   │
Patch
   │
validated_by
   │
Regression Test
```

Example:

```
(Failure)-[:CAUSED_BY]->(RootCause)-[:FIXED_BY]->(Patch)-[:VALIDATED_BY]->(RegressionTest)
```

Keystone's `Ledger` already records the flat version of this chain in
[wards.json](../keystone/ledger.py); a graph backend (Neo4j) is a drop-in for the
`Ledger` interface (`record_run`, `add_ward`, `load_wards`).

---

# Opik Integration (optional, vendor-neutral)

> **Implemented** as a pluggable seam in [keystone/tracing.py](../keystone/tracing.py):
> `TraceSink` protocol with `MemorySink`/`FanoutSink` defaults and an
> import-guarded `OpikSink` adapter. Keystone never imports `opik` itself.

The original article references [Opik](https://www.comet.com/site/products/opik/).
Keystone depends on **no** external service, but the `Analyst` and `Ledger` are
protocols, so a tracing platform like Opik can be wired in behind them:

```
Trace Collection
       │
       ▼
Failure Detection
       │
       ▼
Root Cause Agent
       │
       ▼
Patch Generation
       │
       ▼
Replay
       │
       ▼
Regression Tests
```

Nothing in the core depends on a specific vendor — the loop is the product.

---

# Claude Loop Style

> **Implemented** in [keystone/pipeline.py](../keystone/pipeline.py) —
> `LoopStack` runs all eight loops over a shared `LoopContext`.

Inspired by [Anthropic Claude Code](https://www.anthropic.com/claude-code)
workflows — recovery is just one loop in a stack of specialized loops:

```
Loop #1   Code Generation
Loop #2   Code Review
Loop #3   Security Review
Loop #4   Performance Review
Loop #5   Test Generation
Loop #6   Failure Repair      ← Keystone's MendLoop
Loop #7   Regression Creation ← Keystone's Ward
Loop #8   Knowledge Update    ← Keystone's Ledger
```

Keystone owns loops #6–#8 today and exposes clean seams for the rest.

---

# Ultimate Architecture

> **Implemented** in [keystone/os.py](../keystone/os.py) — `SelfHealingOS`
> composes every subsystem and `subsystems()` reports their live status.

```
                    Human
                      │
                      ▼
              Goal Definition
                      │
                      ▼
                Planner Loop
                      │
                      ▼
                Execution Loop
                      │
                      ▼
                Evaluation Loop
                      │
                      ▼
               Failure Detected
                      │
                      ▼
             Root Cause Loop
                      │
                      ▼
                Repair Loop
                      │
                      ▼
               Replay Loop
                      │
                      ▼
             Validation Loop
                      │
                      ▼
            Regression Loop
                      │
                      ▼
             Knowledge Loop
                      │
                      ▼
            Future Runs Improve
```

The only human action is **Goal Definition** (and accepting a proposed mend).
Everything from *Failure Detected* down is what Keystone automates today.

---

# What I'd Add Beyond Opik

If I were building this in 2026, I'd extend the concept into five autonomous
subsystems:

1. **Loop Runtime**
   - LangGraph
   - Temporal
   - Durable execution

2. **Loop Observatory**
   - Traces
   - Cost analysis
   - Token analysis
   - Hallucination detection

3. **Loop Repair Engine**
   - RCA agent
   - Patch agent
   - Replay agent

4. **Loop Learning Engine**
   - Failure knowledge graph
   - Pattern mining
   - Automatic evaluator generation

5. **Loop Evolution Engine**
   - A/B prompts
   - Harness optimization
   - Agent architecture search
   - Self-improving workflows

This turns "Loop Engineering" from a workflow automation concept into a complete
**Self-Healing Agent Operating System**, where every failure becomes training
data for future reliability improvements.

All five subsystems are **implemented and tested** (not just diagrammed):

| Subsystem            | Implementation                                              | Status |
| -------------------- | ---------------------------------------------------------- | ------ |
| Loop Runtime         | `Engine` + `WorkflowGraph` ([engine.py](../keystone/engine.py), [graph.py](../keystone/graph.py)) | ✅ shipped |
| Loop Observatory     | `Observatory` ([observe.py](../keystone/observe.py)) + `TraceSink` ([tracing.py](../keystone/tracing.py)) | ✅ shipped |
| Loop Repair Engine   | `MendLoop` ([mend.py](../keystone/mend.py)) = RCA + patch + replay | ✅ shipped |
| Loop Learning Engine | `LearningEngine` + `KnowledgeGraph` ([learning.py](../keystone/learning.py), [knowledge.py](../keystone/knowledge.py)) | ✅ shipped |
| Loop Evolution Engine| `EvolutionEngine` ([evolution.py](../keystone/evolution.py)) — A/B + search | ✅ shipped |

Run the whole thing end to end:

```bash
python -m examples.os_demo     # exercises all five subsystems
python -m pytest               # 38 tests, incl. every subsystem
```
