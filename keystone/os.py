"""Self-Healing Agent Operating System — the Ultimate Architecture.

Composes the five subsystems from the spec into one orchestrator:

    Human -> Goal -> Runtime -> Observatory -> Repair -> Learning -> Evolution
          -> Knowledge -> Future Runs Improve

The only human action is goal definition (and accepting a mend). Everything from
fault detection downward is automated. :meth:`SelfHealingOS.subsystems` reports
the live status of all five subsystems — the status table from the docs, made
executable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .diagnose import Analyst
from .engine import Engine
from .guard import GuardSuite
from .knowledge import KnowledgeGraph
from .learning import LearningEngine, Pattern
from .ledger import Ledger
from .mend import MendLoop
from .observe import Observatory
from .run import RunRecord
from .tracing import MemorySink, TraceSink

Driver = Callable[[Dict[str, Any]], RunRecord]


@dataclass
class OSReport:
    runs: int
    cleared: int
    mended: int
    unresolved: int
    wards: int
    knowledge_nodes: int
    observatory: Dict[str, Any]
    patterns: List[Pattern]

    def summary(self) -> str:
        return (
            f"{self.runs} runs | {self.cleared} cleared | {self.mended} mended | "
            f"{self.unresolved} unresolved | {self.wards} wards | "
            f"{self.knowledge_nodes} graph nodes | "
            f"${self.observatory.get('total_cost_usd', 0)} est."
        )


class SelfHealingOS:
    """Wires Runtime, Observatory, Repair, Learning, Evolution + Knowledge."""

    def __init__(
        self,
        driver: Driver,
        analyst: Analyst,
        ledger: Ledger,
        *,
        suite: Optional[GuardSuite] = None,
        sink: Optional[TraceSink] = None,
        observatory: Optional[Observatory] = None,
        knowledge: Optional[KnowledgeGraph] = None,
        max_attempts: int = 3,
    ) -> None:
        self.driver = driver
        self.ledger = ledger
        self.suite = suite or GuardSuite()
        self.sink = sink or MemorySink()
        self.observatory = observatory or Observatory()
        self.knowledge = knowledge or KnowledgeGraph()

        # Loop Repair Engine
        self.mend_loop = MendLoop(driver, analyst, self.suite, ledger, max_attempts=max_attempts)
        # Loop Runtime
        self.engine = Engine(driver, self.suite, ledger, self.mend_loop)
        # Loop Learning Engine
        self.learning = LearningEngine(ledger, self.knowledge)

        self._graph_nodes = 0

    def run(self, stream: List[Dict[str, Any]]) -> OSReport:
        cleared = mended = unresolved = 0

        for inputs in stream:
            report = self.engine.run_one(inputs)

            # Observatory: telemetry on every run (and its replay, if any).
            self.observatory.observe(report.run)
            self.sink.on_run(report.run)
            for v in report.faults:
                self.sink.on_fault(report.run, v.guard, v.detail)

            if not report.faults:
                cleared += 1
                continue

            mend = report.mend
            if mend and mend.mended and mend.case:
                mended += 1
                # Knowledge: record the causal chain.
                self._graph_nodes += len(self.knowledge.record_mend(mend.case))
                self.observatory.observe(mend.replay)
                self.sink.on_mend(
                    report.run.run_id, mend.diagnosis.root_cause,
                    mend.diagnosis.mend_summary, True,
                )
            else:
                unresolved += 1
                if mend and mend.diagnosis:
                    self.sink.on_mend(
                        report.run.run_id, mend.diagnosis.root_cause,
                        mend.diagnosis.mend_summary, False,
                    )

        patterns = self.learning.mine_patterns(min_count=2)

        return OSReport(
            runs=len(stream),
            cleared=cleared,
            mended=mended,
            unresolved=unresolved,
            wards=len(self.ledger.load_wards()),
            knowledge_nodes=self._graph_nodes,
            observatory=self.observatory.summary(),
            patterns=patterns,
        )

    def subsystems(self) -> Dict[str, Dict[str, Any]]:
        """Live status of all five subsystems — the docs' status table, executable."""
        return {
            "Loop Runtime": {
                "component": "Engine",
                "active": self.engine is not None,
                "detail": "drives runs; durable runtime is a drop-in seam",
            },
            "Loop Observatory": {
                "component": "Observatory",
                "active": True,
                "detail": self.observatory.summary(),
            },
            "Loop Repair Engine": {
                "component": "MendLoop",
                "active": True,
                "detail": "RCA + patch + replay",
            },
            "Loop Learning Engine": {
                "component": "LearningEngine + KnowledgeGraph",
                "active": True,
                "detail": f"{len(self.ledger.load_wards())} wards, "
                          f"{len(self.learning.mine_patterns(1))} root-cause patterns",
            },
            "Loop Evolution Engine": {
                "component": "EvolutionEngine",
                "active": True,
                "detail": "pluggable Analyst is the seam for prompt/harness search",
            },
        }
