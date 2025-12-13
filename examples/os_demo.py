"""Self-Healing Agent OS — every subsystem from the architecture, end to end.

Run me:

    python -m examples.os_demo

This drives all five subsystems on one stream:
  Runtime + Repair (Engine + MendLoop) -> faults mend themselves
  Observatory                          -> cost / token / fault-rate telemetry
  Knowledge Graph                      -> causal chains, Neo4j-ready Cypher
  Learning Engine                      -> mined patterns + auto-generated guards
  Evolution Engine                     -> A/B between a buggy and a fixed variant
  LangGraph Workflow                   -> the workflow graph, executed
  Claude Loop Stack                    -> the eight-loop pipeline
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from keystone import (
    Engine,
    EvolutionEngine,
    GuardSuite,
    KnowledgeGraph,
    Ledger,
    LearningEngine,
    LoopStack,
    MemorySink,
    MendLoop,
    Observatory,
    SelfHealingOS,
    Variant,
    build_repair_workflow,
)

from examples.slug_agent import (
    CONFIG,
    SlugAnalyst,
    reset_config,
    slugify_agent,
)

LINE = "=" * 74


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

    # --- Self-Healing OS: Runtime + Observatory + Repair + Learning + Knowledge
    banner("Self-Healing Agent OS — Ultimate Architecture")
    reset_config()
    workdir = Path(tempfile.mkdtemp(prefix="keystone-os-"))
    sink = MemorySink()
    os_ = SelfHealingOS(
        driver=slugify_agent,
        analyst=SlugAnalyst(),
        ledger=Ledger(workdir),
        sink=sink,
        observatory=Observatory(usd_per_1k_tokens=0.002),
        knowledge=KnowledgeGraph(),
    )
    report = os_.run(stream)
    print(report.summary())
    print(f"trace events captured: {len(sink.events)}")
    print()
    print("Subsystem status:")
    for name, status in os_.subsystems().items():
        print(f"  - {name}: {status['component']} -> {status['detail']}")

    # --- Knowledge Graph: causal chains as Neo4j-ready Cypher
    banner("Failure Knowledge Graph (Neo4j-ready Cypher)")
    for stmt in os_.knowledge.to_cypher()[:6]:
        print("  " + stmt)
    print(f"  ... {len(os_.knowledge.to_cypher())} statements total")

    # --- Learning Engine: mine patterns + auto-generate guards
    banner("Loop Learning Engine — patterns + auto-generated guards")
    learning = LearningEngine(os_.ledger, os_.knowledge)
    learning.ingest()
    auto_guards = learning.generate_guards()
    print(f"auto-generated guards: {[g.name for g in auto_guards]}")
    for p in learning.mine_patterns(min_count=1):
        print(f"  pattern x{p.count}: {p.root_cause}")

    # --- Evolution Engine: A/B a buggy variant vs a fixed one
    banner("Loop Evolution Engine — A/B + harness search")

    def buggy_driver(inputs):
        reset_config()  # accents + ampersands stay broken
        return slugify_agent(inputs)

    def fixed_driver(inputs):
        CONFIG["fold_accents"] = True
        CONFIG["expand_ampersand"] = True
        return slugify_agent(inputs)

    evo = EvolutionEngine()
    result = evo.ab_test(
        Variant("buggy", buggy_driver),
        Variant("fixed", fixed_driver),
        stream,
    )
    print(result.summary())

    # --- LangGraph workflow: execute the graph for one faulty input
    banner("LangGraph Workflow — executed")
    reset_config()
    suite = GuardSuite()
    ledger2 = Ledger(Path(tempfile.mkdtemp(prefix="keystone-wf-")))
    mend = MendLoop(slugify_agent, SlugAnalyst(), suite, ledger2)
    engine = Engine(slugify_agent, suite, ledger2, mend)
    wf = build_repair_workflow(engine, mend)
    state = wf.run({"inputs": {"title": "Café Mornings"}})
    print(f"trail: {' -> '.join(state['trail'])}")
    print(f"outcome: {state.get('outcome')} | ward: {state.get('ward')}")

    # --- Claude loop stack: eight loops for one input
    banner("Claude Loop Style — eight-loop stack")
    reset_config()
    suite3 = GuardSuite()
    ledger3 = Ledger(Path(tempfile.mkdtemp(prefix="keystone-stack-")))
    mend3 = MendLoop(slugify_agent, SlugAnalyst(), suite3, ledger3)
    engine3 = Engine(slugify_agent, suite3, ledger3, mend3)
    stack = LoopStack(engine3, mend3, KnowledgeGraph())
    ctx = stack.run({"title": "Tom & Jerry"})
    for note in ctx.notes:
        print(f"  {note}")


if __name__ == "__main__":
    main()
