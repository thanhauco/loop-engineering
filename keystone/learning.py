"""Loop Learning Engine — mine failures, generate evaluators automatically.

The wards Keystone accumulates are training data. This engine reads them (and the
knowledge graph) to (a) surface recurring root causes via pattern mining and
(b) *generate new guards automatically* from those patterns — so the suite gets
stronger without anyone hand-writing a check. This is the "automatic evaluator
generation" subsystem made concrete.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Tuple

from .guard import Guard, PredicateGuard, Verdict
from .knowledge import KnowledgeGraph
from .ledger import Ledger, WardCase
from .run import RunRecord
from .ward import compile_ward


@dataclass
class Pattern:
    """A recurring root cause, mined across many wards."""

    root_cause: str
    count: int
    example_inputs: Dict[str, object]


class LearningEngine:
    """Turns accumulated wards into patterns and fresh guards."""

    def __init__(self, ledger: Ledger, knowledge: KnowledgeGraph | None = None) -> None:
        self.ledger = ledger
        self.knowledge = knowledge or KnowledgeGraph()

    def ingest(self) -> List[WardCase]:
        """Feed every stored ward into the knowledge graph."""
        cases = self.ledger.load_wards()
        for c in cases:
            self.knowledge.record_mend(c)
        return cases

    def mine_patterns(self, min_count: int = 2) -> List[Pattern]:
        """Find root causes that show up repeatedly across wards."""
        cases = self.ledger.load_wards()
        counts: Counter[str] = Counter(c.root_cause for c in cases)
        first_example = {c.root_cause: c.inputs for c in reversed(cases)}
        return [
            Pattern(root_cause=rc, count=n, example_inputs=first_example.get(rc, {}))
            for rc, n in counts.most_common()
            if n >= min_count
        ]

    def generate_guards(self) -> List[Guard]:
        """Compile every stored ward into a live guard.

        This is automatic evaluator generation: a guard the system wrote for
        itself from a real failure, with no hand-authored check.
        """
        return [compile_ward(c) for c in self.ledger.load_wards()]

    def synthesize_family_guard(self, pattern: Pattern) -> Guard:
        """Generalize a recurring pattern into one guard over a whole family.

        Where a ward watches a single exact input, this watches *any* run that
        faults on an input resembling the pattern's example (sharing a
        distinctive token) — catching siblings of a known failure, not just the
        exact case that was mended.
        """
        tokens = _tokens(pattern.example_inputs)
        name = f"learned:{_slug(pattern.root_cause)}"

        def predicate(run: RunRecord) -> bool:
            # Acceptable unless the run faulted on a resembling input.
            if not run.faulted:
                return True
            haystack = str(run.inputs).lower()
            return not any(t in haystack for t in tokens)

        return PredicateGuard(
            name=name,
            predicate=predicate,
            detail=f"matches learned failure family: {pattern.root_cause}",
        )


def _tokens(inputs: Dict[str, object]) -> List[str]:
    """Distinctive lowercased tokens (len >= 4) from an example's values."""
    words: List[str] = []
    for value in inputs.values():
        for raw in str(value).lower().split():
            word = "".join(c for c in raw if c.isalnum())
            if len(word) >= 4:
                words.append(word)
    return words


def _slug(text: str) -> str:
    return "-".join("".join(c if c.isalnum() else " " for c in text.lower()).split())[:48]
