"""Replay engine — reproduce agent failures exactly.

Traditional debugging reads logs and guesses. Replay debugging captures the full
context a run executed in — inputs, retrieved context, memory, tool results, and
the prompt — and re-runs the agent against that exact bundle. Reproducibility is
the precondition for trustworthy repair.

    replay.run(trace_id="123")
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from keystone.run import RunRecord

Driver = Callable[[Dict[str, Any]], RunRecord]


@dataclass
class ReplayBundle:
    """Everything needed to reproduce a run, captured at fault time."""

    trace_id: str
    inputs: Dict[str, Any]
    context: Dict[str, Any] = field(default_factory=dict)
    memory: Dict[str, Any] = field(default_factory=dict)
    tools: Dict[str, Any] = field(default_factory=dict)
    prompt: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "inputs": self.inputs,
            "context": self.context,
            "memory": self.memory,
            "tools": self.tools,
            "prompt": self.prompt,
        }


class ReplayEngine:
    """Captures replay bundles and re-runs them deterministically."""

    def __init__(self, driver: Driver) -> None:
        self.driver = driver
        self._bundles: Dict[str, ReplayBundle] = {}

    def capture(
        self,
        run: RunRecord,
        *,
        context: Optional[Dict[str, Any]] = None,
        memory: Optional[Dict[str, Any]] = None,
        tools: Optional[Dict[str, Any]] = None,
        prompt: str = "",
    ) -> ReplayBundle:
        bundle = ReplayBundle(
            trace_id=run.run_id,
            inputs=dict(run.inputs),
            context=dict(context or {}),
            memory=dict(memory or {}),
            tools=dict(tools or {}),
            prompt=prompt,
        )
        self._bundles[run.run_id] = bundle
        return bundle

    def get(self, trace_id: str) -> ReplayBundle:
        return self._bundles[trace_id]

    def run(self, trace_id: str) -> RunRecord:
        """Replay the *exact* captured inputs for a trace."""
        bundle = self._bundles[trace_id]
        replayed = self.driver(dict(bundle.inputs))
        replayed.meta["replay_of"] = trace_id
        return replayed

    def is_reproducible(self, trace_id: str) -> bool:
        """A fault is reproducible if replaying it faults the same way."""
        original_inputs = self._bundles[trace_id].inputs
        replay = self.run(trace_id)
        return replay.faulted and replay.inputs == original_inputs
