"""A zero-dependency web dashboard for the loop-engineering harness.

Run me:

    python -m webui.server

Then open http://localhost:8000

The server drives the real :class:`~loop_engineering.harness.Harness` over a
stream you submit from the browser, and streams back the full picture: every
trace, every repair (root cause -> fix -> rerun -> regression test), and the
checker suite as it grows. No frameworks, just the standard library.
"""

from __future__ import annotations

import json
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

from loop_engineering import CheckSuite, Harness, RepairLoop, Store

from examples.flaky_extractor import (
    ExtractorAnalyzer,
    extract_amount,
    reset_config,
)

STATIC_DIR = Path(__file__).parent / "static"

DEFAULT_STREAM = [
    {"text": "amount: 42"},
    {"text": "amount: $1200"},
    {"text": "amount: 7.5"},
    {"text": "amount: 1,200"},
    {"text": "amount: $1,200"},
    {"text": "amount: 99"},
    {"text": "no field here"},
]


def _serialize_trace(trace) -> Dict[str, Any]:
    return {
        "trace_id": trace.trace_id,
        "inputs": trace.inputs,
        "result": trace.result,
        "error": trace.error,
        "failed": trace.failed,
        "steps": [
            {
                "name": s.name,
                "inputs": s.inputs,
                "output": s.output,
                "error": s.error,
                "failed": s.failed,
            }
            for s in trace.steps
        ],
    }


def _serialize_run(run) -> Dict[str, Any]:
    repair = None
    if run.repair is not None:
        d = run.repair.diagnosis
        repair = {
            "repaired": run.repair.repaired,
            "notes": run.repair.notes,
            "root_cause": d.root_cause if d else None,
            "fix_summary": d.fix_summary if d else None,
            "confidence": d.confidence if d else None,
            "rerun": _serialize_trace(run.repair.rerun) if run.repair.rerun else None,
            "case_id": run.repair.case.case_id if run.repair.case else None,
        }
    status = "pass" if not run.failures else ("repaired" if run.ok else "unresolved")
    return {
        "status": status,
        "trace": _serialize_trace(run.trace),
        "failures": [{"check": v.check, "detail": v.detail} for v in run.failures],
        "repair": repair,
    }


def run_harness(stream: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Run a fresh harness over the stream and return a JSON-able report."""
    reset_config()
    workdir = Path(tempfile.mkdtemp(prefix="loop-eng-web-"))
    store = Store(workdir)
    suite = CheckSuite()

    repair_loop = RepairLoop(
        runner=extract_amount,
        analyzer=ExtractorAnalyzer(),
        suite=suite,
        store=store,
    )
    harness = Harness(extract_amount, suite, store, repair_loop)

    report = harness.run(stream)

    return {
        "summary": {
            "total": report.total,
            "passed_first_try": report.passed_first_try,
            "repaired": report.repaired,
            "unresolved": report.unresolved,
        },
        "runs": [_serialize_run(r) for r in report.runs],
        "suite": [c.name for c in suite.checks],
        "cases": [c.to_dict() for c in store.load_cases()],
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "loop-engineering-webui/0.1"

    def log_message(self, *_args) -> None:  # quiet console
        pass

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

    def _serve_static(self, rel: str) -> None:
        if rel in ("", "/"):
            rel = "index.html"
        rel = rel.lstrip("/")
        # Prevent path traversal: resolve and confirm it stays inside STATIC_DIR.
        target = (STATIC_DIR / rel).resolve()
        try:
            target.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._send_json({"error": "forbidden"}, status=403)
            return
        if not target.is_file():
            self._send_json({"error": "not found"}, status=404)
            return
        ctype = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
        }.get(target.suffix, "application/octet-stream")
        self._send(200, target.read_bytes(), ctype)

    def do_GET(self) -> None:
        if self.path.startswith("/api/defaults"):
            self._send_json({"stream": DEFAULT_STREAM})
            return
        self._serve_static(self.path.split("?", 1)[0])

    def do_POST(self) -> None:
        if not self.path.startswith("/api/run"):
            self._send_json({"error": "not found"}, status=404)
            return
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            self._send_json({"error": "invalid JSON"}, status=400)
            return

        stream = data.get("stream", DEFAULT_STREAM)
        if not isinstance(stream, list) or not all(isinstance(x, dict) for x in stream):
            self._send_json({"error": "stream must be a list of objects"}, status=400)
            return
        try:
            result = run_harness(stream)
        except Exception as exc:  # surface failures to the UI rather than 500-ing blind
            self._send_json({"error": f"{type(exc).__name__}: {exc}"}, status=500)
            return
        self._send_json(result)


def main(host: str = "127.0.0.1", port: int = 8000) -> None:
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"loop-engineering dashboard -> http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
