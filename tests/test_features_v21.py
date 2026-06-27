"""Tests for the v2.1 feature batch: export, CLI, SQLite ledger, alerts, LLM seam."""

import sqlite3
import tempfile
from pathlib import Path

import pytest

from keystone import (
    Alert,
    AlertEngine,
    Engine,
    GuardSuite,
    Ledger,
    LLMAnalyst,
    MendLoop,
    Observatory,
    SQLiteLedger,
    WardCase,
    graph_to_cypher,
    wards_to_csv,
    wards_to_pytest,
)
from keystone.cli import build_parser, cmd_check, cmd_export
from keystone.knowledge import KnowledgeGraph

from examples.slug_agent import SlugAnalyst, reset_config, slugify_agent


@pytest.fixture(autouse=True)
def clean_config():
    reset_config()
    yield
    reset_config()


def _seed_ledger(ledger):
    suite = GuardSuite()
    mend = MendLoop(slugify_agent, SlugAnalyst(), suite, ledger)
    engine = Engine(slugify_agent, suite, ledger, mend)
    engine.run([{"title": "Café Mornings"}, {"title": "Tom & Jerry"}, {"title": "Hello"}])
    return ledger


# --- export ---------------------------------------------------------
def test_wards_to_pytest_is_valid_python():
    cases = [WardCase("c1", {"title": "Café"}, "accents", "fold", {"slug": "cafe"}, "r1")]
    src = wards_to_pytest(cases)
    compile(src, "<generated>", "exec")  # must parse
    assert "def test_" in src
    assert "import pytest" in src


def test_wards_to_pytest_empty_has_skip():
    src = wards_to_pytest([])
    compile(src, "<generated>", "exec")
    assert "skip" in src


def test_wards_to_csv_has_header_and_rows():
    cases = [WardCase("c1", {"title": "X"}, "rc", "fix", {"slug": "x"}, "r1")]
    csv_text = wards_to_csv(cases)
    lines = csv_text.strip().splitlines()
    assert lines[0].startswith("case_id,")
    assert "c1" in lines[1]


def test_graph_to_cypher_contains_relationships():
    kg = KnowledgeGraph()
    kg.record_mend(WardCase("c1", {"title": "X"}, "rc", "fix", {"slug": "x"}, "r1"))
    cypher = graph_to_cypher(kg)
    assert "CAUSED_BY" in cypher
    assert "MERGE" in cypher


# --- CLI ------------------------------------------------------------
def test_cli_parser_has_check_and_export():
    parser = build_parser()
    ns = parser.parse_args(["check", "--ledger", "x", "--driver", "m:f"])
    assert ns.command == "check"
    ns2 = parser.parse_args(["export", "--ledger", "x", "--pytest", "out.py"])
    assert ns2.command == "export"


def test_cli_export_writes_files():
    d = Path(tempfile.mkdtemp(prefix="cli-export-"))
    ledger = Ledger(d)
    ledger.add_ward(WardCase("c1", {"title": "X"}, "rc", "fix", {"slug": "x"}, "r1"))

    parser = build_parser()
    pytest_out = d / "test_gen.py"
    csv_out = d / "wards.csv"
    cypher_out = d / "g.cypher"
    ns = parser.parse_args([
        "export", "--ledger", str(d),
        "--pytest", str(pytest_out), "--csv", str(csv_out), "--cypher", str(cypher_out),
    ])
    code = cmd_export(ns)
    assert code == 0
    assert pytest_out.exists() and csv_out.exists() and cypher_out.exists()
    compile(pytest_out.read_text(encoding="utf-8"), "<gen>", "exec")


def test_cli_check_passes_when_no_wards(capsys):
    d = Path(tempfile.mkdtemp(prefix="cli-check-"))
    Ledger(d)  # empty
    parser = build_parser()
    ns = parser.parse_args(["check", "--ledger", str(d), "--driver", "examples.slug_agent:slugify_agent"])
    assert cmd_check(ns) == 0


# --- SQLite ledger --------------------------------------------------
def test_sqlite_ledger_roundtrips_and_is_ledger_compatible():
    path = Path(tempfile.mkdtemp(prefix="sqlite-")) / "ledger.db"
    ledger = SQLiteLedger(path)
    # behaves like a Ledger for the engine
    suite = GuardSuite()
    mend = MendLoop(slugify_agent, SlugAnalyst(), suite, ledger)
    engine = Engine(slugify_agent, suite, ledger, mend)
    engine.run([{"title": "Café Mornings"}])
    cases = ledger.load_wards()
    assert len(cases) == 1
    # round-trips the run
    reloaded = ledger.load_run(cases[0].source_run_id)
    assert reloaded["inputs"] == {"title": "Café Mornings"}


def test_sqlite_ledger_trends():
    path = Path(tempfile.mkdtemp(prefix="sqlite-trend-")) / "l.db"
    ledger = SQLiteLedger(path)
    ledger.add_ward(WardCase("c1", {"title": "A"}, "rc", "fix", {}, "r1"))
    ledger.add_ward(WardCase("c2", {"title": "B"}, "rc", "fix", {}, "r2"))
    growth = ledger.ward_growth()
    assert [g["cumulative_wards"] for g in growth] == [1, 2]
    assert ledger.counts()["wards"] == 2


def test_sqlite_ledger_survives_reopen():
    path = Path(tempfile.mkdtemp(prefix="sqlite-persist-")) / "l.db"
    led = SQLiteLedger(path)
    led.add_ward(WardCase("c1", {"title": "A"}, "rc", "fix", {}, "r1"))
    led.close()
    reopened = SQLiteLedger(path)
    assert len(reopened.load_wards()) == 1


# --- alerts ---------------------------------------------------------
def test_alert_engine_flags_cost_budget():
    obs = Observatory(usd_per_1k_tokens=1.0)  # exaggerate cost
    obs.observe(slugify_agent({"title": "Hello World"}))
    engine = AlertEngine(cost_budget_usd=0.0)  # any cost breaches
    alerts = engine.evaluate(obs)
    assert any(a.kind == "cost" for a in alerts)


def test_alert_engine_flags_fault_rate():
    obs = Observatory()
    obs.observe(slugify_agent({"title": "Café X"}))  # faults
    engine = AlertEngine(fault_rate_threshold=0.0)
    alerts = engine.evaluate(obs)
    assert any(a.kind == "fault-rate" for a in alerts)


def test_alert_engine_clean_when_within_limits():
    obs = Observatory()
    obs.observe(slugify_agent({"title": "Hello World"}))  # clears
    engine = AlertEngine(cost_budget_usd=1000, fault_rate_threshold=1.0)
    assert engine.evaluate(obs) == []


def test_alert_engine_summary_groups_by_severity():
    obs = Observatory(usd_per_1k_tokens=1.0)
    obs.observe(slugify_agent({"title": "Café X"}))
    summary = AlertEngine(cost_budget_usd=0.0, fault_rate_threshold=0.0).summary(obs)
    assert summary["count"] >= 1
    assert "high" in summary["by_severity"]


# --- LLM analyst seam -----------------------------------------------
def test_llm_analyst_falls_back_without_model():
    analyst = LLMAnalyst(fallback=SlugAnalyst())  # no complete fn
    run = slugify_agent({"title": "Café Mornings"})
    suite = GuardSuite()
    d = analyst.diagnose(run, suite.faults(run))
    assert d is not None
    assert "fold_accents" in d.mend_summary


def test_llm_analyst_uses_model_explanation():
    def fake_model(prompt):
        return '{"root_cause": "model says accents", "mend": "model fix"}'

    analyst = LLMAnalyst(fallback=SlugAnalyst(), complete=fake_model)
    run = slugify_agent({"title": "Café Mornings"})
    suite = GuardSuite()
    d = analyst.diagnose(run, suite.faults(run))
    assert d.root_cause == "model says accents"
    assert d.mend_summary == "model fix"


def test_llm_analyst_survives_model_error():
    def broken_model(prompt):
        raise RuntimeError("model down")

    analyst = LLMAnalyst(fallback=SlugAnalyst(), complete=broken_model)
    run = slugify_agent({"title": "Café Mornings"})
    suite = GuardSuite()
    d = analyst.diagnose(run, suite.faults(run))
    assert d is not None  # fell back to deterministic
    assert "fold_accents" in d.mend_summary


# --- live backend connect guards (no packages installed) ------------
def test_neo4j_connect_guards_missing_package():
    from keystone import Neo4jGraph

    try:
        import neo4j  # noqa: F401
        pytest.skip("neo4j installed; guard path not exercised")
    except ImportError:
        pass
    with pytest.raises(RuntimeError, match="neo4j"):
        Neo4jGraph.connect("bolt://localhost:7687", "neo4j", "pw")


def test_opik_connect_guards_missing_package():
    from keystone import OpikSink

    try:
        import opik  # noqa: F401
        pytest.skip("opik installed; guard path not exercised")
    except ImportError:
        pass
    with pytest.raises(RuntimeError, match="opik"):
        OpikSink.connect(project_name="test")


def test_neo4j_dry_run_collects_statements():
    from keystone import KnowledgeGraph, Neo4jGraph, WardCase

    kg = KnowledgeGraph(Neo4jGraph(session=None))
    kg.record_mend(WardCase("c1", {"title": "X"}, "rc", "fix", {"slug": "x"}, "r1"))
    assert any("CAUSED_BY" in stmt for stmt, _ in kg.backend.statements)

