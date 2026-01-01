"""Loop Observatory — traces, cost, token, and hallucination analysis.

Built on top of :class:`~keystone.run.RunRecord`. Nothing here needs a vendor:
the cost model and hallucination detector are pluggable callables with sane
defaults, so you get useful numbers out of the box and can swap in real models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional

from .run import RunRecord

# Estimate token usage for one run. Default: a rough chars/4 heuristic over the
# stringified inputs, step outputs, and result.
CostModel = Callable[[RunRecord], int]

# Decide whether a run looks like a hallucination. Default: never (returns None).
# Return a short reason string to flag one.
HallucinationDetector = Callable[[RunRecord], Optional[str]]


def _default_tokens(run: RunRecord) -> int:
    blob = str(run.inputs) + str(run.result)
    for s in run.steps:
        blob += str(s.output)
    return max(1, len(blob) // 4)


def _no_hallucination(_: RunRecord) -> Optional[str]:
    return None


@dataclass
class RunMetrics:
    run_id: str
    steps: int
    faulted: bool
    tokens: int
    cost_usd: float
    hallucination: Optional[str]


@dataclass
class Observatory:
    """Aggregates per-run telemetry into a single picture you can act on."""

    cost_model: CostModel = _default_tokens
    usd_per_1k_tokens: float = 0.002
    hallucination_detector: HallucinationDetector = _no_hallucination
    _metrics: List[RunMetrics] = field(default_factory=list)

    def observe(self, run: RunRecord) -> RunMetrics:
        tokens = self.cost_model(run)
        m = RunMetrics(
            run_id=run.run_id,
            steps=len(run.steps),
            faulted=run.faulted,
            tokens=tokens,
            cost_usd=round(tokens / 1000 * self.usd_per_1k_tokens, 6),
            hallucination=self.hallucination_detector(run),
        )
        self._metrics.append(m)
        return m

    def observe_all(self, runs: Iterable[RunRecord]) -> List[RunMetrics]:
        return [self.observe(r) for r in runs]

    # --- rollups --------------------------------------------------------
    @property
    def total_tokens(self) -> int:
        return sum(m.tokens for m in self._metrics)

    @property
    def total_cost_usd(self) -> float:
        return round(sum(m.cost_usd for m in self._metrics), 6)

    @property
    def fault_rate(self) -> float:
        if not self._metrics:
            return 0.0
        return round(sum(1 for m in self._metrics if m.faulted) / len(self._metrics), 4)

    @property
    def hallucinations(self) -> List[RunMetrics]:
        return [m for m in self._metrics if m.hallucination]

    def summary(self) -> Dict[str, Any]:
        return {
            "runs": len(self._metrics),
            "total_tokens": self.total_tokens,
            "total_cost_usd": self.total_cost_usd,
            "fault_rate": self.fault_rate,
            "hallucinations": len(self.hallucinations),
        }
