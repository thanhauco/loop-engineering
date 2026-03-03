"""Evaluator Factory — generate evaluators from failures, don't hand-write them.

Manually authoring evaluators doesn't scale and always lags real failures. The
factory reads a batch of failures (faults + the inputs that produced them) and
emits a fresh :class:`~keystone.guard.Guard` that catches that failure family —
closing the analysis → new-evaluator → deploy loop automatically.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from keystone.guard import Guard, PredicateGuard
from keystone.run import RunRecord

from .taxonomy import FailureCategory, FailureClassifier


@dataclass
class FailureSample:
    inputs: Dict[str, Any]
    fault: str


@dataclass
class GeneratedEvaluator:
    name: str
    category: FailureCategory
    guard: Guard
    rationale: str


class EvaluatorFactory:
    """Synthesizes guards from observed failures."""

    def __init__(self, classifier: FailureClassifier | None = None) -> None:
        self.classifier = classifier or FailureClassifier()

    def create(self, failures: List[FailureSample]) -> GeneratedEvaluator:
        """Generate one evaluator covering the dominant failure category."""
        if not failures:
            raise ValueError("cannot generate an evaluator from zero failures")

        tally: Dict[FailureCategory, int] = {}
        for f in failures:
            cat = self.classifier.classify(f.fault).category
            tally[cat] = tally.get(cat, 0) + 1
        category = max(tally, key=tally.get)  # type: ignore[arg-type]

        # Distinctive tokens shared by the failing inputs of that category.
        tokens = _shared_tokens(
            f.inputs for f in failures if self.classifier.classify(f.fault).category == category
        )
        name = f"generated:{category.value}"

        def predicate(run: RunRecord) -> bool:
            if not run.faulted:
                return True
            haystack = (str(run.inputs) + " " + (run.fault or "")).lower()
            step = run.faulting_step
            if step and step.fault:
                haystack += " " + step.fault.lower()
            # Flag only when this run resembles the learned failure family.
            return not any(t in haystack for t in tokens) if tokens else not run.faulted

        return GeneratedEvaluator(
            name=name,
            category=category,
            guard=PredicateGuard(name=name, predicate=predicate,
                                 detail=f"generated from {len(failures)} {category.value} failures"),
            rationale=f"dominant category {category.value} over {len(failures)} samples",
        )

    def create_all(self, failures: List[FailureSample]) -> List[GeneratedEvaluator]:
        """One evaluator per distinct failure category present."""
        by_cat: Dict[FailureCategory, List[FailureSample]] = {}
        for f in failures:
            cat = self.classifier.classify(f.fault).category
            by_cat.setdefault(cat, []).append(f)
        return [self.create(samples) for samples in by_cat.values()]


def _shared_tokens(inputs_iter) -> List[str]:
    sets: List[set] = []
    for inp in inputs_iter:
        words = set()
        for v in inp.values():
            for raw in str(v).lower().split():
                w = "".join(c for c in raw if c.isalnum())
                if len(w) >= 4:
                    words.add(w)
        sets.append(words)
    if not sets:
        return []
    common = set.intersection(*sets) if len(sets) > 1 else sets[0]
    return sorted(common)
