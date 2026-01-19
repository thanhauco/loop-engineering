"""Trace capture: a loop you can't watch is a loop you can't debug.

Every run produces a :class:`Trace` — an ordered record of the inputs it
started from, the steps it took, and the result it produced. The repair loop
reads nothing but traces, so capturing them faithfully is the whole game.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Step:
    """A single observable action inside a run."""

    name: str
    inputs: Dict[str, Any] = field(default_factory=dict)
    output: Any = None
    error: Optional[str] = None
    started_at: float = field(default_factory=time.time)
    ended_at: Optional[float] = None

    @property
    def duration_s(self) -> Optional[float]:
        if self.ended_at is None:
            return None
        return self.ended_at - self.started_at

    @property
    def failed(self) -> bool:
        return self.error is not None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "inputs": self.inputs,
            "output": self.output,
            "error": self.error,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_s": self.duration_s,
        }


@dataclass
class Trace:
    """The full record of one agent run.

    ``inputs`` is the exact payload the run started from. The repair loop
    replays *these* — not a paraphrase of them — so a fix is verified against
    the input that actually broke.
    """

    inputs: Dict[str, Any]
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    steps: List[Step] = field(default_factory=list)
    result: Any = None
    error: Optional[str] = None
    started_at: float = field(default_factory=time.time)
    ended_at: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def step(self, name: str, **inputs: Any) -> Step:
        """Open a new step and append it to the trace."""
        s = Step(name=name, inputs=dict(inputs))
        self.steps.append(s)
        return s

    @property
    def failed(self) -> bool:
        return self.error is not None or any(s.failed for s in self.steps)

    @property
    def failing_step(self) -> Optional[Step]:
        """The first step that errored, if any."""
        for s in self.steps:
            if s.failed:
                return s
        return None

    def finish(self, result: Any = None, error: Optional[str] = None) -> "Trace":
        self.result = result
        self.error = error
        self.ended_at = time.time()
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "inputs": self.inputs,
            "steps": [s.to_dict() for s in self.steps],
            "result": self.result,
            "error": self.error,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "metadata": self.metadata,
        }
