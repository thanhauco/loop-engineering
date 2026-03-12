"""OpenTelemetry-style spans — every step becomes a span.

A dependency-free tracer that mirrors the OTel mental model: nested spans with
names, timing, attributes, and status. The engine wraps each node in a span so a
run produces a span tree you can render or export. The :class:`Tracer` exposes
``start_span`` as a context manager, exactly like the docs:

    with tracer.start_span("planner"):
        result = planner.run()
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Span:
    name: str
    span_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    parent_id: Optional[str] = None
    start: float = field(default_factory=time.perf_counter)
    end: Optional[float] = None
    status: str = "ok"  # "ok" | "error"
    attributes: Dict[str, Any] = field(default_factory=dict)
    children: List["Span"] = field(default_factory=list)

    @property
    def duration_ms(self) -> float:
        if self.end is None:
            return 0.0
        return round((self.end - self.start) * 1000, 3)

    def set(self, **attrs: Any) -> "Span":
        self.attributes.update(attrs)
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "attributes": self.attributes,
            "children": [c.to_dict() for c in self.children],
        }


class _SpanContext:
    def __init__(self, tracer: "Tracer", span: Span) -> None:
        self._tracer = tracer
        self.span = span

    def __enter__(self) -> Span:
        return self.span

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.span.end = time.perf_counter()
        if exc_type is not None:
            self.span.status = "error"
            self.span.set(error=repr(exc))
        self._tracer._close(self.span)
        return False  # never suppress exceptions


class Tracer:
    """Produces a span tree. One tracer per run/trace."""

    def __init__(self, trace_id: Optional[str] = None) -> None:
        self.trace_id = trace_id or uuid.uuid4().hex
        self.roots: List[Span] = []
        self._stack: List[Span] = []

    def start_span(self, name: str, **attributes: Any) -> _SpanContext:
        parent = self._stack[-1] if self._stack else None
        span = Span(name=name, parent_id=parent.span_id if parent else None,
                    attributes=dict(attributes))
        if parent is not None:
            parent.children.append(span)
        else:
            self.roots.append(span)
        self._stack.append(span)
        return _SpanContext(self, span)

    def _close(self, span: Span) -> None:
        # Pop back to (and including) this span to stay balanced even if nested
        # spans were left open by an exception.
        while self._stack and self._stack[-1] is not span:
            self._stack.pop()
        if self._stack:
            self._stack.pop()

    def tree(self) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self.roots]

    def flatten(self) -> List[Span]:
        out: List[Span] = []

        def walk(s: Span) -> None:
            out.append(s)
            for c in s.children:
                walk(c)

        for r in self.roots:
            walk(r)
        return out
