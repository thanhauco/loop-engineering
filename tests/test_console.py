"""Smoke tests for the console's new endpoints (server-side builders)."""

import pytest

from examples.slug_agent import reset_config

import console.server as srv


@pytest.fixture(autouse=True)
def clean_config():
    reset_config()
    srv._WORLD = None  # rebuild the cached world per test module run
    yield
    reset_config()


def test_alerts_view_builds():
    v = srv._view_alerts()
    assert "alerts" in v and "count" in v
    assert isinstance(v["alerts"], list)


def test_loopbuilder_view_builds():
    v = srv._view_loopbuilder()
    assert v["definition"]["nodes"]
    assert v["palette"]


def test_search_finds_incidents():
    res = srv._search("café")
    assert res["total"] >= 1


def test_search_empty_returns_zero():
    assert srv._search("")["total"] == 0


def test_replay_trace_reproduces_and_fixes():
    w = srv._world()
    tid = w["replay"][0]["trace_id"]
    r = srv._replay_trace(tid)
    assert r["reproduced"] is True
    assert r["fixed"] is True


def test_replay_unknown_trace_errors():
    assert "error" in srv._replay_trace("nope")


@pytest.mark.parametrize("kind", ["pytest", "csv", "cypher"])
def test_export_kinds(kind):
    text, ctype, fname = srv._export(kind)
    assert text and fname
    if kind == "pytest":
        compile(text, "<gen>", "exec")


def test_loopbuilder_run_executes_dag():
    spec = {
        "name": "demo", "nodes": ["a", "b", "c"],
        "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c"}],
        "failure": [{"from": "c", "to": "repair"}], "fail_node": "c",
    }
    r = srv._build_loop_from_spec(spec)
    assert r["path"] == ["a", "b", "c"]
    assert r["failed"] is True
    assert r["failure_route"] == "repair"


def test_loopbuilder_run_rejects_bad_spec():
    spec = {"name": "bad", "nodes": [], "edges": [], "failure": []}
    r = srv._build_loop_from_spec(spec)
    assert "error" in r


def test_stream_events_emit_start_and_done():
    events = list(srv._stream_events())
    assert any('"type": "start"' in e for e in events)
    assert any('"type": "done"' in e for e in events)


def test_loop_names_includes_fleet():
    names = srv._loop_names()
    assert "RAG Loop" in names
    assert "Coding Loop" in names


def test_loop_detail_aggregates_incidents():
    d = srv._loop_detail("RAG Loop")
    assert d["fleet"]["name"] == "RAG Loop"
    assert d["incident_count"] >= 1
    assert d["repaired"] + d["unresolved"] == d["incident_count"]
    assert d["taxonomy"]


def test_loop_detail_unknown_loop_errors():
    assert "error" in srv._loop_detail("No Such Loop")

