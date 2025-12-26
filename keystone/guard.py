"""Guards — the judgement you must trust before you walk away.

A :class:`Guard` inspects a settled :class:`~keystone.run.RunRecord` and returns
a :class:`Verdict`. The :class:`GuardSuite` starts with a single baseline guard
and grows as real failures are mended into wards. A suite you trust is the only
thing that lets you leave the loop unattended.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Protocol, runtime_checkable

from .run import RunRecord


@dataclass
class Verdict:
    """The outcome of one guard judging one run."""

    ok: bool
    guard: str
    detail: str = ""

    def __bool__(self) -> bool:
        return self.ok


@runtime_checkable
class Guard(Protocol):
    name: str

    def judge(self, run: RunRecord) -> Verdict:
        ...


@dataclass
class PredicateGuard:
    """Adapt a plain ``run -> bool`` predicate into a :class:`Guard`."""

    name: str
    predicate: Callable[[RunRecord], bool]
    detail: str = ""

    def judge(self, run: RunRecord) -> Verdict:
        try:
            ok = bool(self.predicate(run))
        except Exception as exc:  # a guard that explodes is a failed guard
            return Verdict(False, self.name, f"guard raised: {exc!r}")
        return Verdict(ok, self.name, "" if ok else self.detail)


class NoFaultGuard:
    """The baseline: the run must not have faulted anywhere."""

    name = "no-fault"

    def judge(self, run: RunRecord) -> Verdict:
        if not run.faulted:
            return Verdict(True, self.name)
        step = run.faulting_step
        where = step.name if step else "run"
        why = (step.fault if step else run.fault) or "unknown fault"
        return Verdict(False, self.name, f"{where}: {why}")


@dataclass
class GuardSuite:
    """An ordered, growing set of guards. The asset that lets you leave."""

    guards: List[Guard] = field(default_factory=lambda: [NoFaultGuard()])

    def add(self, guard: Guard) -> None:
        # Replace any guard registered under the same name (idempotent).
        self.guards = [g for g in self.guards if g.name != guard.name]
        self.guards.append(guard)

    def judge(self, run: RunRecord) -> List[Verdict]:
        return [g.judge(run) for g in self.guards]

    def faults(self, run: RunRecord) -> List[Verdict]:
        return [v for v in self.judge(run) if not v.ok]

    def clears(self, run: RunRecord) -> bool:
        return not self.faults(run)
