"""loop-engineering: design loops you can actually walk away from.

The leverage point moved from prompting to designing loops. One job survives
every layer you stack up — closing the loop on failure. This package gives that
job a home:

- :mod:`loop_engineering.trace`      capture every run
- :mod:`loop_engineering.checker`    the thing you must trust before you leave
- :mod:`loop_engineering.repair`     failure -> root cause -> fix -> rerun -> test
- :mod:`loop_engineering.regression` lock each debugged failure out for good
- :mod:`loop_engineering.harness`    run unattended, route failures to repair
- :mod:`loop_engineering.store`      remember failures across restarts
"""

from .checker import CheckSuite, Checker, FunctionCheck, NoErrorCheck, Verdict
from .harness import Harness, HarnessReport, RunReport
from .repair import (
    Analyzer,
    Diagnosis,
    RepairLoop,
    RepairOutcome,
    auto_approve,
)
from .regression import RegressionCheck, case_to_check
from .store import RegressionCase, Store
from .trace import Step, Trace

__all__ = [
    "Trace",
    "Step",
    "Checker",
    "CheckSuite",
    "FunctionCheck",
    "NoErrorCheck",
    "Verdict",
    "Analyzer",
    "Diagnosis",
    "RepairLoop",
    "RepairOutcome",
    "auto_approve",
    "RegressionCase",
    "RegressionCheck",
    "case_to_check",
    "Store",
    "Harness",
    "HarnessReport",
    "RunReport",
]

__version__ = "1.0.0"
