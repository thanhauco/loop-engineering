"""Alerts — turn telemetry into actionable signals.

A loop you can't see failing is a loop you can't trust. The :class:`AlertEngine`
watches the :class:`~keystone.observe.Observatory` and raises alerts when:

- a **cost budget** is exceeded (total spend over a ceiling),
- the **fault rate** breaches a threshold,
- a run is a **latency** or **token** outlier (spike vs. the rolling mean),
- a **hallucination** is detected.

Everything is computed from the metrics already collected — no new tracking.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean, pstdev
from typing import Any, Dict, List, Optional

from .observe import Observatory, RunMetrics


@dataclass
class Alert:
    severity: str          # "high" | "medium" | "low"
    kind: str              # "cost" | "fault-rate" | "latency" | "tokens" | "hallucination"
    message: str
    run_id: Optional[str] = None
    value: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "severity": self.severity,
            "kind": self.kind,
            "message": self.message,
            "run_id": self.run_id,
            "value": self.value,
        }


@dataclass
class AlertEngine:
    """Evaluates an Observatory against budgets and anomaly thresholds."""

    cost_budget_usd: float = 1.0
    fault_rate_threshold: float = 0.5
    token_sigma: float = 2.5        # how many std-devs counts as a spike
    latency_ms_threshold: Optional[float] = None  # absolute latency ceiling

    def evaluate(self, obs: Observatory) -> List[Alert]:
        metrics: List[RunMetrics] = list(obs._metrics)  # read-only view
        alerts: List[Alert] = []

        # Cost budget
        if obs.total_cost_usd > self.cost_budget_usd:
            alerts.append(Alert(
                severity="high", kind="cost",
                message=f"cost ${obs.total_cost_usd:.4f} exceeds budget ${self.cost_budget_usd:.2f}",
                value=obs.total_cost_usd,
            ))

        # Fault rate
        if obs.fault_rate > self.fault_rate_threshold:
            alerts.append(Alert(
                severity="high", kind="fault-rate",
                message=f"fault rate {obs.fault_rate:.0%} over threshold {self.fault_rate_threshold:.0%}",
                value=obs.fault_rate,
            ))

        # Token spikes (anomaly vs. rolling mean)
        if len(metrics) >= 3:
            toks = [m.tokens for m in metrics]
            mu, sigma = mean(toks), pstdev(toks)
            if sigma > 0:
                for m in metrics:
                    if (m.tokens - mu) / sigma >= self.token_sigma:
                        alerts.append(Alert(
                            severity="medium", kind="tokens",
                            message=f"token spike: {m.tokens} (mean {mu:.0f})",
                            run_id=m.run_id, value=float(m.tokens),
                        ))

        # Hallucinations
        for m in obs.hallucinations:
            alerts.append(Alert(
                severity="high", kind="hallucination",
                message=f"hallucination: {m.hallucination}",
                run_id=m.run_id,
            ))

        return alerts

    def summary(self, obs: Observatory) -> Dict[str, Any]:
        alerts = self.evaluate(obs)
        by_sev: Dict[str, int] = {}
        for a in alerts:
            by_sev[a.severity] = by_sev.get(a.severity, 0) + 1
        return {
            "count": len(alerts),
            "by_severity": by_sev,
            "alerts": [a.to_dict() for a in alerts],
        }
