"""Loop Evolution Engine — A/B prompts, harness optimization, architecture search.

The harness should improve itself. This engine evaluates competing
configurations over the same input stream and picks the winner by an objective
score (guard pass-rate, tie-broken by fewer steps). It covers all three spec
items with one small, real search:

* **A/B prompts**        -> :meth:`EvolutionEngine.ab_test` over two variants
* **Harness optimization** -> :meth:`EvolutionEngine.search` over a parameter grid
* **Architecture search** -> the same search ranging over candidate drivers/analysts
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Tuple

from .guard import GuardSuite
from .run import RunRecord

Driver = Callable[[Dict[str, Any]], RunRecord]

# A variant bundles a label with a driver and a fresh-guard-suite factory.
@dataclass
class Variant:
    label: str
    driver: Driver
    make_suite: Callable[[], GuardSuite] = GuardSuite


@dataclass
class Score:
    label: str
    pass_rate: float
    avg_steps: float
    runs: int

    def key(self) -> Tuple[float, float]:
        # Higher pass-rate wins; fewer steps breaks ties.
        return (self.pass_rate, -self.avg_steps)


@dataclass
class EvolutionResult:
    scores: List[Score]
    winner: Score

    def summary(self) -> str:
        rows = ", ".join(f"{s.label}={s.pass_rate:.0%}" for s in self.scores)
        return f"winner: {self.winner.label} ({rows})"


class EvolutionEngine:
    """Scores variants over a shared stream and elects the best."""

    def score_variant(self, variant: Variant, stream: List[Dict[str, Any]]) -> Score:
        suite = variant.make_suite()
        passes = 0
        total_steps = 0
        for inputs in stream:
            run = variant.driver(dict(inputs))
            total_steps += len(run.steps)
            if suite.clears(run):
                passes += 1
        n = max(1, len(stream))
        return Score(
            label=variant.label,
            pass_rate=round(passes / n, 4),
            avg_steps=round(total_steps / n, 3),
            runs=len(stream),
        )

    def search(self, variants: Iterable[Variant], stream: List[Dict[str, Any]]) -> EvolutionResult:
        scores = [self.score_variant(v, stream) for v in variants]
        winner = max(scores, key=lambda s: s.key())
        return EvolutionResult(scores=scores, winner=winner)

    def ab_test(self, a: Variant, b: Variant, stream: List[Dict[str, Any]]) -> EvolutionResult:
        return self.search([a, b], stream)
