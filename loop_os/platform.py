"""Agent Reliability Platform — the v2 endgame.

The endgame is not an agent; it's a platform that answers one question:

    "Can my AI system run unattended, detect its own failures, explain them,
     repair them, test them, and become more reliable after every incident?"

This orchestrator composes the v2 subsystems — runtime, taxonomy, multi-agent
repair pipeline, replay, observatory, evaluator factory, knowledge graph — and
runs a fleet of loop executions unattended, repairing what breaks and reporting
the reliability picture.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from keystone.diagnose import Analyst
from keystone.guard import GuardSuite
from keystone.knowledge import KnowledgeGraph
from keystone.ledger import Ledger
from keystone.run import RunRecord

from .evaluator_factory import EvaluatorFactory, FailureSample
from .observatory import AgentObservatory
from .repair_pipeline import RepairPipeline, RepairResult
from .taxonomy import FailureClassifier

Driver = Callable[[Dict[str, Any]], RunRecord]


@dataclass
class IncidentReport:
    inputs: Dict[str, Any]
    status: str  # "clear" | "repaired" | "unresolved"
    category: Optional[str]
    root_cause: Optional[str]
    ward_id: Optional[str]
    stages: List[str] = field(default_factory=list)


@dataclass
class PlatformReport:
    total: int
    clear: int
    repaired: int
    unresolved: int
    incidents: List[IncidentReport]
    dashboard: Dict[str, Any]
    failure_taxonomy: Dict[str, int]
    generated_evaluators: List[str]

    @property
    def reliability(self) -> float:
        """Share of runs that ended clean (first try or after repair)."""
        good = self.clear + self.repaired
        return round(good / self.total, 4) if self.total else 1.0

    def answers_the_question(self) -> bool:
        """Did the platform run unattended and resolve every incident?"""
        return self.unresolved == 0 and self.total > 0

    def summary(self) -> str:
        return (
            f"{self.total} loops | {self.clear} clear | {self.repaired} repaired | "
            f"{self.unresolved} unresolved | reliability {self.reliability:.0%}"
        )


class AgentReliabilityPlatform:
    """Runs loops unattended; detects, explains, repairs, tests, and learns."""

    def __init__(
        self,
        driver: Driver,
        analyst: Analyst,
        ledger: Ledger,
        *,
        suite: Optional[GuardSuite] = None,
        knowledge: Optional[KnowledgeGraph] = None,
        classifier: Optional[FailureClassifier] = None,
    ) -> None:
        self.driver = driver
        self.suite = suite or GuardSuite()
        self.knowledge = knowledge or KnowledgeGraph()
        self.classifier = classifier or FailureClassifier()
        self.observatory = AgentObservatory()
        self.factory = EvaluatorFactory(self.classifier)
        self.ledger = ledger
        self.pipeline = RepairPipeline(
            driver, analyst, self.suite, ledger,
            knowledge=self.knowledge, classifier=self.classifier,
        )
        self._knowledge_nodes = 0
        self._failure_samples: List[FailureSample] = []

    def run(self, stream: List[Dict[str, Any]]) -> PlatformReport:
        incidents: List[IncidentReport] = []
        faults_seen: List[str] = []
        clear = repaired = unresolved = 0

        for inputs in stream:
            run = self.driver(dict(inputs))

            if self.suite.clears(run):
                clear += 1
                self.observatory.record_run(run, repaired=False)
                incidents.append(IncidentReport(dict(inputs), "clear", None, None, None))
                continue

            step = run.faulting_step
            fault_text = (step.fault if step else run.fault) or ""
            faults_seen.append(fault_text)
            self._failure_samples.append(FailureSample(dict(inputs), fault_text))

            result: RepairResult = self.pipeline.run(run)
            self._knowledge_nodes += result.knowledge_nodes
            self.observatory.record_run(run, repaired=result.repaired)

            if result.repaired:
                repaired += 1
                status = "repaired"
            else:
                unresolved += 1
                status = "unresolved"

            incidents.append(IncidentReport(
                inputs=dict(inputs),
                status=status,
                category=result.classification.category.value if result.classification else None,
                root_cause=result.root_cause,
                ward_id=result.ward_id,
                stages=result.stages,
            ))

        self.observatory.set_growth(len(self.ledger.load_wards()), self._knowledge_nodes)

        generated = []
        if self._failure_samples:
            generated = [g.name for g in self.factory.create_all(self._failure_samples)]

        return PlatformReport(
            total=len(stream),
            clear=clear,
            repaired=repaired,
            unresolved=unresolved,
            incidents=incidents,
            dashboard=self.observatory.snapshot(),
            failure_taxonomy=self.classifier.tally(faults_seen),
            generated_evaluators=generated,
        )
