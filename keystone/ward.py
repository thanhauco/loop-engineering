"""Wards — a guard compiled from one real failure.

A ward is the payoff of the whole framework: a mended fault, frozen into a guard
that watches only the inputs that originally broke. For those inputs it demands
the run no longer faults and meets the recorded expectation; for everything else
it stays silent. Stack enough wards and the loop becomes hard to break.
"""

from __future__ import annotations

from typing import Any, Dict

from .guard import Guard, Verdict
from .ledger import WardCase
from .run import RunRecord


def _matches(run: RunRecord, inputs: Dict[str, Any]) -> bool:
    return all(run.inputs.get(k) == v for k, v in inputs.items())


def _field(result: Any, key: str) -> Any:
    if isinstance(result, dict):
        return result.get(key)
    return getattr(result, key, None)


class Ward:
    """A guard compiled from a single mended :class:`WardCase`."""

    def __init__(self, case: WardCase) -> None:
        self.case = case
        self.name = f"ward:{case.case_id}"

    def judge(self, run: RunRecord) -> Verdict:
        if not _matches(run, self.case.inputs):
            return Verdict(True, self.name, "not applicable")

        if run.faulted:
            step = run.faulting_step
            why = (step.fault if step else run.fault) or "unknown fault"
            return Verdict(False, self.name, f"regressed: {why}")

        for key, expected in self.case.expectation.items():
            actual = _field(run.result, key)
            if actual != expected:
                return Verdict(
                    False,
                    self.name,
                    f"expected {key}={expected!r}, got {actual!r}",
                )

        return Verdict(True, self.name)


def compile_ward(case: WardCase) -> Guard:
    """Compile a stored case into a live guard."""
    return Ward(case)
