"""Turning debugged failures into permanent checks.

The checker the loop-engineering crowd keeps telling you to build *before* you
walk away is actually built *here*, one real failure at a time. Each debugged
failure becomes a :class:`~loop_engineering.store.RegressionCase`, and each
case is compiled into a :class:`~loop_engineering.checker.Checker` that locks
that failure out for good.
"""

from __future__ import annotations

from typing import Any, Dict

from .checker import Checker, Verdict
from .store import RegressionCase
from .trace import Trace


def _matches_inputs(trace: Trace, inputs: Dict[str, Any]) -> bool:
    """Does this trace correspond to the inputs the regression guards?"""
    return all(trace.inputs.get(k) == v for k, v in inputs.items())


class RegressionCheck:
    """A check compiled from a single debugged failure.

    It only has an opinion about the inputs that originally broke. For those
    inputs it asserts the run no longer errors and meets the recorded
    expectation; for everything else it abstains (passes).
    """

    def __init__(self, case: RegressionCase) -> None:
        self.case = case
        self.name = f"regression:{case.case_id}"

    def check(self, trace: Trace) -> Verdict:
        if not _matches_inputs(trace, self.case.inputs):
            return Verdict(ok=True, check=self.name, detail="not applicable")

        if trace.failed:
            step = trace.failing_step
            why = (step.error if step else trace.error) or "unknown error"
            return Verdict(ok=False, check=self.name, detail=f"regressed: {why}")

        for key, expected in self.case.expectation.items():
            actual = _result_field(trace.result, key)
            if actual != expected:
                return Verdict(
                    ok=False,
                    check=self.name,
                    detail=f"expected {key}={expected!r}, got {actual!r}",
                )

        return Verdict(ok=True, check=self.name)


def _result_field(result: Any, key: str) -> Any:
    if isinstance(result, dict):
        return result.get(key)
    return getattr(result, key, None)


def case_to_check(case: RegressionCase) -> Checker:
    """Compile a stored case into a live checker."""
    return RegressionCheck(case)
