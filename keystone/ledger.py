"""Ledger — durable memory of runs and wards.

A fault you cannot find again is a fault you get to mend twice. The ledger keeps
every recorded run and every ward case on disk as plain JSON, so the loop's
hard-won memory survives a restart. No database required to learn the shape.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from .run import RunRecord


@dataclass
class WardCase:
    """A fault that has been mended and frozen into a permanent guard.

    ``inputs`` are the exact inputs that broke. ``expectation`` is what a correct
    run must satisfy from now on. Together they compile into a :class:`Ward`.
    """

    case_id: str
    inputs: Dict[str, Any]
    root_cause: str
    mend_summary: str
    expectation: Dict[str, Any] = field(default_factory=dict)
    source_run_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "WardCase":
        return cls(**data)


class Ledger:
    """A tiny JSON-backed store for runs and ward cases."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.runs_dir = self.root / "runs"
        self.wards_path = self.root / "wards.json"
        self.runs_dir.mkdir(parents=True, exist_ok=True)

    # --- runs -----------------------------------------------------------
    def record_run(self, run: RunRecord) -> Path:
        path = self.runs_dir / f"{run.run_id}.json"
        path.write_text(json.dumps(run.to_dict(), indent=2, default=str), encoding="utf-8")
        return path

    def load_run(self, run_id: str) -> Dict[str, Any]:
        return json.loads((self.runs_dir / f"{run_id}.json").read_text(encoding="utf-8"))

    # --- ward cases -----------------------------------------------------
    def load_wards(self) -> List[WardCase]:
        if not self.wards_path.exists():
            return []
        raw = json.loads(self.wards_path.read_text(encoding="utf-8"))
        return [WardCase.from_dict(d) for d in raw]

    def add_ward(self, case: WardCase) -> None:
        cases = [c for c in self.load_wards() if c.case_id != case.case_id]
        cases.append(case)
        self.wards_path.write_text(
            json.dumps([c.to_dict() for c in cases], indent=2),
            encoding="utf-8",
        )
