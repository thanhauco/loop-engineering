"""Keystone command-line interface.

Two commands cover the CI + export workflow:

    keystone check   --ledger DIR --driver pkg.mod:fn [--reset pkg.mod:fn]
    keystone export  --ledger DIR [--pytest OUT.py] [--csv OUT.csv] [--cypher OUT.cypher]

``check`` replays every stored ward against the driver and exits non-zero if any
regressed — drop it into CI to fail the build when a known failure comes back.
``export`` writes the wards out as a runnable pytest suite, CSV, and/or Cypher.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path
from typing import Callable, Optional, Tuple

from .export import graph_to_cypher, wards_to_csv, wards_to_pytest
from .guard import GuardSuite
from .knowledge import KnowledgeGraph
from .ledger import Ledger
from .ward import compile_ward


def _load(dotted: str) -> Callable:
    """Load ``package.module:attr`` (or ``package.module.attr``)."""
    if ":" in dotted:
        mod, attr = dotted.split(":", 1)
    else:
        mod, attr = dotted.rsplit(".", 1)
    return getattr(importlib.import_module(mod), attr)


def _split_target(dotted: str) -> Tuple[str, str]:
    if ":" in dotted:
        mod, attr = dotted.split(":", 1)
    else:
        mod, attr = dotted.rsplit(".", 1)
    return mod, attr


def cmd_check(args: argparse.Namespace) -> int:
    ledger = Ledger(args.ledger)
    cases = ledger.load_wards()
    if not cases:
        print("no wards to check.")
        return 0

    driver = _load(args.driver)
    reset = _load(args.reset) if args.reset else None

    failures = []
    for c in cases:
        if reset:
            reset()
        run = driver(dict(c.inputs))
        suite = GuardSuite()
        suite.add(compile_ward(c))
        faults = suite.faults(run)
        status = "ok" if not faults else "REGRESSED"
        print(f"[{status}] ward {c.case_id}: {c.inputs}")
        if faults:
            failures.append((c, faults))

    print(f"\n{len(cases)} wards checked, {len(failures)} regressed.")
    return 1 if failures else 0


def cmd_export(args: argparse.Namespace) -> int:
    ledger = Ledger(args.ledger)
    cases = ledger.load_wards()
    wrote = []

    if args.pytest:
        mod, attr = _split_target(args.driver)
        rmod, rattr = _split_target(args.reset) if args.reset else ("", "")
        src = wards_to_pytest(
            cases, driver_import=mod, driver_attr=attr,
            reset_import=rmod, reset_attr=rattr,
        )
        Path(args.pytest).write_text(src, encoding="utf-8")
        wrote.append(args.pytest)

    if args.csv:
        Path(args.csv).write_text(wards_to_csv(cases), encoding="utf-8")
        wrote.append(args.csv)

    if args.cypher:
        kg = KnowledgeGraph()
        for c in cases:
            kg.record_mend(c)
        Path(args.cypher).write_text(graph_to_cypher(kg), encoding="utf-8")
        wrote.append(args.cypher)

    if not wrote:
        print("nothing to export — pass --pytest, --csv, and/or --cypher.")
        return 2
    print(f"exported {len(cases)} wards -> {', '.join(wrote)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="keystone", description="Keystone self-healing loop CLI")
    sub = p.add_subparsers(dest="command", required=True)

    c = sub.add_parser("check", help="replay wards; non-zero exit on regression (for CI)")
    c.add_argument("--ledger", required=True, help="ledger directory")
    c.add_argument("--driver", required=True, help="inputs->RunRecord callable, e.g. pkg.mod:fn")
    c.add_argument("--reset", default=None, help="optional state reset callable")
    c.set_defaults(func=cmd_check)

    e = sub.add_parser("export", help="export wards as pytest / csv / cypher")
    e.add_argument("--ledger", required=True, help="ledger directory")
    e.add_argument("--driver", default="examples.slug_agent:slugify_agent",
                   help="driver callable referenced by the generated pytest")
    e.add_argument("--reset", default="examples.slug_agent:reset_config",
                   help="optional reset callable referenced by the generated pytest")
    e.add_argument("--pytest", default=None, help="write a runnable pytest suite here")
    e.add_argument("--csv", default=None, help="write a CSV of wards here")
    e.add_argument("--cypher", default=None, help="write Neo4j Cypher here")
    e.set_defaults(func=cmd_export)

    return p


def main(argv: Optional[list] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
