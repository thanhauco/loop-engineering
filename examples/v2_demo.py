"""Loop Engineering OS v2 — the Agent Reliability Platform, end to end.

Run me:

    python -m examples.v2_demo

Exercises every v2 subsystem:
  Loop DSL            -> parse a loop into a DAG
  LoopEngine runtime  -> execute the DAG with spans, retries, checkpoints
  Failure taxonomy    -> classify faults into 14 categories
  Repair pipeline     -> RCA -> patch -> replay -> evaluate -> regression -> KG
  Replay engine       -> reproduce a failure exactly
  Evaluator factory   -> generate evaluators from real failures
  Agent observatory   -> the Datadog-for-agents dashboard
  Evolution system    -> architecture / prompt / workflow search
  Platform            -> "can it run unattended and heal itself?"
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from keystone import Ledger

from examples.slug_agent import CONFIG, SlugAnalyst, reset_config, slugify_agent

from loop_os import (
    AgentReliabilityPlatform,
    ArchitectureSearch,
    Candidate,
    EvaluatorFactory,
    FailureSample,
    LoopEngine,
    NodeResult,
    ReplayEngine,
    parse_loop,
)

LINE = "=" * 76


def banner(text: str) -> None:
    print(LINE)
    print(text)
    print(LINE)


def main() -> None:
    stream = [
        {"title": "Hello World"},
        {"title": "Café Mornings"},
        {"title": "Tom & Jerry"},
        {"title": "Crème & Sugar"},
        {"title": "Naïve Façade"},
        {"title": "Already-Fine"},
    ]

    # --- Loop DSL + runtime --------------------------------------------------
    banner("Loop DSL — a loop is a DAG")
    loop = parse_loop(
        """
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
    )
    print(f"loop {loop.name}: entry={loop.entry}, nodes={loop.nodes}")
    print(f"failure route: evaluator -> {loop.failure_target('evaluator')}")

    async def ok(state):
        return NodeResult(node=state.current, output="ok")

    async def fail_eval(state):
        return NodeResult(node=state.current, failed=True, fault="retrieval returned empty context")

    engine = LoopEngine({"planner": ok, "coder": ok, "reviewer": ok, "evaluator": fail_eval})
    run = engine.run(loop, task={"goal": "ship feature"})
    print(f"path: {' -> '.join(run.path)} | failed at: {run.fault_node}")
    print(f"spans: {[s.name for s in run.tracer.flatten()]}")

    # --- Agent Reliability Platform -----------------------------------------
    banner("Agent Reliability Platform — run unattended, heal itself")
    reset_config()
    ledger = Ledger(Path(tempfile.mkdtemp(prefix="loop-os-")))
    platform = AgentReliabilityPlatform(slugify_agent, SlugAnalyst(), ledger)
    report = platform.run(stream)
    print(report.summary())
    print(f"answers the question (unattended + self-healing): {report.answers_the_question()}")
    print()
    print("Failure taxonomy:")
    for cat, n in report.failure_taxonomy.items():
        print(f"  {cat}: {n}")
    print()
    print("Observatory dashboard:")
    for k, v in report.dashboard.items():
        print(f"  {k}: {v}")
    print()
    print(f"auto-generated evaluators: {report.generated_evaluators}")

    # --- Replay engine -------------------------------------------------------
    banner("Replay Engine — reproduce a failure exactly")
    reset_config()
    replay = ReplayEngine(slugify_agent)
    faulty = slugify_agent({"title": "Café Mornings"})
    replay.capture(faulty, context={"retrieved": []}, prompt="slugify: {title}")
    print(f"captured trace {faulty.run_id[:12]} | reproducible: {replay.is_reproducible(faulty.run_id)}")

    # --- Evaluator factory ---------------------------------------------------
    banner("Evaluator Factory — generate evaluators from failures")
    factory = EvaluatorFactory()
    gen = factory.create([
        FailureSample({"title": "Café Mornings"}, "invalid slug; offending chars: ['é']"),
        FailureSample({"title": "Naïve Façade"}, "invalid slug; offending chars: ['ï']"),
    ])
    print(f"generated: {gen.name} ({gen.rationale})")

    # --- Evolution: architecture search -------------------------------------
    banner("Evolution — architecture search (AutoML for agents)")

    def buggy(inputs):
        reset_config()
        return slugify_agent(inputs)

    def fixed(inputs):
        CONFIG["fold_accents"] = True
        CONFIG["expand_ampersand"] = True
        return slugify_agent(inputs)

    search = ArchitectureSearch()
    result = search.search(
        [Candidate("planner+executor (buggy)", buggy), Candidate("planner+critic+executor (fixed)", fixed)],
        stream,
    )
    print(result.summary())


if __name__ == "__main__":
    main()
