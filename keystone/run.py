"""Run capture — you cannot heal a run you never recorded.

A :class:`RunRecord` is the full account of one agent execution: the inputs it
started from, the ordered :class:`Step` actions it took, and the outcome. The
mend loop replays the *exact* recorded inputs, so capturing them honestly is the
foundation everything else stands on.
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
    fault: Optional[str] = None
    started_at: float = field(default_factory=time.time)
    ended_at: Optional[float] = None

    @property
    def faulted(self) -> bool:
        return self.fault is not None

    def done(self, output: Any = None, fault: Optional[str] = None) -> "Step":
        self.output = output
        self.fault = fault
        self.ended_at = time.time()
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "inputs": self.inputs,
            "output": self.output,
            "fault": self.fault,
            "faulted": self.faulted,
        }


@dataclass
class RunRecord:
    """The complete record of one agent run."""

    inputs: Dict[str, Any]
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    steps: List[Step] = field(default_factory=list)
    result: Any = None
    fault: Optional[str] = None
    started_at: float = field(default_factory=time.time)
    ended_at: Optional[float] = None
    meta: Dict[str, Any] = field(default_factory=dict)

    def step(self, name: str, **inputs: Any) -> Step:
        s = Step(name=name, inputs=dict(inputs))
        self.steps.append(s)
        return s

    @property
    def faulted(self) -> bool:
        return self.fault is not None or any(s.faulted for s in self.steps)

    @property
    def faulting_step(self) -> Optional[Step]:
        for s in self.steps:
            if s.faulted:
                return s
        return None

    def settle(self, result: Any = None, fault: Optional[str] = None) -> "RunRecord":
        self.result = result
        self.fault = fault
        self.ended_at = time.time()
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "inputs": self.inputs,
            "steps": [s.to_dict() for s in self.steps],
            "result": self.result,
            "fault": self.fault,
            "faulted": self.faulted,
            "meta": self.meta,
        }
