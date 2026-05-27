"""A model-backed Analyst seam, with a deterministic offline fallback.

Keystone's repair brain is the :class:`~keystone.diagnose.Analyst` protocol.
:class:`LLMAnalyst` lets you plug a real model in *without* taking a hard
dependency on any SDK: you pass a ``complete(prompt) -> str`` callable. If no
callable is supplied (or it errors), it falls back to a wrapped deterministic
analyst, so the loop always runs offline and in CI.

The model is asked to return JSON ``{"root_cause": ..., "mend": ...}``; the
applied change still comes from the fallback analyst's :class:`Diagnosis` so the
mend is executable and safe (the model explains, the code fixes). This keeps the
human-approval gate meaningful and avoids executing arbitrary model output.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable, List, Optional

from .diagnose import Analyst, Diagnosis
from .guard import Verdict
from .run import RunRecord

# A minimal completion function: prompt in, text out. Wrap any SDK here.
CompleteFn = Callable[[str], str]


def default_prompt(run: RunRecord, faults: List[Verdict]) -> str:
    step = run.faulting_step
    fault = (step.fault if step else run.fault) or "unknown"
    return (
        "You are a root-cause analyst for an autonomous agent loop.\n"
        f"Inputs: {json.dumps(run.inputs)}\n"
        f"Faulting step: {step.name if step else 'run'}\n"
        f"Fault: {fault}\n"
        "Reply with JSON: {\"root_cause\": str, \"mend\": str}.\n"
    )


@dataclass
class LLMAnalyst:
    """Wraps a fallback Analyst with optional model-generated explanations."""

    fallback: Analyst
    complete: Optional[CompleteFn] = None
    prompt_fn: Callable[[RunRecord, List[Verdict]], str] = default_prompt

    def diagnose(self, run: RunRecord, faults: List[Verdict]) -> Optional[Diagnosis]:
        base = self.fallback.diagnose(run, faults)
        if base is None or self.complete is None:
            return base

        # Ask the model for a better explanation; keep the executable fix from
        # the deterministic analyst (the model explains, the code fixes).
        try:
            raw = self.complete(self.prompt_fn(run, faults))
            data = _parse_json(raw)
            root_cause = data.get("root_cause") or base.root_cause
            mend = data.get("mend") or base.mend_summary
        except Exception:
            return base  # any model error -> deterministic behavior

        return Diagnosis(
            root_cause=root_cause,
            mend_summary=mend,
            apply=base.apply,
            expectation=base.expectation,
            confidence=base.confidence,
        )


def _parse_json(text: str) -> dict:
    text = text.strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]
    return json.loads(text)
