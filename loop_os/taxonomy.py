"""Failure taxonomy — store and classify every failure.

A loop running at scale fails in many distinct ways, and you cannot repair what
you cannot name. This module defines the failure categories from the spec and a
keyword-based :class:`FailureClassifier` that buckets a fault string into one.
The classifier is pluggable: swap in a model-backed one behind the same call.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Tuple


class FailureCategory(str, Enum):
    PROMPT = "prompt"
    CONTEXT = "context"
    RETRIEVAL = "retrieval"
    TOOL = "tool"
    MEMORY = "memory"
    REASONING = "reasoning"
    PLANNING = "planning"
    EXECUTION = "execution"
    API = "api"
    HALLUCINATION = "hallucination"
    SAFETY = "safety"
    COST = "cost"
    LATENCY = "latency"
    INFRASTRUCTURE = "infrastructure"
    UNKNOWN = "unknown"


# Ordered keyword rules. First category whose keywords match wins.
_RULES: List[Tuple[FailureCategory, Tuple[str, ...]]] = [
    (FailureCategory.RETRIEVAL, ("retrieval", "empty context", "no documents", "index")),
    (FailureCategory.HALLUCINATION, ("hallucinat", "fabricat", "made up", "citation")),
    (FailureCategory.TOOL, ("tool", "function call", "api call failed", "schema")),
    (FailureCategory.MEMORY, ("memory", "forgot", "context window", "truncat")),
    (FailureCategory.PLANNING, ("plan", "no step", "loop did not")),
    (FailureCategory.REASONING, ("reason", "logic", "contradiction", "invalid slug")),
    (FailureCategory.API, ("http", "status code", "timeout connecting", "429", "500")),
    (FailureCategory.SAFETY, ("unsafe", "policy", "jailbreak", "toxic")),
    (FailureCategory.COST, ("budget", "too expensive", "cost limit", "token limit")),
    (FailureCategory.LATENCY, ("slow", "latency", "deadline", "timed out")),
    (FailureCategory.INFRASTRUCTURE, ("infra", "oom", "disk", "network", "crash")),
    (FailureCategory.CONTEXT, ("context", "missing field", "prompt context")),
    (FailureCategory.PROMPT, ("prompt", "instruction", "format")),
    (FailureCategory.EXECUTION, ("execution", "runtime error", "exception", "could not parse")),
]


@dataclass
class Classification:
    category: FailureCategory
    fault: str
    matched: str = ""


@dataclass
class FailureClassifier:
    """Buckets a fault string into a :class:`FailureCategory`."""

    rules: List[Tuple[FailureCategory, Tuple[str, ...]]] = field(
        default_factory=lambda: list(_RULES)
    )

    def classify(self, fault: str) -> Classification:
        text = (fault or "").lower()
        for category, keywords in self.rules:
            for kw in keywords:
                if kw in text:
                    return Classification(category=category, fault=fault, matched=kw)
        return Classification(category=FailureCategory.UNKNOWN, fault=fault)

    def tally(self, faults: List[str]) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for f in faults:
            cat = self.classify(f).category.value
            counts[cat] = counts.get(cat, 0) + 1
        return counts
