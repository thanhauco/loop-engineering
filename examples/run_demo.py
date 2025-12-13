"""Drive the whole loop end to end.

Run me:

    python -m examples.run_demo

You'll watch an agent run unattended over a stream of inputs, fail on two of
them, get debugged automatically (root cause -> fix -> rerun -> regression
test), and emerge with a checker that is permanently harder to break.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from loop_engineering import CheckSuite, Harness, RepairLoop, Store

from examples.flaky_extractor import (
    CONFIG,
    ExtractorAnalyzer,
    extract_amount,
    reset_config,
)


def main() -> None:
    reset_config()

    # A stream of inputs the harness will run without anyone watching.
    stream = [
        {"text": "amount: 42"},        # fine
        {"text": "amount: $1200"},     # bug #1: currency symbol
        {"text": "amount: 7.5"},       # fine
        {"text": "amount: 1,200"},     # bug #2: thousands separator
        {"text": "amount: $1,200"},    # both bugs at once
        {"text": "amount: 99"},        # fine
    ]

    workdir = Path(tempfile.mkdtemp(prefix="loop-eng-"))
    store = Store(workdir)
    suite = CheckSuite()  # starts with just the baseline no-error check

    repair_loop = RepairLoop(
        runner=extract_amount,
        analyzer=ExtractorAnalyzer(),
        suite=suite,
        store=store,
    )
    harness = Harness(
        runner=extract_amount,
        suite=suite,
        store=store,
        repair_loop=repair_loop,
    )

    print("=" * 70)
    print("Running the agent unattended over a stream of inputs...")
    print("=" * 70)

    report = harness.run(stream)

    for i, run in enumerate(report.runs, 1):
        text = run.trace.inputs["text"]
        if not run.failures:
            print(f"[{i}] PASS   {text!r} -> {run.trace.result}")
        elif run.repair and run.repair.repaired:
            d = run.repair.diagnosis
            print(f"[{i}] BROKE  {text!r}")
            print(f"        root cause : {d.root_cause}")
            print(f"        fix        : {d.fix_summary}")
            print(f"        rerun      : {run.repair.rerun.result}")
            print(f"        locked in  : regression case {run.repair.case.case_id}")
        else:
            note = run.repair.notes if run.repair else "no repair loop"
            print(f"[{i}] FAIL   {text!r} -> unresolved ({note})")

    print("=" * 70)
    print(report.summary())
    print(f"checks in suite now: {[c.name for c in suite.checks]}")
    print(f"regression cases on disk: {len(store.load_cases())}")
    print(f"traces + cases stored under: {workdir}")
    print("=" * 70)

    print("\nProof the loop is now harder to break: replaying from a clean")
    print("config, the regression checks catch the same bugs immediately.")
    reset_config()
    replay = extract_amount({"text": "amount: $1200"})
    failures = suite.failures(replay)
    if failures:
        for v in failures:
            print(f"  caught by {v.check}: {v.detail}")
    else:
        print("  (no failures — fix still applied)")


if __name__ == "__main__":
    main()
