"""Failure Knowledge Graph — store every failure as a causal chain.

The model mirrors the spec exactly:

    (Failure)-[:CAUSED_BY]->(RootCause)-[:FIXED_BY]->(Patch)-[:VALIDATED_BY]->(RegressionTest)

A :class:`GraphBackend` is pluggable. The default :class:`InMemoryGraph` needs no
services; :class:`Neo4jGraph` emits the equivalent Cypher and runs it through a
caller-supplied driver (so ``neo4j`` is never a hard dependency). On top of the
raw graph, :meth:`KnowledgeGraph.recurring_root_causes` does light pattern
mining — the seed of the Loop Learning Engine.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Tuple

from .ledger import WardCase


@dataclass(frozen=True)
class Node:
    label: str  # "Failure" | "RootCause" | "Patch" | "RegressionTest"
    key: str
    props: Tuple[Tuple[str, Any], ...] = ()

    @property
    def id(self) -> str:
        return f"{self.label}:{self.key}"


@dataclass(frozen=True)
class Edge:
    rel: str  # "CAUSED_BY" | "FIXED_BY" | "VALIDATED_BY"
    src: str  # node id
    dst: str  # node id


class GraphBackend(Protocol):
    def upsert_node(self, node: Node) -> None: ...
    def upsert_edge(self, edge: Edge) -> None: ...
    def nodes(self) -> List[Node]: ...
    def edges(self) -> List[Edge]: ...


@dataclass
class InMemoryGraph:
    """A tiny property graph. No database required to learn the shape."""

    _nodes: Dict[str, Node] = field(default_factory=dict)
    _edges: Dict[Tuple[str, str, str], Edge] = field(default_factory=dict)

    def upsert_node(self, node: Node) -> None:
        self._nodes[node.id] = node

    def upsert_edge(self, edge: Edge) -> None:
        self._edges[(edge.rel, edge.src, edge.dst)] = edge

    def nodes(self) -> List[Node]:
        return list(self._nodes.values())

    def edges(self) -> List[Edge]:
        return list(self._edges.values())


class Neo4jGraph:
    """Cypher-emitting backend. ``neo4j`` is never imported by Keystone itself.

    Pass any object with ``run(cypher, **params)`` (e.g. a neo4j Session). If you
    pass ``None``, the generated Cypher is collected in :attr:`statements` so you
    can inspect or ship it elsewhere — handy for tests and dry runs.

    To write to a *live* database, use :meth:`connect`, which import-guards the
    optional ``neo4j`` driver so Keystone keeps no hard dependency on it.
    """

    def __init__(self, session: Optional[Any] = None) -> None:
        self.session = session
        self.statements: List[Tuple[str, Dict[str, Any]]] = []
        self._driver: Optional[Any] = None

    @classmethod
    def connect(cls, uri: str, user: str, password: str,
                database: Optional[str] = None) -> "Neo4jGraph":
        """Open a live Neo4j connection (requires the optional ``neo4j`` package).

        Example::

            kg = KnowledgeGraph(Neo4jGraph.connect("bolt://localhost:7687",
                                                    "neo4j", "password"))
        """
        try:
            from neo4j import GraphDatabase  # type: ignore
        except ImportError as exc:  # pragma: no cover - exercised only with the pkg
            raise RuntimeError(
                "Neo4jGraph.connect requires the 'neo4j' package: pip install neo4j"
            ) from exc
        driver = GraphDatabase.driver(uri, auth=(user, password))
        session = driver.session(database=database) if database else driver.session()
        obj = cls(session=session)
        obj._driver = driver
        return obj

    def close(self) -> None:
        """Close the live session/driver, if any."""
        if self.session is not None and hasattr(self.session, "close"):
            self.session.close()
        if self._driver is not None and hasattr(self._driver, "close"):
            self._driver.close()

    def _exec(self, cypher: str, **params: Any) -> None:
        self.statements.append((cypher, params))
        if self.session is not None and hasattr(self.session, "run"):
            self.session.run(cypher, **params)

    def upsert_node(self, node: Node) -> None:
        self._exec(
            f"MERGE (n:{node.label} {{key: $key}}) SET n += $props",
            key=node.key,
            props=dict(node.props),
        )

    def upsert_edge(self, edge: Edge) -> None:
        src_label, src_key = edge.src.split(":", 1)
        dst_label, dst_key = edge.dst.split(":", 1)
        self._exec(
            f"MATCH (a:{src_label} {{key: $src}}), (b:{dst_label} {{key: $dst}}) "
            f"MERGE (a)-[:{edge.rel}]->(b)",
            src=src_key,
            dst=dst_key,
        )

    def nodes(self) -> List[Node]:  # write-through backend; reads not tracked
        return []

    def edges(self) -> List[Edge]:
        return []


class KnowledgeGraph:
    """Records mended faults as causal chains and mines them for patterns."""

    def __init__(self, backend: Optional[GraphBackend] = None) -> None:
        self.backend: GraphBackend = backend or InMemoryGraph()

    def record_mend(self, case: WardCase) -> List[Node]:
        """Write one (Failure)->(RootCause)->(Patch)->(RegressionTest) chain."""
        signature = _signature(case.inputs)
        failure = Node("Failure", case.source_run_id or case.case_id,
                       (("signature", signature),))
        cause = Node("RootCause", _slug(case.root_cause), (("text", case.root_cause),))
        patch = Node("Patch", case.case_id, (("summary", case.mend_summary),))
        test = Node("RegressionTest", f"ward:{case.case_id}",
                    (("expectation", str(case.expectation)),))

        for n in (failure, cause, patch, test):
            self.backend.upsert_node(n)
        self.backend.upsert_edge(Edge("CAUSED_BY", failure.id, cause.id))
        self.backend.upsert_edge(Edge("FIXED_BY", cause.id, patch.id))
        self.backend.upsert_edge(Edge("VALIDATED_BY", patch.id, test.id))
        return [failure, cause, patch, test]

    def chain_for(self, case_id: str) -> List[Node]:
        """Return the nodes of the chain anchored on a patch/case id."""
        wanted = {f"Patch:{case_id}", f"RegressionTest:ward:{case_id}"}
        return [n for n in self.backend.nodes() if n.id in wanted]

    def recurring_root_causes(self, min_count: int = 2) -> List[Tuple[str, int]]:
        """Pattern mining: root causes seen at least ``min_count`` times."""
        counts: Counter[str] = Counter(
            n.id for e in self.backend.edges() if e.rel == "CAUSED_BY"
            for n in [next((x for x in self.backend.nodes() if x.id == e.dst), None)]
            if n is not None
        )
        return [(node_id, c) for node_id, c in counts.most_common() if c >= min_count]

    def to_cypher(self) -> List[str]:
        """Export the whole graph as runnable Cypher statements."""
        out: List[str] = []
        for n in self.backend.nodes():
            props = ", ".join(f"{k}: {v!r}" for k, v in n.props)
            out.append(f"MERGE (n:{n.label} {{key: {n.key!r}}}) SET n += {{{props}}}")
        for e in self.backend.edges():
            sl, sk = e.src.split(":", 1)
            dl, dk = e.dst.split(":", 1)
            out.append(
                f"MATCH (a:{sl} {{key: {sk!r}}}), (b:{dl} {{key: {dk!r}}}) "
                f"MERGE (a)-[:{e.rel}]->(b)"
            )
        return out


def _slug(text: str) -> str:
    return "-".join("".join(c if c.isalnum() else " " for c in text.lower()).split())[:60]


def _signature(inputs: Dict[str, Any]) -> str:
    return "|".join(f"{k}={type(v).__name__}" for k, v in sorted(inputs.items()))
