"""Tests for the five Keystone subsystems and the Self-Healing OS."""

import tempfile
from pathlib import Path

import pytest

from keystone import (
    Engine,
    EvolutionEngine,
    GuardSuite,
    KnowledgeGraph,
    Ledger,
    LearningEngine,
    LoopStack,
    MemorySink,
    MendLoop,
    Neo4jGraph,
    Observatory,
    SelfHealingOS,
    Variant,
    build_repair_workflow,
)
from keystone.run import RunRecord

from examples.slug_agent import CONFIG, SlugAnalyst, reset_config, slugify_agent


@pytest.fixture(autouse=True)
def clean_config():
    reset_config()
    yield
    reset_config()


@pytest.fixture
def ledger():
    return Ledger(Path(tempfile.mkdtemp(prefix="keystone-sub-")))


def _os(ledger, **kw):
    return SelfHealingOS(slugify_agent, SlugAnalyst(), ledger, **kw)


STREAM = [
    {"title": "Hello World"},
    {"title": "Café Mornings"},
    {"title": "Tom & Jerry"},
    {"title": "Already-Fine"},
]


# --- tracing --------------------------------------------------------
def test_memory_sink_captures_run_and_mend_events(ledger):
    sink = MemorySink()
    os_ = _os(ledger, sink=sink)
    os_.run(STREAM)
    assert sink.of_kind("run")
    assert any(e.data["mended"] for e in sink.of_kind("mend"))


def test_opik_sink_requires_client():
    from keystone import OpikSink
    with pytest.raises(ValueError):
        OpikSink(None)


# --- observatory ----------------------------------------------------
def test_observatory_tracks_cost_and_fault_rate():
    obs = Observatory()
    clean = slugify_agent({"title": "Hello World"})
    bad = slugify_agent({"title": "Café X"})
    obs.observe_all([clean, bad])
    s = obs.summary()
    assert s["runs"] == 2
    assert s["total_tokens"] > 0
    assert 0.0 <= s["fault_rate"] <= 1.0


def test_observatory_hallucination_hook():
    obs = Observatory(hallucination_detector=lambda r: "flagged" if r.faulted else None)
    obs.observe(slugify_agent({"title": "Café X"}))
    assert len(obs.hallucinations) == 1


# --- knowledge graph ------------------------------------------------
def test_knowledge_graph_builds_causal_chain(ledger):
    os_ = _os(ledger)
    os_.run([{"title": "Café Mornings"}])
    labels = {n.label for n in os_.knowledge.backend.nodes()}
    assert {"Failure", "RootCause", "Patch", "RegressionTest"} <= labels
    rels = {e.rel for e in os_.knowledge.backend.edges()}
    assert {"CAUSED_BY", "FIXED_BY", "VALIDATED_BY"} <= rels


def test_knowledge_graph_emits_cypher(ledger):
    os_ = _os(ledger)
    os_.run([{"title": "Café Mornings"}])
    cypher = os_.knowledge.to_cypher()
    assert any("CAUSED_BY" in c for c in cypher)


def test_neo4j_backend_collects_statements_without_driver():
    kg = KnowledgeGraph(backend=Neo4jGraph(session=None))
    from keystone import WardCase
    kg.record_mend(WardCase("c1", {"title": "X"}, "root", "fix", {"slug": "x"}, "run1"))
    backend = kg.backend
    assert any("MERGE" in stmt for stmt, _ in backend.statements)


# --- learning engine ------------------------------------------------
def test_learning_generates_guards_from_wards(ledger):
    os_ = _os(ledger)
    os_.run(STREAM)
    learning = LearningEngine(ledger, os_.knowledge)
    guards = learning.generate_guards()
    assert guards and all(g.name.startswith("ward:") for g in guards)


def test_learning_mines_recurring_patterns(ledger):
    # Same root cause across two stored wards -> one recurring pattern.
    # (Seed directly: the live engine mends globally, so a second accent title
    # would auto-clear and never produce a second ward.)
    from keystone import WardCase

    rc = "accented characters reached the slug because fold_accents was off"
    ledger.add_ward(WardCase("c1", {"title": "Café One"}, rc, "fix", {"slug": "cafe-one"}, "r1"))
    ledger.add_ward(WardCase("c2", {"title": "Café Two"}, rc, "fix", {"slug": "cafe-two"}, "r2"))

    learning = LearningEngine(ledger, KnowledgeGraph())
    patterns = learning.mine_patterns(min_count=2)
    assert any("accent" in p.root_cause for p in patterns)


def test_synthesized_family_guard_catches_sibling(ledger):
    from keystone import WardCase

    rc = "accented characters reached the slug because fold_accents was off"
    ledger.add_ward(WardCase("c1", {"title": "Café One"}, rc, "fix", {"slug": "cafe-one"}, "r1"))
    ledger.add_ward(WardCase("c2", {"title": "Café Two"}, rc, "fix", {"slug": "cafe-two"}, "r2"))

    learning = LearningEngine(ledger, KnowledgeGraph())
    pattern = learning.mine_patterns(min_count=2)[0]
    guard = learning.synthesize_family_guard(pattern)

    reset_config()  # a brand-new accent title the exact wards don't cover
    sibling = slugify_agent({"title": "Café Three"})
    assert not guard.judge(sibling).ok


# --- evolution engine -----------------------------------------------
def test_evolution_picks_fixed_over_buggy():
    def buggy(inputs):
        reset_config()
        return slugify_agent(inputs)

    def fixed(inputs):
        CONFIG["fold_accents"] = True
        CONFIG["expand_ampersand"] = True
        return slugify_agent(inputs)

    evo = EvolutionEngine()
    result = evo.ab_test(Variant("buggy", buggy), Variant("fixed", fixed), STREAM)
    assert result.winner.label == "fixed"
    assert result.winner.pass_rate == 1.0


# --- langgraph workflow ---------------------------------------------
def test_workflow_runs_and_wards(ledger):
    suite = GuardSuite()
    mend = MendLoop(slugify_agent, SlugAnalyst(), suite, ledger)
    engine = Engine(slugify_agent, suite, ledger, mend)
    wf = build_repair_workflow(engine, mend)
    state = wf.run({"inputs": {"title": "Café Mornings"}})
    assert state["trail"][0] == "executor"
    assert state.get("outcome") == "mended"
    assert state.get("ward")


def test_workflow_clean_input_short_circuits(ledger):
    suite = GuardSuite()
    mend = MendLoop(slugify_agent, SlugAnalyst(), suite, ledger)
    engine = Engine(slugify_agent, suite, ledger, mend)
    wf = build_repair_workflow(engine, mend)
    state = wf.run({"inputs": {"title": "Hello World"}})
    assert "root_cause" not in state["trail"]


# --- claude loop stack ----------------------------------------------
def test_loop_stack_runs_eight_loops(ledger):
    suite = GuardSuite()
    mend = MendLoop(slugify_agent, SlugAnalyst(), suite, ledger)
    engine = Engine(slugify_agent, suite, ledger, mend)
    stack = LoopStack(engine, mend, KnowledgeGraph())
    ctx = stack.run({"title": "Tom & Jerry"})
    assert len(ctx.notes) == 8
    assert ctx.ward_id
    assert ctx.knowledge_nodes == 4


# --- OS orchestrator ------------------------------------------------
def test_os_reports_all_subsystems(ledger):
    os_ = _os(ledger)
    report = os_.run(STREAM)
    assert report.runs == len(STREAM)
    assert report.mended >= 1
    assert report.unresolved == 0
    subs = os_.subsystems()
    assert set(subs) == {
        "Loop Runtime",
        "Loop Observatory",
        "Loop Repair Engine",
        "Loop Learning Engine",
        "Loop Evolution Engine",
    }
    assert all(v["active"] for v in subs.values())


def test_os_future_runs_improve(ledger):
    """After mending, replaying the same fault from a clean config is caught."""
    os_ = _os(ledger)
    os_.run([{"title": "Café Mornings"}])
    reset_config()
    replay = slugify_agent({"title": "Café Mornings"})
    assert os_.suite.faults(replay)  # a ward now guards it
