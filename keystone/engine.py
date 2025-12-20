"""The engine — runs the agent unattended and mends what breaks.

The engine drives an agent across a stream of inputs with nobody watching. Its
contract is the whole point of Keystone: when a run fails its guards, the engine
does not page you to read raw output. It hands the faulty run to the
:class:`~keystone.mend.MendLoop`, which closes the loop and leaves the guard
suite stronger than it found it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional

from .guard import GuardSuite, Verdict
from .ledger import Ledger
from .mend import MendLoop, MendOutcome
from .run import RunRecord

Driver = Callable[[Dict[str, Any]], RunRecord]


@dataclass
class RunReport:
    run: RunRecord
    faults: List[Verdict]
    mend: Optional[MendOutcome] = None

    @property
    def ok(self) -> bool:
        if not self.faults:
            return True
        return bool(self.mend and self.mend.mended)

    @property
    def status(self) -> str:
        if not self.faults:
            return "clear"
        return "mended" if self.ok else "unresolved"


@dataclass
class EngineReport:
    runs: List[RunReport] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.runs)

    @property
    def cleared(self) -> int:
        return sum(1 for r in self.runs if not r.faults)

    @property
    def mended(self) -> int:
        return sum(1 for r in self.runs if r.mend and r.mend.mended)

    @property
    def unresolved(self) -> int:
        return sum(1 for r in self.runs if not r.ok)

    def summary(self) -> str:
        return (
            f"{self.total} runs | {self.cleared} cleared | "
            f"{self.mended} mended | {self.unresolved} unresolved"
        )


class Engine:
    """Runs an agent unattended and routes every fault into the mend loop."""

    def __init__(
        self,
        driver: Driver,
        suite: GuardSuite,
        ledger: Ledger,
        mend_loop: Optional[MendLoop] = None,
    ) -> None:
        self.driver = driver
        self.suite = suite
        self.ledger = ledger
        self.mend_loop = mend_loop

    def run_one(self, inputs: Dict[str, Any]) -> RunReport:
        run = self.driver(dict(inputs))
        self.ledger.record_run(run)

        faults = self.suite.faults(run)
        if not faults:
            return RunReport(run=run, faults=[])

        # A fault the engine can't mend lands back on you — the exact work the
        # loop was supposed to take off your plate.
        if self.mend_loop is None:
            return RunReport(run=run, faults=faults)

        outcome = self.mend_loop.mend(run)
        return RunReport(run=run, faults=faults, mend=outcome)

    def run(self, stream: Iterable[Dict[str, Any]]) -> EngineReport:
        report = EngineReport()
        for inputs in stream:
            report.runs.append(self.run_one(inputs))
        return report
