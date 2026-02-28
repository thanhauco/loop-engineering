"""Loop DSL — every loop becomes a graph (a DAG).

Loops are declared as data, not code, so they can be stored, versioned, evolved,
and rendered (e.g. in a ReactFlow UI). This module parses the documented DSL:

    name: coding_loop
    nodes:
      - planner
      - coder
      - reviewer
      - evaluator
    edges:
      - planner -> coder
      - coder -> reviewer
      - reviewer -> evaluator
    failure:
      evaluator -> repair

into a :class:`LoopDefinition`. No YAML dependency — a tiny purpose-built parser
handles exactly this shape, and :meth:`LoopDefinition.from_dict` accepts the same
structure programmatically.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

Edge = Tuple[str, str]


@dataclass
class LoopDefinition:
    """A declarative loop: nodes, happy-path edges, and failure routes."""

    name: str
    nodes: List[str] = field(default_factory=list)
    edges: List[Edge] = field(default_factory=list)
    failure_edges: List[Edge] = field(default_factory=list)

    @property
    def entry(self) -> str:
        """The node with no inbound happy-path edge (the start of the DAG)."""
        dsts = {dst for _, dst in self.edges}
        for n in self.nodes:
            if n not in dsts:
                return n
        return self.nodes[0] if self.nodes else ""

    def successors(self, node: str) -> List[str]:
        return [dst for src, dst in self.edges if src == node]

    def failure_target(self, node: str) -> str | None:
        for src, dst in self.failure_edges:
            if src == node:
                return dst
        return None

    def validate(self) -> List[str]:
        """Return a list of structural problems (empty means valid)."""
        problems: List[str] = []
        known = set(self.nodes)
        for src, dst in self.edges:
            if src not in known:
                problems.append(f"edge from unknown node: {src}")
            if dst not in known:
                problems.append(f"edge to unknown node: {dst}")
        if not self.nodes:
            problems.append("loop has no nodes")
        return problems

    def to_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "nodes": list(self.nodes),
            "edges": [f"{s} -> {d}" for s, d in self.edges],
            "failure": [f"{s} -> {d}" for s, d in self.failure_edges],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "LoopDefinition":
        return cls(
            name=str(data.get("name", "loop")),
            nodes=list(data.get("nodes", [])),  # type: ignore[arg-type]
            edges=[_split_edge(e) for e in data.get("edges", [])],  # type: ignore[union-attr]
            failure_edges=[_split_edge(e) for e in _as_list(data.get("failure", []))],
        )


def _as_list(value: object) -> List[str]:
    if isinstance(value, dict):
        return [f"{k} -> {v}" for k, v in value.items()]
    if isinstance(value, list):
        return [str(v) for v in value]
    if value:
        return [str(value)]
    return []


def _split_edge(text: str) -> Edge:
    if "->" not in text:
        raise ValueError(f"malformed edge (expected 'a -> b'): {text!r}")
    src, dst = text.split("->", 1)
    return src.strip(), dst.strip()


def parse_loop(text: str) -> LoopDefinition:
    """Parse the documented loop DSL text into a :class:`LoopDefinition`."""
    name = "loop"
    nodes: List[str] = []
    edges: List[Edge] = []
    failure_edges: List[Edge] = []
    section: str | None = None

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.strip().startswith("#"):
            continue
        stripped = line.strip()

        if stripped.startswith("name:"):
            name = stripped.split(":", 1)[1].strip()
            section = None
        elif stripped.rstrip(":") in {"nodes", "edges", "failure"} and stripped.endswith(":"):
            section = stripped.rstrip(":")
        elif stripped.startswith("- "):
            item = stripped[2:].strip()
            if section == "nodes":
                nodes.append(item)
            elif section == "edges":
                edges.append(_split_edge(item))
            elif section == "failure":
                failure_edges.append(_split_edge(item))
        elif section == "failure" and "->" in stripped:
            failure_edges.append(_split_edge(stripped))

    return LoopDefinition(name=name, nodes=nodes, edges=edges, failure_edges=failure_edges)
