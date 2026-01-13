"""The harness: a loop running unattended is also a loop failing unattended.

The harness runs an agent over a stream of inputs without a human watching. Its
contract is simple and is the whole reason the rest of this repo exists: when a
run fails its checks, the harness does not page you to read raw output. It hands
the failing trace to the :class:`~loop_engineering.repair.RepairLoop`, which
closes the loop on the failure and makes the checker stronger for next time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional

from .checker import CheckSuite, Verdict
from .repair import RepairLoop, RepairOutcome
from .store import Store
from .trace import Trace

Runner = Callable[[Dict[str, Any]], Trace]


@dataclass
class RunReport:
    """What happened to a single input as it passed through the loop."""

    trace: Trace
    failures: List[Verdict]
    repair: Optional[RepairOutcome] = None

    @property
    def ok(self) -> bool:
        if not self.failures:
            return True
        return bool(self.repair and self.repair.repaired)


@dataclass
class HarnessReport:
    runs: List[RunReport] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.runs)

    @property
    def passed_first_try(self) -> int:
        return sum(1 for r in self.runs if not r.failures)

    @property
    def repaired(self) -> int:
        return sum(1 for r in self.runs if r.repair and r.repair.repaired)

    @property
    def unresolved(self) -> int:
        return sum(1 for r in self.runs if not r.ok)

    def summary(self) -> str:
        return (
            f"{self.total} runs | {self.passed_first_try} passed first try | "
            f"{self.repaired} repaired | {self.unresolved} unresolved"
        )


class Harness:
    """Runs an agent unattended and routes every failure into the repair loop."""

    def __init__(
        self,
        runner: Runner,
        suite: CheckSuite,
        store: Store,
        repair_loop: Optional[RepairLoop] = None,
    ) -> None:
        self.runner = runner
        self.suite = suite
        self.store = store
        self.repair_loop = repair_loop

    def run_one(self, inputs: Dict[str, Any]) -> RunReport:
        trace = self.runner(dict(inputs))
        self.store.save_trace(trace)

        failures = self.suite.failures(trace)
        if not failures:
            return RunReport(trace=trace, failures=[])

        # A failure the harness can't repair is a failure that lands back on
        # you — exactly the work the loop was meant to take off your plate.
        if self.repair_loop is None:
            return RunReport(trace=trace, failures=failures)

        outcome = self.repair_loop.repair(trace)
        return RunReport(trace=trace, failures=failures, repair=outcome)

    def run(self, stream: Iterable[Dict[str, Any]]) -> HarnessReport:
        report = HarnessReport()
        for inputs in stream:
            report.runs.append(self.run_one(inputs))
        return report
