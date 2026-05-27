"""Export wards and the knowledge graph to portable, runnable artifacts.

Every debugged failure is an asset. This module turns the accumulated wards into
things you can use *outside* Keystone:

- :func:`wards_to_pytest`  — a runnable ``test_*`` suite that locks each ward in.
- :func:`wards_to_csv`     — a flat incident/ward table for spreadsheets.
- :func:`graph_to_cypher`  — the failure knowledge graph as Neo4j statements.

The generated pytest suite imports the user's driver by dotted path and asserts
that each previously-broken input now clears its guard — so your regression net
runs in plain CI with nothing but ``pytest``.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Iterable, List

from .knowledge import KnowledgeGraph
from .ledger import WardCase


def wards_to_pytest(
    cases: Iterable[WardCase],
    *,
    driver_import: str = "examples.slug_agent",
    driver_attr: str = "slugify_agent",
    reset_import: str = "examples.slug_agent",
    reset_attr: str = "reset_config",
) -> str:
    """Render wards as a self-contained pytest module (returns source text).

    The suite is driver-agnostic: point ``driver_import``/``driver_attr`` at any
    ``inputs -> RunRecord`` callable. Each ward becomes one test that resets
    state, runs the exact failing inputs, and asserts the guard now clears.
    """
    cases = list(cases)
    lines: List[str] = []
    lines.append('"""Auto-generated regression suite from Keystone wards.')
    lines.append("")
    lines.append("Each test locks in one real, previously-debugged failure.")
    lines.append('Do not edit by hand — regenerate with `keystone export --pytest`.')
    lines.append('"""')
    lines.append("")
    lines.append("import pytest")
    lines.append("")
    lines.append("from keystone import GuardSuite, WardCase, compile_ward")
    lines.append(f"from {driver_import} import {driver_attr} as _driver")
    if reset_import and reset_attr:
        lines.append(f"from {reset_import} import {reset_attr} as _reset")
    lines.append("")
    lines.append("")
    lines.append("def _suite_for(case):")
    lines.append("    suite = GuardSuite()")
    lines.append("    suite.add(compile_ward(case))")
    lines.append("    return suite")
    lines.append("")
    lines.append("")

    for i, c in enumerate(cases):
        test_name = _safe_name(c, i)
        case_repr = json.dumps(c.to_dict(), ensure_ascii=False)
        lines.append(f"def test_{test_name}():")
        lines.append(f"    # root cause: {_one_line(c.root_cause)}")
        lines.append(f"    # fix: {_one_line(c.mend_summary)}")
        if reset_import and reset_attr:
            lines.append("    _reset()")
        lines.append(f"    case = WardCase.from_dict({case_repr})")
        lines.append("    run = _driver(dict(case.inputs))")
        lines.append("    suite = _suite_for(case)")
        lines.append("    assert suite.clears(run), f'regression: {suite.faults(run)}'")
        lines.append("")

    if not cases:
        lines.append("def test_no_wards_yet():")
        lines.append("    pytest.skip('no wards have been frozen yet')")
        lines.append("")

    return "\n".join(lines)


def wards_to_csv(cases: Iterable[WardCase]) -> str:
    """Render wards as CSV text (header + one row per ward)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["case_id", "inputs", "root_cause", "mend_summary",
                     "expectation", "source_run_id"])
    for c in cases:
        writer.writerow([
            c.case_id,
            json.dumps(c.inputs, ensure_ascii=False),
            c.root_cause,
            c.mend_summary,
            json.dumps(c.expectation, ensure_ascii=False),
            c.source_run_id,
        ])
    return buf.getvalue()


def graph_to_cypher(graph: KnowledgeGraph) -> str:
    """Render the knowledge graph as newline-joined Cypher statements."""
    return "\n".join(graph.to_cypher())


def _safe_name(case: WardCase, index: int) -> str:
    base = "".join(ch if ch.isalnum() else "_" for ch in str(case.case_id).lower())
    base = base.strip("_") or f"ward_{index}"
    return f"{base}_{index}"


def _one_line(text: str) -> str:
    return " ".join(str(text).split())[:120]
