"""Checkers: you can only walk away from a loop if you trust the thing checking it.

A :class:`Checker` inspects a finished :class:`~loop_engineering.trace.Trace`
and returns a verdict. The whole point of this repo is that the suite of checks
grows from real failures (see :mod:`loop_engineering.regression`) rather than
being guessed at up front.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Protocol, runtime_checkable

from .trace import Trace


@dataclass
class Verdict:
    """The outcome of checking a single trace."""

    ok: bool
    check: str
    detail: str = ""

    def __bool__(self) -> bool:  # let callers write `if verdict:`
        return self.ok


@runtime_checkable
class Checker(Protocol):
    """Anything that can pass judgement on a trace."""

    name: str

    def check(self, trace: Trace) -> Verdict:
        ...


@dataclass
class FunctionCheck:
    """Adapt a plain predicate into a :class:`Checker`.

    The predicate returns ``True`` when the trace is acceptable.
    """

    name: str
    predicate: Callable[[Trace], bool]
    detail: str = ""

    def check(self, trace: Trace) -> Verdict:
        try:
            ok = bool(self.predicate(trace))
        except Exception as exc:  # a check that explodes is a failed check
            return Verdict(ok=False, check=self.name, detail=f"check raised: {exc!r}")
        return Verdict(ok=ok, check=self.name, detail="" if ok else self.detail)


class NoErrorCheck:
    """The baseline check: the run must not have errored anywhere."""

    name = "no-error"

    def check(self, trace: Trace) -> Verdict:
        if not trace.failed:
            return Verdict(ok=True, check=self.name)
        step = trace.failing_step
        where = step.name if step else "run"
        why = (step.error if step else trace.error) or "unknown error"
        return Verdict(ok=False, check=self.name, detail=f"{where}: {why}")


@dataclass
class CheckSuite:
    """An ordered, growing collection of checks.

    This is the asset that lets you walk away. It starts almost empty and
    every debugged failure adds one more check that locks that failure out.
    """

    checks: List[Checker] = field(default_factory=lambda: [NoErrorCheck()])

    def add(self, check: Checker) -> None:
        # Avoid registering two checks under the same name.
        if any(c.name == check.name for c in self.checks):
            self.checks = [c for c in self.checks if c.name != check.name]
        self.checks.append(check)

    def run(self, trace: Trace) -> List[Verdict]:
        return [c.check(trace) for c in self.checks]

    def failures(self, trace: Trace) -> List[Verdict]:
        return [v for v in self.run(trace) if not v.ok]

    def passes(self, trace: Trace) -> bool:
        return not self.failures(trace)
