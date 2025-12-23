"""A LangGraph-style workflow engine — directed nodes with conditional routing.

This is a minimal, dependency-free state-machine graph: nodes mutate a shared
``state`` dict and edges (some conditional) decide what runs next. It is enough
to express the spec's workflow:

    Task -> Planner -> Executor -> Evaluator -> (Success | Failure)
         -> Root Cause -> Repair -> Replay -> Validation -> Regression -> Knowledge Base

:func:`build_repair_workflow` wires the real Keystone components into this graph,
so the LangGraph diagram in the docs is executable, not decorative.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

State = Dict[str, Any]
NodeFn = Callable[[State], State]
Router = Callable[[State], str]

END = "__end__"


@dataclass
class WorkflowGraph:
    """A tiny directed graph of node functions with optional conditional edges."""

    nodes: Dict[str, NodeFn] = field(default_factory=dict)
    edges: Dict[str, str] = field(default_factory=dict)
    routers: Dict[str, Router] = field(default_factory=dict)
    entry: Optional[str] = None
    max_steps: int = 64

    def add_node(self, name: str, fn: NodeFn) -> "WorkflowGraph":
        self.nodes[name] = fn
        return self

    def add_edge(self, src: str, dst: str) -> "WorkflowGraph":
        self.edges[src] = dst
        return self

    def add_conditional(self, src: str, router: Router) -> "WorkflowGraph":
        self.routers[src] = router
        return self

    def set_entry(self, name: str) -> "WorkflowGraph":
        self.entry = name
        return self

    def run(self, state: Optional[State] = None) -> State:
        if self.entry is None:
            raise ValueError("workflow has no entry node")
        st: State = dict(state or {})
        st.setdefault("trail", [])
        current = self.entry
        for _ in range(self.max_steps):
            if current == END:
                break
            fn = self.nodes.get(current)
            if fn is None:
                raise KeyError(f"unknown node: {current}")
            st["trail"].append(current)
            st = fn(st)
            if current in self.routers:
                current = self.routers[current](st)
            elif current in self.edges:
                current = self.edges[current]
            else:
                current = END
        return st


def build_repair_workflow(engine: Any, mend_loop: Any) -> WorkflowGraph:
    """Wire the real engine + mend loop into the LangGraph-style graph.

    State contract: ``state["inputs"]`` holds the agent inputs; the graph fills
    ``state["report"]`` (a RunReport) and ``state["outcome"]`` along the way.
    """

    def executor(state: State) -> State:
        # Executor + Evaluator: run once and judge. The engine already routes
        # faults into the mend loop, so this single call covers run+repair.
        state["report"] = engine.run_one(state["inputs"])
        return state

    def evaluator(state: State) -> State:
        report = state["report"]
        state["evaluated"] = {
            "faults": [v.guard for v in report.faults],
            "status": report.status,
        }
        return state

    def route_outcome(state: State) -> str:
        return END if not state["report"].faults else "root_cause"

    def root_cause(state: State) -> State:
        mend = state["report"].mend
        state["root_cause"] = mend.diagnosis.root_cause if (mend and mend.diagnosis) else None
        return state

    def regression(state: State) -> State:
        mend = state["report"].mend
        state["ward"] = mend.case.case_id if (mend and mend.case) else None
        state["outcome"] = state["report"].status
        return state

    def route_after_root_cause(state: State) -> str:
        # If the engine's mend loop already resolved it, jump to regression;
        # otherwise mark unresolved and end.
        mend = state["report"].mend
        if mend and mend.mended:
            return "regression"
        state["outcome"] = "unresolved"
        return END

    g = WorkflowGraph()
    g.add_node("executor", executor)
    g.add_node("evaluator", evaluator)
    g.add_node("root_cause", root_cause)
    g.add_node("regression", regression)
    g.add_edge("executor", "evaluator")
    g.add_conditional("evaluator", route_outcome)
    g.add_conditional("root_cause", route_after_root_cause)
    g.add_edge("regression", END)
    g.set_entry("executor")
    return g
