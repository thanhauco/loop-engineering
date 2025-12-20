"""Diagnosis — read a faulty run, propose a mend.

The :class:`Analyst` is the pluggable brain of the recovery loop. In production
it could be a model reading the run; in this reference it is a deterministic
analyst so the whole framework runs and tests offline with no network and no
keys. Swap :meth:`Analyst.diagnose` for a model-backed one to make it adaptive.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol

from .guard import Verdict
from .run import RunRecord


@dataclass
class Diagnosis:
    """What the analyst concluded, plus the concrete mend to apply."""

    root_cause: str
    mend_summary: str
    # The change a human accepts. Applying it should make the replay clear.
    apply: Callable[[], None]
    expectation: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.5


class Analyst(Protocol):
    """Reads a faulty run and its open faults, proposes a :class:`Diagnosis`."""

    def diagnose(self, run: RunRecord, faults: List[Verdict]) -> Optional[Diagnosis]:
        ...
