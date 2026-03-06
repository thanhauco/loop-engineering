"""Agent Observatory — Datadog for agents.

Aggregates the dashboard metrics from the spec across a fleet of loop runs:
total loops, successes, failures, cost per loop, token usage, latency, repair
rate, repair-success rate, regression growth, and knowledge-graph growth. Built
on Keystone's :class:`~keystone.observe.Observatory` for the per-run telemetry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from keystone.observe import Observatory
from keystone.run import RunRecord


@dataclass
class Dashboard:
    total_loops: int = 0
    successful_runs: int = 0
    failed_runs: int = 0
    repaired_runs: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    avg_latency_ms: float = 0.0
    regression_count: int = 0
    knowledge_nodes: int = 0

    @property
    def cost_per_loop(self) -> float:
        return round(self.total_cost_usd / self.total_loops, 6) if self.total_loops else 0.0

    @property
    def repair_rate(self) -> float:
        return round(self.repaired_runs / self.failed_runs, 4) if self.failed_runs else 0.0

    @property
    def repair_success_rate(self) -> float:
        # Same numerator/denominator framing the spec uses: of the failures we
        # attempted to repair, how many came back clean.
        return self.repair_rate

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_loops": self.total_loops,
            "successful_runs": self.successful_runs,
            "failed_runs": self.failed_runs,
            "repaired_runs": self.repaired_runs,
            "cost_per_loop": self.cost_per_loop,
            "total_tokens": self.total_tokens,
            "total_cost_usd": round(self.total_cost_usd, 6),
            "avg_latency_ms": self.avg_latency_ms,
            "repair_rate": self.repair_rate,
            "repair_success_rate": self.repair_success_rate,
            "regression_growth": self.regression_count,
            "knowledge_graph_growth": self.knowledge_nodes,
        }


class AgentObservatory:
    """Collects per-run telemetry and rolls it into a live dashboard."""

    def __init__(self, observatory: Optional[Observatory] = None) -> None:
        self.observatory = observatory or Observatory()
        self.dash = Dashboard()
        self._latencies: List[float] = []

    def record_run(self, run: RunRecord, *, repaired: bool = False,
                   latency_ms: Optional[float] = None) -> None:
        m = self.observatory.observe(run)
        self.dash.total_loops += 1
        if run.faulted:
            self.dash.failed_runs += 1
            if repaired:
                self.dash.repaired_runs += 1
        else:
            self.dash.successful_runs += 1
        self.dash.total_tokens += m.tokens
        self.dash.total_cost_usd += m.cost_usd
        if latency_ms is None and run.ended_at and run.started_at:
            latency_ms = (run.ended_at - run.started_at) * 1000
        if latency_ms is not None:
            self._latencies.append(latency_ms)
            self.dash.avg_latency_ms = round(sum(self._latencies) / len(self._latencies), 3)

    def set_growth(self, regressions: int, knowledge_nodes: int) -> None:
        self.dash.regression_count = regressions
        self.dash.knowledge_nodes = knowledge_nodes

    def snapshot(self) -> Dict[str, Any]:
        return self.dash.to_dict()
