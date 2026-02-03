"""End-to-end tests for the repair loop and harness."""

import tempfile
from pathlib import Path

import pytest

from loop_engineering import CheckSuite, Harness, RepairLoop, Store

from examples.flaky_extractor import (
    CONFIG,
    ExtractorAnalyzer,
    extract_amount,
    reset_config,
)


@pytest.fixture(autouse=True)
def clean_config():
    reset_config()
    yield
    reset_config()


@pytest.fixture
def store():
    return Store(Path(tempfile.mkdtemp(prefix="loop-eng-test-")))


def _make_harness(store):
    suite = CheckSuite()
    repair = RepairLoop(
        runner=extract_amount,
        analyzer=ExtractorAnalyzer(),
        suite=suite,
        store=store,
    )
    harness = Harness(extract_amount, suite, store, repair)
    return harness, suite


def test_clean_input_passes_first_try(store):
    harness, _ = _make_harness(store)
    report = harness.run([{"text": "amount: 42"}])
    assert report.passed_first_try == 1
    assert report.runs[0].trace.result == {"amount": 42.0}


def test_currency_bug_is_repaired_and_locked_in(store):
    harness, suite = _make_harness(store)
    report = harness.run([{"text": "amount: $1200"}])

    run = report.runs[0]
    assert run.repair is not None
    assert run.repair.repaired
    assert run.repair.rerun.result == {"amount": 1200.0}

    # A regression check now exists and is persisted.
    assert any(c.name.startswith("regression:") for c in suite.checks)
    assert len(store.load_cases()) == 1


def test_regression_catches_same_bug_after_config_reset(store):
    harness, suite = _make_harness(store)
    harness.run([{"text": "amount: $1200"}])

    # Simulate the bug coming back (config regressed to broken state).
    reset_config()
    replayed = extract_amount({"text": "amount: $1200"})
    failures = suite.failures(replayed)
    assert any(v.check.startswith("regression:") for v in failures)


def test_full_stream_repairs_all_bugs(store):
    harness, _ = _make_harness(store)
    stream = [
        {"text": "amount: 42"},
        {"text": "amount: $1200"},
        {"text": "amount: 1,200"},
        {"text": "amount: $1,200"},
        {"text": "amount: 99"},
    ]
    report = harness.run(stream)
    assert report.unresolved == 0
    assert report.repaired >= 2


def test_rejected_fix_is_not_applied(store):
    suite = CheckSuite()
    repair = RepairLoop(
        runner=extract_amount,
        analyzer=ExtractorAnalyzer(),
        suite=suite,
        store=store,
        approve=lambda diagnosis: False,
    )
    harness = Harness(extract_amount, suite, store, repair)
    report = harness.run([{"text": "amount: $1200"}])

    run = report.runs[0]
    assert run.repair is not None
    assert not run.repair.repaired
    assert CONFIG["strip_currency_symbols"] is False


def test_unrepairable_failure_stays_unresolved(store):
    harness, _ = _make_harness(store)
    # No 'amount' field -> failure in 'parse', which the analyzer won't touch.
    report = harness.run([{"text": "no field here"}])
    run = report.runs[0]
    assert not run.ok
    assert run.repair is not None
    assert not run.repair.repaired
