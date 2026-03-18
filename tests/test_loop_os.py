"""Tests for Loop Engineering OS v2 (loop_os)."""

import tempfile
from pathlib import Path

import pytest

from keystone import Ledger

from examples.slug_agent import CONFIG, SlugAnalyst, reset_config, slugify_agent

from loop_os import (
    AgentReliabilityPlatform,
    ArchitectureSearch,
    Candidate,
    EvaluatorFactory,
    FailureCategory,
    FailureClassifier,
    FailureSample,
    LoopEngine,
    NodeResult,
    ReplayEngine,
    Tracer,
    parse_loop,
)


@pytest.fixture(autouse=True)
def clean_config():
    reset_config()
    yield
    reset_config()


@pytest.fixture
def ledger():
    return Ledger(Path(tempfile.mkdtemp(prefix="loop-os-test-")))


STREAM = [
    {"title": "Hello World"},
    {"title": "Café Mornings"},
    {"title": "Tom & Jerry"},
    {"title": "Already-Fine"},
]


# --- DSL ------------------------------------------------------------
def test_parse_loop_builds_dag():
    loop = parse_loop(
        """
        name: coding_loop
        nodes:
          - planner
          - coder
          - evaluator
        edges:
          - planner -> coder
          - coder -> evaluator
        failure:
          evaluator -> repair
        """
    )
    assert loop.name == "coding_loop"
    assert loop.entry == "planner"
    assert loop.successors("planner") == ["coder"]
    assert loop.failure_target("evaluator") == "repair"
    assert loop.validate() == []


def test_loop_definition_roundtrips_dict():
    loop = parse_loop("name: x\nnodes:\n  - a\n  - b\nedges:\n  - a -> b\n")
    from loop_os import LoopDefinition
    again = LoopDefinition.from_dict(loop.to_dict())
    assert again.nodes == ["a", "b"]
    assert again.edges == [("a", "b")]


# --- runtime --------------------------------------------------------
def test_loop_engine_runs_happy_path():
    loop = parse_loop("name: l\nnodes:\n  - a\n  - b\nedges:\n  - a -> b\n")

    async def ok(state):
        return NodeResult(node=state.current, output=state.current)

    run = LoopEngine({"a": ok, "b": ok}).run(loop, task={})
    assert not run.failed
    assert run.path == ["a", "b"]
    assert len(run.state.checkpoints) == 2


def test_loop_engine_routes_failure():
    loop = parse_loop(
        "name: l\nnodes:\n  - a\n  - b\nedges:\n  - a -> b\nfailure:\n  b -> repair\n"
    )

    async def ok(state):
        return NodeResult(node=state.current, output="ok")

    async def boom(state):
        return NodeResult(node=state.current, failed=True, fault="tool call failed")

    run = LoopEngine({"a": ok, "b": boom}).run(loop, task={})
    assert run.failed
    assert run.fault_node == "b"


def test_loop_engine_retries_then_succeeds():
    loop = parse_loop("name: l\nnodes:\n  - a\nedges:\n")
    calls = {"n": 0}

    async def flaky(state):
        calls["n"] += 1
        if calls["n"] < 2:
            return NodeResult(node=state.current, failed=True, fault="transient")
        return NodeResult(node=state.current, output="ok")

    run = LoopEngine({"a": flaky}, max_retries=3).run(loop, task={})
    assert not run.failed
    assert calls["n"] == 2


# --- spans ----------------------------------------------------------
def test_tracer_builds_nested_spans():
    tracer = Tracer()
    with tracer.start_span("planner") as p:
        p.set(model="x")
        with tracer.start_span("retriever"):
            pass
    flat = tracer.flatten()
    assert [s.name for s in flat] == ["planner", "retriever"]
    assert tracer.roots[0].children[0].name == "retriever"


def test_tracer_marks_error_status():
    tracer = Tracer()
    try:
        with tracer.start_span("boom"):
            raise ValueError("nope")
    except ValueError:
        pass
    assert tracer.roots[0].status == "error"


# --- taxonomy -------------------------------------------------------
@pytest.mark.parametrize(
    "fault,expected",
    [
        ("retrieval returned empty context", FailureCategory.RETRIEVAL),
        ("model hallucinated a citation", FailureCategory.HALLUCINATION),
        ("tool schema mismatch", FailureCategory.TOOL),
        ("token limit exceeded budget", FailureCategory.COST),
        ("totally novel weirdness", FailureCategory.UNKNOWN),
    ],
)
def test_classifier_buckets_faults(fault, expected):
    assert FailureClassifier().classify(fault).category == expected


def test_classifier_tally():
    counts = FailureClassifier().tally(["hallucinated citation", "retrieval empty context"])
    assert counts["hallucination"] == 1
    assert counts["retrieval"] == 1


# --- replay ---------------------------------------------------------
def test_replay_reproduces_failure(ledger):
    replay = ReplayEngine(slugify_agent)
    faulty = slugify_agent({"title": "Café Mornings"})
    replay.capture(faulty, context={"docs": []}, prompt="slugify")
    assert replay.is_reproducible(faulty.run_id)
    bundle = replay.get(faulty.run_id)
    assert bundle.inputs == {"title": "Café Mornings"}


# --- evaluator factory ----------------------------------------------
def test_evaluator_factory_generates_guard():
    factory = EvaluatorFactory()
    gen = factory.create([
        FailureSample({"title": "Café Mornings"}, "invalid slug; offending chars: ['é']"),
        FailureSample({"title": "Café Latte"}, "invalid slug; offending chars: ['é']"),
    ])
    assert gen.guard.name.startswith("generated:")
    # the generated guard should flag a resembling accented failure
    reset_config()
    bad = slugify_agent({"title": "Café Mocha"})
    assert not gen.guard.judge(bad).ok


def test_evaluator_factory_rejects_empty():
    with pytest.raises(ValueError):
        EvaluatorFactory().create([])


# --- evolution ------------------------------------------------------
def test_architecture_search_elects_reliable():
    def buggy(inputs):
        reset_config()
        return slugify_agent(inputs)

    def fixed(inputs):
        CONFIG["fold_accents"] = True
        CONFIG["expand_ampersand"] = True
        return slugify_agent(inputs)

    result = ArchitectureSearch().search(
        [Candidate("buggy", buggy), Candidate("fixed", fixed)], STREAM
    )
    assert result.winner.label == "fixed"
    assert result.winner.pass_rate == 1.0


# --- platform -------------------------------------------------------
def test_platform_runs_unattended_and_heals(ledger):
    platform = AgentReliabilityPlatform(slugify_agent, SlugAnalyst(), ledger)
    report = platform.run(STREAM)
    assert report.answers_the_question()
    assert report.unresolved == 0
    assert report.repaired >= 1
    assert report.reliability == 1.0


def test_platform_dashboard_and_taxonomy(ledger):
    platform = AgentReliabilityPlatform(slugify_agent, SlugAnalyst(), ledger)
    report = platform.run(STREAM)
    dash = report.dashboard
    assert dash["total_loops"] == len(STREAM)
    assert dash["regression_growth"] >= 1
    assert dash["knowledge_graph_growth"] >= 4
    assert sum(report.failure_taxonomy.values()) == report.repaired + report.unresolved
    assert report.generated_evaluators


def test_platform_repair_pipeline_stages(ledger):
    platform = AgentReliabilityPlatform(slugify_agent, SlugAnalyst(), ledger)
    report = platform.run([{"title": "Café Mornings"}])
    incident = report.incidents[0]
    assert incident.status == "repaired"
    assert incident.stages == ["root-cause", "patch", "replay", "evaluate", "regression", "knowledge"]
    assert incident.ward_id


def test_platform_unresolved_when_unmendable(ledger):
    platform = AgentReliabilityPlatform(slugify_agent, SlugAnalyst(), ledger)
    report = platform.run([{"title": "   "}])  # empty title faults in 'read'
    assert report.unresolved == 1
    assert not report.answers_the_question()
