"""The debug loop: make debugging its own loop.

    failure -> root cause -> proposed fix -> rerun the exact inputs -> regression test

This is the job that survives every layer you stack up. The only human action
is approving a diff; capturing the failing inputs, re-running them, and locking
them out for good are automated here.

The "agent" that reads the trace and proposes a fix is intentionally pluggable.
In production it would be an LLM reading the trace (this is what Opik does). In
this reference implementation it is a deterministic analyzer so the loop is
fully runnable and testable offline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol

from .checker import CheckSuite, Verdict
from .regression import case_to_check
from .store import RegressionCase, Store
from .trace import Trace

# A runner replays inputs and returns a fresh trace. This is the agent under
# test — the same callable the harness drives.
Runner = Callable[[Dict[str, Any]], Trace]


@dataclass
class Diagnosis:
    """What the analyzer concluded about a failure."""

    root_cause: str
    fix_summary: str
    # A callable the human approves. Applying it should make the rerun pass.
    apply: Callable[[], None]
    expectation: Dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.5


class Analyzer(Protocol):
    """Reads a failing trace and proposes a fix. Swap in an LLM-backed one."""

    def diagnose(self, trace: Trace, failures: List[Verdict]) -> Optional[Diagnosis]:
        ...


@dataclass
class RepairOutcome:
    repaired: bool
    diagnosis: Optional[Diagnosis]
    rerun: Optional[Trace]
    case: Optional[RegressionCase]
    notes: str = ""


# Approval gate. Returning True means "apply this diff". The default approves
# everything so the demo runs unattended; wire a real prompt in for humans.
ApprovalFn = Callable[[Diagnosis], bool]


def auto_approve(_: Diagnosis) -> bool:
    return True


class RepairLoop:
    """Drives one failing trace from break to locked-out regression test."""

    def __init__(
        self,
        runner: Runner,
        analyzer: Analyzer,
        suite: CheckSuite,
        store: Store,
        approve: ApprovalFn = auto_approve,
        max_attempts: int = 3,
    ) -> None:
        self.runner = runner
        self.analyzer = analyzer
        self.suite = suite
        self.store = store
        self.approve = approve
        self.max_attempts = max_attempts

    def repair(self, trace: Trace) -> RepairOutcome:
        failures = self.suite.failures(trace)
        if not failures:
            return RepairOutcome(False, None, None, None, "trace already passes")

        last_rerun: Optional[Trace] = None
        diagnosis: Optional[Diagnosis] = None

        for attempt in range(1, self.max_attempts + 1):
            diagnosis = self.analyzer.diagnose(trace, failures)
            if diagnosis is None:
                return RepairOutcome(
                    False, None, last_rerun, None,
                    f"no diagnosis after attempt {attempt}",
                )

            # Human-in-the-loop: the one job that survives every layer.
            if not self.approve(diagnosis):
                return RepairOutcome(
                    False, diagnosis, last_rerun, None, "fix not approved",
                )

            diagnosis.apply()

            # Rerun against the *exact* inputs that broke — not a paraphrase.
            last_rerun = self.runner(dict(trace.inputs))
            self.store.save_trace(last_rerun)

            remaining = self.suite.failures(last_rerun)
            if not remaining:
                case = self._lock_in(trace, diagnosis, last_rerun)
                return RepairOutcome(
                    True, diagnosis, last_rerun, case,
                    f"repaired on attempt {attempt}",
                )

            # Still broken: feed the new failures back into the loop.
            failures = remaining
            trace = last_rerun

        return RepairOutcome(
            False, diagnosis, last_rerun, None,
            f"unresolved after {self.max_attempts} attempts",
        )

    def _lock_in(
        self, original: Trace, diagnosis: Diagnosis, rerun: Trace
    ) -> RegressionCase:
        """Make this failure a permanent regression test."""
        case = RegressionCase(
            case_id=original.trace_id[:12],
            inputs=dict(original.inputs),
            root_cause=diagnosis.root_cause,
            fix_summary=diagnosis.fix_summary,
            expectation=diagnosis.expectation,
            source_trace_id=original.trace_id,
        )
        self.store.add_case(case)
        # Every break you debug makes the loop a little harder to break next time.
        self.suite.add(case_to_check(case))
        return case
