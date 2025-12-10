"""A small agent that fails in realistic ways, plus an analyzer that repairs it.

The agent extracts a numeric ``amount`` from a free-text line. It ships with two
bugs that are only triggered by certain inputs — exactly the kind of failure you
would never see in the single run you happened to be watching, but that shows up
once a loop runs unattended over a stream.

The :class:`ExtractorAnalyzer` plays the role of the built-in debugging agent:
it reads the failing trace, names a root cause, and proposes a concrete diff
(here, toggling a feature flag the extractor reads at runtime).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from loop_engineering.checker import Verdict
from loop_engineering.repair import Diagnosis
from loop_engineering.trace import Trace

# These flags stand in for "the code". An approved fix flips a flag, which is a
# stand-in for applying a diff. In a real system the analyzer would emit a patch.
CONFIG: Dict[str, bool] = {
    "strip_currency_symbols": False,  # bug #1: '$' breaks float parsing
    "handle_thousands_separator": False,  # bug #2: '1,200' breaks float parsing
}


def reset_config() -> None:
    CONFIG["strip_currency_symbols"] = False
    CONFIG["handle_thousands_separator"] = False


_AMOUNT_RE = re.compile(r"amount[:=]\s*(\S+)", re.IGNORECASE)


def extract_amount(inputs: Dict[str, Any]) -> Trace:
    """The agent under test. Produces a trace whether it succeeds or fails."""
    text = inputs.get("text", "")
    trace = Trace(inputs=dict(inputs))

    parse = trace.step("parse", text=text)
    match = _AMOUNT_RE.search(text)
    if not match:
        parse.error = "no amount field found"
        parse.ended_at = parse.started_at
        return trace.finish(error=parse.error)
    raw = match.group(1)
    parse.output = raw
    parse.ended_at = parse.started_at

    normalize = trace.step("normalize", raw=raw)
    token = raw
    if CONFIG["strip_currency_symbols"]:
        token = token.lstrip("$€£")
    if CONFIG["handle_thousands_separator"]:
        token = token.replace(",", "")
    normalize.output = token
    normalize.ended_at = normalize.started_at

    cast = trace.step("cast", token=token)
    try:
        amount = float(token)
    except ValueError as exc:
        cast.error = f"could not parse amount from {token!r}: {exc}"
        cast.ended_at = cast.started_at
        return trace.finish(error=cast.error)
    cast.output = amount
    cast.ended_at = cast.started_at

    return trace.finish(result={"amount": amount})


class ExtractorAnalyzer:
    """Reads a failing trace and proposes a flag flip that fixes it.

    Deterministic on purpose: the loop must be runnable and testable offline.
    Replace ``diagnose`` with an LLM call that returns a real diff to make this
    production-grade.
    """

    def diagnose(self, trace: Trace, failures: List[Verdict]) -> Optional[Diagnosis]:
        step = trace.failing_step
        if step is None or step.name != "cast":
            return None
        token = step.inputs.get("token", "")

        if any(sym in token for sym in "$€£"):
            return Diagnosis(
                root_cause=(
                    "currency symbol reached float() because "
                    "strip_currency_symbols was off"
                ),
                fix_summary="enable strip_currency_symbols in normalize step",
                apply=lambda: CONFIG.__setitem__("strip_currency_symbols", True),
                expectation={"amount": _expected_amount(trace)},
                confidence=0.9,
            )

        if "," in token:
            return Diagnosis(
                root_cause=(
                    "thousands separator reached float() because "
                    "handle_thousands_separator was off"
                ),
                fix_summary="enable handle_thousands_separator in normalize step",
                apply=lambda: CONFIG.__setitem__("handle_thousands_separator", True),
                expectation={"amount": _expected_amount(trace)},
                confidence=0.9,
            )

        return None


def _expected_amount(trace: Trace) -> float:
    """Compute what the amount *should* be, used to lock in the regression."""
    raw = trace.inputs.get("text", "")
    match = _AMOUNT_RE.search(raw)
    token = match.group(1) if match else "0"
    token = token.lstrip("$€£").replace(",", "")
    try:
        return float(token)
    except ValueError:
        return 0.0
