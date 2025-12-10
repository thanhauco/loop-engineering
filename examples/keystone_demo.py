"""Drive Keystone end to end from the terminal.

Run me:

    python -m examples.keystone_demo

You'll watch an agent slugify a stream of titles unattended, fault on the tricky
ones, and get mended automatically (fault -> diagnosis -> mend -> replay -> ward)
until the guard suite is permanently harder to break.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from keystone import Engine, GuardSuite, Ledger, MendLoop

from examples.slug_agent import SlugAnalyst, reset_config, slugify_agent


def main() -> None:
    reset_config()

    stream = [
        {"title": "Hello World"},          # clears
        {"title": "Café Mornings"},        # bug A: accents
        {"title": "Plain Title"},          # clears
        {"title": "Tom & Jerry"},          # bug B: ampersand
        {"title": "Crème & Sugar"},        # both bugs at once
        {"title": "Already-Fine"},         # clears
    ]

    workdir = Path(tempfile.mkdtemp(prefix="keystone-"))
    ledger = Ledger(workdir)
    suite = GuardSuite()  # starts with only the baseline no-fault guard

    mend_loop = MendLoop(
        driver=slugify_agent,
        analyst=SlugAnalyst(),
        suite=suite,
        ledger=ledger,
    )
    engine = Engine(slugify_agent, suite, ledger, mend_loop)

    line = "=" * 72
    print(line)
    print("Keystone — running the agent unattended over a stream of titles")
    print(line)

    report = engine.run(stream)

    for i, r in enumerate(report.runs, 1):
        title = r.run.inputs["title"]
        if not r.faults:
            print(f"[{i}] CLEAR     {title!r:<22} -> {r.run.result}")
        elif r.mend and r.mend.mended:
            d = r.mend.diagnosis
            print(f"[{i}] FAULT     {title!r}")
            print(f"      root cause : {d.root_cause}")
            print(f"      mend       : {d.mend_summary}")
            print(f"      replay     : {r.mend.replay.result}")
            print(f"      warded     : {r.mend.case.case_id}")
        else:
            note = r.mend.notes if r.mend else "no mend loop"
            print(f"[{i}] UNRESOLVED {title!r} ({note})")

    print(line)
    print(report.summary())
    print(f"guards now: {[g.name for g in suite.guards]}")
    print(f"wards on disk: {len(ledger.load_wards())}")
    print(f"ledger: {workdir}")
    print(line)

    print("\nProof the loop is now harder to break: replaying from a clean")
    print("config, the wards catch the same faults instantly.")
    reset_config()
    replay = slugify_agent({"title": "Café Mornings"})
    for v in suite.faults(replay):
        print(f"  caught by {v.guard}: {v.detail}")


if __name__ == "__main__":
    main()
