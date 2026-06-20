"""Loop Observatory — tracing seam (vendor-neutral, Opik-style).

A :class:`TraceSink` receives lifecycle events from the engine and mend loop.
The whole point is that Keystone's core depends on **no** vendor: ship runs to
any backend (Opik, a database, stdout) by implementing this protocol. The
defaults keep everything in-process so tests and demos need no network.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable

from .run import RunRecord


@runtime_checkable
class TraceSink(Protocol):
    """Where run/fault/mend events go. Implement this to wire any backend."""

    def on_run(self, run: RunRecord) -> None: ...

    def on_fault(self, run: RunRecord, guard: str, detail: str) -> None: ...

    def on_mend(
        self, run_id: str, root_cause: str, mend_summary: str, mended: bool
    ) -> None: ...


class NullSink:
    """Drops everything. The safe default when observability is off."""

    name = "null"

    def on_run(self, run: RunRecord) -> None:
        pass

    def on_fault(self, run: RunRecord, guard: str, detail: str) -> None:
        pass

    def on_mend(self, run_id: str, root_cause: str, mend_summary: str, mended: bool) -> None:
        pass


@dataclass
class TraceEvent:
    kind: str  # "run" | "fault" | "mend"
    data: Dict[str, Any]


@dataclass
class MemorySink:
    """Keeps every event in memory. Useful for tests, demos, and the Observatory."""

    name: str = "memory"
    events: List[TraceEvent] = field(default_factory=list)

    def on_run(self, run: RunRecord) -> None:
        self.events.append(TraceEvent("run", {"run_id": run.run_id, "faulted": run.faulted}))

    def on_fault(self, run: RunRecord, guard: str, detail: str) -> None:
        self.events.append(
            TraceEvent("fault", {"run_id": run.run_id, "guard": guard, "detail": detail})
        )

    def on_mend(self, run_id: str, root_cause: str, mend_summary: str, mended: bool) -> None:
        self.events.append(
            TraceEvent(
                "mend",
                {
                    "run_id": run_id,
                    "root_cause": root_cause,
                    "mend_summary": mend_summary,
                    "mended": mended,
                },
            )
        )

    def of_kind(self, kind: str) -> List[TraceEvent]:
        return [e for e in self.events if e.kind == kind]


class FanoutSink:
    """Broadcasts every event to several sinks at once."""

    name = "fanout"

    def __init__(self, *sinks: TraceSink) -> None:
        self.sinks: List[TraceSink] = list(sinks)

    def on_run(self, run: RunRecord) -> None:
        for s in self.sinks:
            s.on_run(run)

    def on_fault(self, run: RunRecord, guard: str, detail: str) -> None:
        for s in self.sinks:
            s.on_fault(run, guard, detail)

    def on_mend(self, run_id: str, root_cause: str, mend_summary: str, mended: bool) -> None:
        for s in self.sinks:
            s.on_mend(run_id, root_cause, mend_summary, mended)


class OpikSink:
    """Adapter sketch for Comet **Opik** — kept import-guarded and optional.

    Keystone never imports ``opik`` at module load. You pass a live Opik client
    and this adapter forwards events to it, so the dependency stays entirely on
    the caller's side. If you have no Opik client, use :class:`MemorySink`.
    """

    name = "opik"

    def __init__(self, client: Any) -> None:
        if client is None:  # fail loud rather than silently dropping traces
            raise ValueError("OpikSink requires a live Opik client instance")
        self.client = client

    @classmethod
    def connect(cls, *, api_key: Optional[str] = None, project_name: str = "loop-engineering",
                **kwargs: Any) -> "OpikSink":
        """Open a live Opik client (requires the optional ``opik`` package).

        Example::

            sink = OpikSink.connect(project_name="my-fleet")

        Any extra keyword args are forwarded to ``opik.Opik(...)``.
        """
        try:
            import opik  # type: ignore
        except ImportError as exc:  # pragma: no cover - only with the pkg
            raise RuntimeError(
                "OpikSink.connect requires the 'opik' package: pip install opik"
            ) from exc
        client_kwargs = dict(kwargs)
        if api_key is not None:
            client_kwargs["api_key"] = api_key
        client_kwargs.setdefault("project_name", project_name)
        client = opik.Opik(**client_kwargs)
        return cls(client)

    def on_run(self, run: RunRecord) -> None:
        # The real Opik SDK exposes a `trace(...)` call; we stay duck-typed.
        log = getattr(self.client, "trace", None)
        if callable(log):
            log(name="run", input=run.inputs, output=run.result, metadata={"faulted": run.faulted})

    def on_fault(self, run: RunRecord, guard: str, detail: str) -> None:
        log = getattr(self.client, "log_feedback", None) or getattr(self.client, "trace", None)
        if callable(log):
            log(name="fault", metadata={"run_id": run.run_id, "guard": guard, "detail": detail})

    def on_mend(self, run_id: str, root_cause: str, mend_summary: str, mended: bool) -> None:
        log = getattr(self.client, "trace", None)
        if callable(log):
            log(
                name="mend",
                metadata={
                    "run_id": run_id,
                    "root_cause": root_cause,
                    "mend_summary": mend_summary,
                    "mended": mended,
                },
            )
