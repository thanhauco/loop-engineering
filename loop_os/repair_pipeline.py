"""Multi-agent repair pipeline — the explicit agent chain from the spec.

    Trace -> Root Cause Agent -> Patch Agent -> Replay Agent
          -> Evaluator Agent -> Regression Agent -> Knowledge Graph

Each agent is a small, single-responsibility unit so the pipeline is legible and
each stage is independently swappable for a model-backed implementation. The
pipeline is built on Keystone primitives (Analyst, GuardSuite, Ward, Ledger,
KnowledgeGraph) and the v2 ReplayEngine and FailureClassifier.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from keystone.diagnose import Analyst, Diagnosis
from keystone.guard import GuardSuite
from keystone.knowledge import KnowledgeGraph
from keystone.ledger import Ledger, WardCase
from keystone.run import RunRecord
from keystone.ward import compile_ward

from .replay import ReplayEngine
from .taxonomy import Classification, FailureClassifier

Driver = Callable[[Dict[str, Any]], RunRecord]


@dataclass
class RepairResult:
    repaired: bool
    classification: Optional[Classification]
    root_cause: Optional[str]
    patch: Optional[str]
    replay: Optional[RunRecord]
    ward_id: Optional[str]
    knowledge_nodes: int
    stages: List[str] = field(default_factory=list)
    notes: str = ""


class RootCauseAgent:
    """Reads a faulty trace, names the root cause (and its category)."""

    def __init__(self, analyst: Analyst, classifier: FailureClassifier) -> None:
        self.analyst = analyst
        self.classifier = classifier

    def run(self, run: RunRecord, suite: GuardSuite) -> tuple[Optional[Diagnosis], Classification]:
        step = run.faulting_step
        fault_text = (step.fault if step else run.fault) or ""
        classification = self.classifier.classify(fault_text)
        diagnosis = self.analyst.diagnose(run, suite.faults(run))
        return diagnosis, classification


class PatchAgent:
    """Applies the accepted change carried by a diagnosis."""

    def run(self, diagnosis: Diagnosis) -> str:
        diagnosis.apply()
        return diagnosis.mend_summary


class ReplayAgent:
    """Re-runs the exact captured inputs after a patch."""

    def __init__(self, replay_engine: ReplayEngine) -> None:
        self.replay_engine = replay_engine

    def run(self, run: RunRecord) -> RunRecord:
        self.replay_engine.capture(run)
        return self.replay_engine.run(run.run_id)


class EvaluatorAgent:
    """Judges the replay against the full guard suite."""

    def run(self, replay: RunRecord, suite: GuardSuite) -> bool:
        return suite.clears(replay)


class RegressionAgent:
    """Freezes a verified fix into a permanent ward + guard."""

    def __init__(self, ledger: Ledger, suite: GuardSuite) -> None:
        self.ledger = ledger
        self.suite = suite

    def run(self, original: RunRecord, diagnosis: Diagnosis) -> WardCase:
        case = WardCase(
            case_id=original.run_id[:12],
            inputs=dict(original.inputs),
            root_cause=diagnosis.root_cause,
            mend_summary=diagnosis.mend_summary,
            expectation=diagnosis.expectation,
            source_run_id=original.run_id,
        )
        self.ledger.add_ward(case)
        self.suite.add(compile_ward(case))
        return case


class RepairPipeline:
    """Orchestrates the five repair agents and the knowledge graph."""

    def __init__(
        self,
        driver: Driver,
        analyst: Analyst,
        suite: GuardSuite,
        ledger: Ledger,
        *,
        knowledge: Optional[KnowledgeGraph] = None,
        classifier: Optional[FailureClassifier] = None,
        replay_engine: Optional[ReplayEngine] = None,
    ) -> None:
        self.suite = suite
        self.knowledge = knowledge or KnowledgeGraph()
        self.replay_engine = replay_engine or ReplayEngine(driver)
        self.rca = RootCauseAgent(analyst, classifier or FailureClassifier())
        self.patcher = PatchAgent()
        self.replayer = ReplayAgent(self.replay_engine)
        self.evaluator = EvaluatorAgent()
        self.regression = RegressionAgent(ledger, suite)

    def run(self, run: RunRecord) -> RepairResult:
        stages: List[str] = []
        if self.suite.clears(run):
            return RepairResult(False, None, None, None, None, None, 0, stages, "already clears")

        # 1) Root cause + classification
        stages.append("root-cause")
        diagnosis, classification = self.rca.run(run, self.suite)
        if diagnosis is None:
            return RepairResult(
                False, classification, None, None, None, None, 0, stages,
                "no diagnosis",
            )

        # 2) Patch
        stages.append("patch")
        patch = self.patcher.run(diagnosis)

        # 3) Replay exact inputs
        stages.append("replay")
        replay = self.replayer.run(run)

        # 4) Evaluate
        stages.append("evaluate")
        if not self.evaluator.run(replay, self.suite):
            return RepairResult(
                False, classification, diagnosis.root_cause, patch, replay, None, 0,
                stages, "replay still faults",
            )

        # 5) Regression + 6) knowledge graph
        stages.append("regression")
        case = self.regression.run(run, diagnosis)
        stages.append("knowledge")
        nodes = self.knowledge.record_mend(case)

        return RepairResult(
            repaired=True,
            classification=classification,
            root_cause=diagnosis.root_cause,
            patch=patch,
            replay=replay,
            ward_id=case.case_id,
            knowledge_nodes=len(nodes),
            stages=stages,
            notes="repaired",
        )
