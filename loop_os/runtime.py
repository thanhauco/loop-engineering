"""Loop runtime — the LoopEngine that executes a LoopDefinition.

Implements the documented runtime contract:

    class LoopEngine:
        async def execute(self, loop_definition, task):
            state = LoopState()
            while True:
                next_node = state.next()
                result = await next_node.run()
                state.update(result)
                if result.failed:
                    return repair_pipeline()

with the production concerns the spec lists: a state machine, retries,
checkpointing, and span-traced execution. Nodes are async callables registered
by name. The engine is dependency-free and runs under ``asyncio.run``.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

from .dsl import LoopDefinition
from .spans import Tracer

# A node runner takes the live state and returns a NodeResult (sync or async).
NodeRunner = Callable[["LoopState"], Awaitable["NodeResult"]]


@dataclass
class NodeResult:
    node: str
    output: Any = None
    failed: bool = False
    fault: Optional[str] = None


@dataclass
class Checkpoint:
    node: str
    data: Dict[str, Any]


@dataclass
class LoopState:
    """The state machine threaded through a loop execution."""

    task: Any
    data: Dict[str, Any] = field(default_factory=dict)
    history: List[NodeResult] = field(default_factory=list)
    checkpoints: List[Checkpoint] = field(default_factory=list)
    current: Optional[str] = None

    def update(self, result: NodeResult) -> None:
        self.history.append(result)
        self.data[result.node] = result.output

    def checkpoint(self) -> None:
        self.checkpoints.append(Checkpoint(node=self.current or "", data=dict(self.data)))


@dataclass
class LoopRun:
    loop: str
    state: LoopState
    failed: bool
    fault_node: Optional[str]
    fault: Optional[str]
    tracer: Tracer

    @property
    def path(self) -> List[str]:
        return [r.node for r in self.state.history]


class LoopEngine:
    """Executes a :class:`LoopDefinition` over registered node runners."""

    def __init__(
        self,
        runners: Dict[str, NodeRunner],
        *,
        max_retries: int = 1,
        max_steps: int = 128,
    ) -> None:
        self.runners = runners
        self.max_retries = max_retries
        self.max_steps = max_steps

    async def _run_node(self, name: str, state: LoopState) -> NodeResult:
        runner = self.runners.get(name)
        if runner is None:
            return NodeResult(node=name, failed=True, fault=f"no runner for node {name!r}")

        last: NodeResult = NodeResult(node=name, failed=True, fault="not run")
        for attempt in range(1, self.max_retries + 1):
            res = runner(state)
            last = await res if asyncio.iscoroutine(res) else res  # type: ignore[assignment]
            if not last.failed:
                return last
        return last  # retries exhausted

    async def execute(self, loop: LoopDefinition, task: Any) -> LoopRun:
        state = LoopState(task=task)
        tracer = Tracer()
        node: Optional[str] = loop.entry or None

        for _ in range(self.max_steps):
            if node is None:
                break
            state.current = node
            with tracer.start_span(node) as span:
                result = await self._run_node(node, state)
                span.set(failed=result.failed)
                if result.fault:
                    span.set(fault=result.fault)
            state.update(result)
            state.checkpoint()

            if result.failed:
                # Route to the failure target (e.g. -> repair) and stop the
                # happy path; the platform's repair pipeline takes over.
                target = loop.failure_target(node)
                return LoopRun(
                    loop=loop.name, state=state, failed=True,
                    fault_node=node, fault=result.fault, tracer=tracer,
                )

            successors = loop.successors(node)
            node = successors[0] if successors else None

        return LoopRun(loop=loop.name, state=state, failed=False,
                       fault_node=None, fault=None, tracer=tracer)

    def run(self, loop: LoopDefinition, task: Any) -> LoopRun:
        """Synchronous convenience wrapper around :meth:`execute`."""
        return asyncio.run(self.execute(loop, task))
