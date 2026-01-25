"""Keystone Studio — a zero-dependency web console for the self-healing engine.

Run me:

    python -m studio.server

Then open http://localhost:8200

The server drives the real :class:`~keystone.engine.Engine` over a stream you
compose in the browser and streams back everything: each run, each mend
(fault -> diagnosis -> mend -> replay -> ward), and the guard suite as it grows.
Standard library only — no frameworks, no build step.
"""

from __future__ import annotations

import json
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

from keystone import Engine, GuardSuite, Ledger, MendLoop

from examples.slug_agent import SlugAnalyst, reset_config, slugify_agent

STATIC_DIR = Path(__file__).parent / "static"

DEFAULT_STREAM = [
    {"title": "Hello World"},
    {"title": "Café Mornings"},
    {"title": "Plain Title"},
    {"title": "Tom & Jerry"},
    {"title": "Crème & Sugar"},
    {"title": "Naïve Façade"},
    {"title": "   "},
    {"title": "Already-Fine"},
]


def _run_dict(run) -> Dict[str, Any]:
    return {
        "run_id": run.run_id,
        "inputs": run.inputs,
        "result": run.result,
        "fault": run.fault,
        "faulted": run.faulted,
        "steps": [
            {
                "name": s.name,
                "output": s.output,
                "fault": s.fault,
                "faulted": s.faulted,
            }
            for s in run.steps
        ],
    }


def _report_dict(r) -> Dict[str, Any]:
    mend = None
    if r.mend is not None:
        d = r.mend.diagnosis
        mend = {
            "mended": r.mend.mended,
            "notes": r.mend.notes,
            "root_cause": d.root_cause if d else None,
            "mend_summary": d.mend_summary if d else None,
            "confidence": d.confidence if d else None,
            "replay": _run_dict(r.mend.replay) if r.mend.replay else None,
            "case_id": r.mend.case.case_id if r.mend.case else None,
        }
    return {
        "status": r.status,
        "run": _run_dict(r.run),
        "faults": [{"guard": v.guard, "detail": v.detail} for v in r.faults],
        "mend": mend,
    }


def run_engine(stream: List[Dict[str, Any]]) -> Dict[str, Any]:
    reset_config()
    workdir = Path(tempfile.mkdtemp(prefix="keystone-studio-"))
    ledger = Ledger(workdir)
    suite = GuardSuite()

    mend_loop = MendLoop(
        driver=slugify_agent,
        analyst=SlugAnalyst(),
        suite=suite,
        ledger=ledger,
    )
    engine = Engine(slugify_agent, suite, ledger, mend_loop)
    report = engine.run(stream)

    return {
        "summary": {
            "total": report.total,
            "cleared": report.cleared,
            "mended": report.mended,
            "unresolved": report.unresolved,
        },
        "runs": [_report_dict(r) for r in report.runs],
        "guards": [g.name for g in suite.guards],
        "wards": [c.to_dict() for c in ledger.load_wards()],
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "keystone-studio/0.1"

    def log_message(self, *_args) -> None:
        pass

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: Dict[str, Any], status: int = 200) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

    def _static(self, rel: str) -> None:
        rel = (rel or "/").lstrip("/") or "index.html"
        target = (STATIC_DIR / rel).resolve()
        try:
            target.relative_to(STATIC_DIR.resolve())
        except ValueError:
            self._json({"error": "forbidden"}, 403)
            return
        if not target.is_file():
            self._json({"error": "not found"}, 404)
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
            self._json({"stream": DEFAULT_STREAM})
            return
        self._static(self.path.split("?", 1)[0])

    def do_POST(self) -> None:
        if not self.path.startswith("/api/run"):
            self._json({"error": "not found"}, 404)
            return
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            self._json({"error": "invalid JSON"}, 400)
            return
        stream = data.get("stream", DEFAULT_STREAM)
        if not isinstance(stream, list) or not all(isinstance(x, dict) for x in stream):
            self._json({"error": "stream must be a list of objects"}, 400)
            return
        try:
            result = run_engine(stream)
        except Exception as exc:  # surface to the UI instead of a blind 500
            self._json({"error": f"{type(exc).__name__}: {exc}"}, 500)
            return
        self._json(result)


def main(host: str = "127.0.0.1", port: int = 8200) -> None:
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Keystone Studio -> http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
