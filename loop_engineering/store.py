"""On-disk persistence for traces and the regression suite.

Failures you can't find again are failures you get to debug twice. The store
keeps every captured failing trace and every locked-in regression case so the
loop's memory survives a restart.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from .trace import Trace


@dataclass
class RegressionCase:
    """A failure that has been debugged and locked out for good.

    ``inputs`` are the exact inputs that broke. ``expectation`` describes what
    a correct run must now satisfy. Together they become a permanent test.
    """

    case_id: str
    inputs: Dict[str, Any]
    root_cause: str
    fix_summary: str
    expectation: Dict[str, Any] = field(default_factory=dict)
    source_trace_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RegressionCase":
        return cls(**data)


class Store:
    """A tiny JSON-backed store. No database required to learn the pattern."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.traces_dir = self.root / "traces"
        self.cases_path = self.root / "regressions.json"
        self.traces_dir.mkdir(parents=True, exist_ok=True)

    # --- traces ---------------------------------------------------------
    def save_trace(self, trace: Trace) -> Path:
        path = self.traces_dir / f"{trace.trace_id}.json"
        path.write_text(json.dumps(trace.to_dict(), indent=2, default=str), encoding="utf-8")
        return path

    def load_trace(self, trace_id: str) -> Dict[str, Any]:
        path = self.traces_dir / f"{trace_id}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    # --- regression cases ----------------------------------------------
    def load_cases(self) -> List[RegressionCase]:
        if not self.cases_path.exists():
            return []
        raw = json.loads(self.cases_path.read_text(encoding="utf-8"))
        return [RegressionCase.from_dict(d) for d in raw]

    def add_case(self, case: RegressionCase) -> None:
        cases = self.load_cases()
        # Replace any existing case with the same id so re-runs are idempotent.
        cases = [c for c in cases if c.case_id != case.case_id]
        cases.append(case)
        self.cases_path.write_text(
            json.dumps([c.to_dict() for c in cases], indent=2),
            encoding="utf-8",
        )
