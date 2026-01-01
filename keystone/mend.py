"""The mend loop — make recovery its own loop.

    fault -> diagnosis -> mend -> replay the exact inputs -> ward

This is the one job that survives every layer of automation. A human accepts the
proposed mend; everything else — capturing the faulting inputs, replaying them,
and freezing the fix into a ward — is automatic. The acceptance gate defaults to
auto-accept so the loop runs unattended; wire a real prompt in for humans.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from .diagnose import Analyst, Diagnosis
from .guard import GuardSuite, Verdict
from .ledger import Ledger, WardCase
from .run import RunRecord
from .ward import compile_ward

# A driver replays inputs and returns a fresh run — the agent under test.
Driver = Callable[[Dict[str, Any]], RunRecord]

# Acceptance gate. Returning True means "apply this mend".
AcceptFn = Callable[[Diagnosis], bool]


def always_accept(_: Diagnosis) -> bool:
    return True


@dataclass
class MendOutcome:
    mended: bool
    diagnosis: Optional[Diagnosis]
    replay: Optional[RunRecord]
    case: Optional[WardCase]
    notes: str = ""


class MendLoop:
    """Drives one faulty run from break to frozen ward."""

    def __init__(
        self,
        driver: Driver,
        analyst: Analyst,
        suite: GuardSuite,
        ledger: Ledger,
        accept: AcceptFn = always_accept,
        max_attempts: int = 3,
    ) -> None:
        self.driver = driver
        self.analyst = analyst
        self.suite = suite
        self.ledger = ledger
        self.accept = accept
        self.max_attempts = max_attempts

    def mend(self, run: RunRecord) -> MendOutcome:
        faults = self.suite.faults(run)
        if not faults:
            return MendOutcome(False, None, None, None, "run already clears")

        last_replay: Optional[RunRecord] = None
        diagnosis: Optional[Diagnosis] = None

        for attempt in range(1, self.max_attempts + 1):
            diagnosis = self.analyst.diagnose(run, faults)
            if diagnosis is None:
                return MendOutcome(
                    False, None, last_replay, None,
                    f"no diagnosis on attempt {attempt}",
                )

            # The one human decision that survives every layer of automation.
            if not self.accept(diagnosis):
                return MendOutcome(False, diagnosis, last_replay, None, "mend declined")

            diagnosis.apply()

            # Replay the *exact* inputs that broke — not a paraphrase of them.
            last_replay = self.driver(dict(run.inputs))
            self.ledger.record_run(last_replay)

            remaining = self.suite.faults(last_replay)
            if not remaining:
                case = self._freeze(run, diagnosis, last_replay)
                return MendOutcome(
                    True, diagnosis, last_replay, case,
                    f"mended on attempt {attempt}",
                )

            # Still broken: feed the fresh faults back into the loop.
            faults = remaining
            run = last_replay

        return MendOutcome(
            False, diagnosis, last_replay, None,
            f"unresolved after {self.max_attempts} attempts",
        )

    def _freeze(
        self, original: RunRecord, diagnosis: Diagnosis, replay: RunRecord
    ) -> WardCase:
        case = WardCase(
            case_id=original.run_id[:12],
            inputs=dict(original.inputs),
            root_cause=diagnosis.root_cause,
            mend_summary=diagnosis.mend_summary,
            expectation=diagnosis.expectation,
            source_run_id=original.run_id,
        )
        self.ledger.add_ward(case)
        # Every fault you mend makes the loop a little harder to break next time.
        self.suite.add(compile_ward(case))
        return case
