"""Claude Loop Style — a stack of eight specialized loops.

Recovery is just one loop among many. This module models the eight-loop stack
from the spec as an ordered pipeline over a shared :class:`LoopContext`. Loops
#6-#8 are wired to the real Keystone machinery (mend, ward, knowledge); the
review loops (#1-#5) are pluggable callables that default to no-op pass-throughs,
so the structure is real and every stage is overridable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .engine import Engine
from .knowledge import KnowledgeGraph
from .mend import MendLoop


@dataclass
class LoopContext:
    """State threaded through every loop in the stack."""

    inputs: Dict[str, Any]
    notes: List[str] = field(default_factory=list)
    report: Any = None          # RunReport, filled by the failure-repair loop
    ward_id: Optional[str] = None
    knowledge_nodes: int = 0

    def note(self, loop: str, msg: str) -> None:
        self.notes.append(f"{loop}: {msg}")


# A loop stage takes the context and returns it (possibly mutated).
LoopStage = Callable[[LoopContext], LoopContext]


def _passthrough(name: str) -> LoopStage:
    def stage(ctx: LoopContext) -> LoopContext:
        ctx.note(name, "ok")
        return ctx
    return stage


class LoopStack:
    """Runs the eight-loop pipeline end to end for one input."""

    def __init__(
        self,
        engine: Engine,
        mend_loop: MendLoop,
        knowledge: KnowledgeGraph,
        *,
        code_generation: Optional[LoopStage] = None,
        code_review: Optional[LoopStage] = None,
        security_review: Optional[LoopStage] = None,
        performance_review: Optional[LoopStage] = None,
        test_generation: Optional[LoopStage] = None,
    ) -> None:
        self.engine = engine
        self.mend_loop = mend_loop
        self.knowledge = knowledge

        # Loops #1-#5: review stages (overridable, default no-op).
        self.loop1 = code_generation or _passthrough("loop#1 code-generation")
        self.loop2 = code_review or _passthrough("loop#2 code-review")
        self.loop3 = security_review or _passthrough("loop#3 security-review")
        self.loop4 = performance_review or _passthrough("loop#4 performance-review")
        self.loop5 = test_generation or _passthrough("loop#5 test-generation")

    # Loop #6: failure repair (the real mend loop, via the engine).
    def _loop6_failure_repair(self, ctx: LoopContext) -> LoopContext:
        ctx.report = self.engine.run_one(ctx.inputs)
        if not ctx.report.faults:
            ctx.note("loop#6 failure-repair", "cleared, no repair needed")
        elif ctx.report.mend and ctx.report.mend.mended:
            ctx.note("loop#6 failure-repair", f"mended: {ctx.report.mend.diagnosis.root_cause}")
        else:
            ctx.note("loop#6 failure-repair", "unresolved")
        return ctx

    # Loop #7: regression creation (the ward).
    def _loop7_regression(self, ctx: LoopContext) -> LoopContext:
        mend = ctx.report.mend if ctx.report else None
        if mend and mend.case:
            ctx.ward_id = mend.case.case_id
            ctx.note("loop#7 regression-creation", f"ward {ctx.ward_id}")
        else:
            ctx.note("loop#7 regression-creation", "no new ward")
        return ctx

    # Loop #8: knowledge update (the failure knowledge graph).
    def _loop8_knowledge(self, ctx: LoopContext) -> LoopContext:
        mend = ctx.report.mend if ctx.report else None
        if mend and mend.case:
            nodes = self.knowledge.record_mend(mend.case)
            ctx.knowledge_nodes = len(nodes)
            ctx.note("loop#8 knowledge-update", f"+{len(nodes)} nodes")
        else:
            ctx.note("loop#8 knowledge-update", "nothing to record")
        return ctx

    def run(self, inputs: Dict[str, Any]) -> LoopContext:
        ctx = LoopContext(inputs=dict(inputs))
        for stage in (
            self.loop1, self.loop2, self.loop3, self.loop4, self.loop5,
            self._loop6_failure_repair, self._loop7_regression, self._loop8_knowledge,
        ):
            ctx = stage(ctx)
        return ctx
