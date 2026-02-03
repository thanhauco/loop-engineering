"""Tests for Keystone: run capture, guards, mend loop, wards, engine."""

import tempfile
from pathlib import Path

import pytest

from keystone import Engine, GuardSuite, Ledger, MendLoop, PredicateGuard
from keystone.run import RunRecord

from examples.slug_agent import CONFIG, SlugAnalyst, reset_config, slugify_agent


@pytest.fixture(autouse=True)
def clean_config():
    reset_config()
    yield
    reset_config()


@pytest.fixture
def ledger():
    return Ledger(Path(tempfile.mkdtemp(prefix="keystone-test-")))


def _engine(ledger):
    suite = GuardSuite()
    mend = MendLoop(slugify_agent, SlugAnalyst(), suite, ledger)
    return Engine(slugify_agent, suite, ledger, mend), suite


# --- run + guard ----------------------------------------------------
def test_clean_title_clears_first_try(ledger):
    engine, _ = _engine(ledger)
    report = engine.run([{"title": "Hello World"}])
    assert report.cleared == 1
    assert report.runs[0].run.result == {"slug": "hello-world"}


def test_predicate_guard_that_raises_is_a_fault():
    def boom(_):
        raise RuntimeError("kaboom")

    suite = GuardSuite(guards=[PredicateGuard("boom", boom)])
    run = RunRecord(inputs={}).settle(result={})
    faults = suite.faults(run)
    assert faults and "kaboom" in faults[0].detail


def test_guard_suite_add_replaces_same_name():
    suite = GuardSuite()
    suite.add(PredicateGuard("dup", lambda r: True))
    suite.add(PredicateGuard("dup", lambda r: False))
    assert [g.name for g in suite.guards].count("dup") == 1


# --- mend loop ------------------------------------------------------
def test_accent_fault_is_mended_and_warded(ledger):
    engine, suite = _engine(ledger)
    report = engine.run([{"title": "Café Mornings"}])

    r = report.runs[0]
    assert r.mend and r.mend.mended
    assert r.mend.replay.result == {"slug": "cafe-mornings"}
    assert any(g.name.startswith("ward:") for g in suite.guards)
    assert len(ledger.load_wards()) == 1


def test_ampersand_fault_is_mended(ledger):
    engine, _ = _engine(ledger)
    report = engine.run([{"title": "Tom & Jerry"}])
    r = report.runs[0]
    assert r.mend and r.mend.mended
    assert r.mend.replay.result == {"slug": "tom-and-jerry"}


def test_ward_catches_same_fault_after_reset(ledger):
    engine, suite = _engine(ledger)
    engine.run([{"title": "Café Mornings"}])

    reset_config()  # simulate the bug regressing
    replay = slugify_agent({"title": "Café Mornings"})
    faults = suite.faults(replay)
    assert any(v.guard.startswith("ward:") for v in faults)


def test_full_stream_resolves_everything(ledger):
    engine, _ = _engine(ledger)
    stream = [
        {"title": "Hello World"},
        {"title": "Café Mornings"},
        {"title": "Tom & Jerry"},
        {"title": "Crème & Sugar"},
        {"title": "Already-Fine"},
    ]
    report = engine.run(stream)
    assert report.unresolved == 0
    assert report.mended >= 2


def test_declined_mend_is_not_applied(ledger):
    suite = GuardSuite()
    mend = MendLoop(slugify_agent, SlugAnalyst(), suite, ledger, accept=lambda d: False)
    engine = Engine(slugify_agent, suite, ledger, mend)
    report = engine.run([{"title": "Café Mornings"}])

    r = report.runs[0]
    assert r.mend and not r.mend.mended
    assert CONFIG["fold_accents"] is False


def test_unmendable_fault_stays_unresolved(ledger):
    engine, _ = _engine(ledger)
    # empty title faults in 'read', which the analyst won't touch.
    report = engine.run([{"title": "   "}])
    r = report.runs[0]
    assert not r.ok
    assert r.mend and not r.mend.mended


# --- ledger ---------------------------------------------------------
def test_ledger_persists_runs_and_wards(ledger):
    engine, _ = _engine(ledger)
    engine.run([{"title": "Café Mornings"}])
    cases = ledger.load_wards()
    assert len(cases) == 1
    # the recorded run round-trips from disk
    reloaded = ledger.load_run(cases[0].source_run_id)
    assert reloaded["inputs"] == {"title": "Café Mornings"}
