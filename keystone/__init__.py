"""Keystone — the loop that closes itself.

An original framework for *self-healing* agent loops. The premise is simple:
an autonomous loop that fails autonomously is worse than no loop at all, because
the failures pile up in runs nobody is watching. Keystone makes the recovery
itself a loop:

    fault -> diagnosis -> mend -> replay the exact inputs -> ward

Every fault you mend becomes a **ward** — a permanent guard compiled from a real
failure — so the loop grows harder to break the longer it runs.

Vocabulary
----------
- :class:`~keystone.run.RunRecord`   one observed execution of the agent
- :class:`~keystone.guard.Guard`     a judgement you must trust before you leave
- :class:`~keystone.diagnose.Analyst` reads a faulty run, proposes a mend
- :class:`~keystone.mend.MendLoop`    fault -> diagnosis -> mend -> replay -> ward
- :class:`~keystone.ward.Ward`        a guard compiled from one real failure
- :class:`~keystone.ledger.Ledger`    durable memory of runs and wards
- :class:`~keystone.engine.Engine`    runs the agent unattended, mends faults

Subsystems (the self-healing agent operating system)
----------------------------------------------------
- :class:`~keystone.graph.WorkflowGraph`   LangGraph-style executable workflow
- :class:`~keystone.knowledge.KnowledgeGraph` failure knowledge graph (Neo4j-ready)
- :class:`~keystone.tracing.TraceSink`     vendor-neutral tracing seam (Opik-ready)
- :class:`~keystone.observe.Observatory`   cost / token / hallucination analysis
- :class:`~keystone.learning.LearningEngine` pattern mining + auto-generated guards
- :class:`~keystone.evolution.EvolutionEngine` A/B prompts + harness/arch search
- :class:`~keystone.pipeline.LoopStack`    the Claude-style eight-loop stack
- :class:`~keystone.os.SelfHealingOS`      composes all five subsystems
"""

from .diagnose import Analyst, Diagnosis
from .engine import Engine, EngineReport, RunReport
from .evolution import EvolutionEngine, EvolutionResult, Score, Variant
from .graph import END, WorkflowGraph, build_repair_workflow
from .guard import Guard, GuardSuite, NoFaultGuard, PredicateGuard, Verdict
from .knowledge import Edge, InMemoryGraph, KnowledgeGraph, Neo4jGraph, Node
from .learning import LearningEngine, Pattern
from .ledger import Ledger, WardCase
from .mend import MendLoop, MendOutcome, always_accept
from .observe import Observatory, RunMetrics
from .os import OSReport, SelfHealingOS
from .pipeline import LoopContext, LoopStack
from .run import RunRecord, Step
from .tracing import FanoutSink, MemorySink, NullSink, OpikSink, TraceSink
from .ward import Ward, compile_ward

__all__ = [
    "RunRecord",
    "Step",
    "Guard",
    "GuardSuite",
    "NoFaultGuard",
    "PredicateGuard",
    "Verdict",
    "Analyst",
    "Diagnosis",
    "MendLoop",
    "MendOutcome",
    "always_accept",
    "Ward",
    "compile_ward",
    "WardCase",
    "Ledger",
    "Engine",
    "EngineReport",
    "RunReport",
    # subsystems
    "WorkflowGraph",
    "build_repair_workflow",
    "END",
    "KnowledgeGraph",
    "InMemoryGraph",
    "Neo4jGraph",
    "Node",
    "Edge",
    "TraceSink",
    "NullSink",
    "MemorySink",
    "FanoutSink",
    "OpikSink",
    "Observatory",
    "RunMetrics",
    "LearningEngine",
    "Pattern",
    "EvolutionEngine",
    "EvolutionResult",
    "Variant",
    "Score",
    "LoopStack",
    "LoopContext",
    "SelfHealingOS",
    "OSReport",
]

__version__ = "1.0.0"
