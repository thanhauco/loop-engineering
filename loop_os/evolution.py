"""Evolution system — AutoML for agents.

Three search strategies from the spec, over one scoring objective (reliability
first, then cost/latency as tie-breakers):

* :class:`ArchitectureSearch` — discover the best agent topology (Planner+Executor
  vs Planner+Researcher+Executor vs ...).
* :class:`PromptEvolution`    — keep the best of competing prompt versions.
* :class:`WorkflowEvolution`  — discover that one loop ordering beats another.

Winners survive, losers retire. Built on Keystone's
:class:`~keystone.evolution.EvolutionEngine` so scoring is shared and honest.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List

from keystone.evolution import EvolutionEngine, EvolutionResult, Variant
from keystone.guard import GuardSuite
from keystone.run import RunRecord

Driver = Callable[[Dict[str, Any]], RunRecord]


@dataclass
class Candidate:
    """A named configuration to be scored over a shared stream."""

    label: str
    driver: Driver
    make_suite: Callable[[], GuardSuite] = GuardSuite


class _BaseSearch:
    def __init__(self) -> None:
        self._engine = EvolutionEngine()

    def _search(self, candidates: List[Candidate], stream: List[Dict[str, Any]]) -> EvolutionResult:
        variants = [Variant(c.label, c.driver, c.make_suite) for c in candidates]
        return self._engine.search(variants, stream)


class ArchitectureSearch(_BaseSearch):
    """Compare candidate agent architectures and elect the most reliable."""

    def search(self, architectures: List[Candidate], stream: List[Dict[str, Any]]) -> EvolutionResult:
        return self._search(architectures, stream)


class PromptEvolution(_BaseSearch):
    """Score prompt versions; keep the best."""

    def evolve(self, prompts: List[Candidate], stream: List[Dict[str, Any]]) -> EvolutionResult:
        return self._search(prompts, stream)


class WorkflowEvolution(_BaseSearch):
    """Score competing loop orderings; adopt the winner."""

    def evolve(self, workflows: List[Candidate], stream: List[Dict[str, Any]]) -> EvolutionResult:
        return self._search(workflows, stream)


@dataclass
class EvolutionReport:
    architecture: EvolutionResult | None = None
    prompt: EvolutionResult | None = None
    workflow: EvolutionResult | None = None

    def summary(self) -> Dict[str, Any]:
        return {
            "architecture_winner": self.architecture.winner.label if self.architecture else None,
            "prompt_winner": self.prompt.winner.label if self.prompt else None,
            "workflow_winner": self.workflow.winner.label if self.workflow else None,
        }
