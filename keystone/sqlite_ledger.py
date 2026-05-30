"""SQLite-backed ledger — durable fleet history that survives restarts.

A drop-in alternative to the JSON :class:`~keystone.ledger.Ledger` with the same
interface (``record_run`` / ``load_run`` / ``add_ward`` / ``load_wards``) plus
trend queries the dashboard can chart over real time instead of synthetic
series. Uses only the standard-library ``sqlite3`` module.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List

from .ledger import WardCase
from .run import RunRecord


class SQLiteLedger:
    """Runs and wards in a single SQLite file; ledger-compatible API."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id   TEXT PRIMARY KEY,
                ts       REAL NOT NULL,
                faulted  INTEGER NOT NULL,
                data     TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS wards (
                case_id        TEXT PRIMARY KEY,
                ts             REAL NOT NULL,
                root_cause     TEXT,
                mend_summary   TEXT,
                source_run_id  TEXT,
                data           TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_runs_ts ON runs(ts);
            CREATE INDEX IF NOT EXISTS idx_wards_ts ON wards(ts);
            """
        )
        self._conn.commit()

    # --- runs -----------------------------------------------------------
    def record_run(self, run: RunRecord) -> str:
        self._conn.execute(
            "INSERT OR REPLACE INTO runs (run_id, ts, faulted, data) VALUES (?, ?, ?, ?)",
            (run.run_id, time.time(), int(run.faulted),
             json.dumps(run.to_dict(), default=str)),
        )
        self._conn.commit()
        return run.run_id

    def load_run(self, run_id: str) -> Dict[str, Any]:
        row = self._conn.execute("SELECT data FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        return json.loads(row["data"])

    # --- ward cases -----------------------------------------------------
    def add_ward(self, case: WardCase) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO wards "
            "(case_id, ts, root_cause, mend_summary, source_run_id, data) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (case.case_id, time.time(), case.root_cause, case.mend_summary,
             case.source_run_id, json.dumps(case.to_dict())),
        )
        self._conn.commit()

    def load_wards(self) -> List[WardCase]:
        rows = self._conn.execute("SELECT data FROM wards ORDER BY ts").fetchall()
        return [WardCase.from_dict(json.loads(r["data"])) for r in rows]

    # --- trends (what the JSON ledger can't do) -------------------------
    def counts(self) -> Dict[str, int]:
        runs = self._conn.execute("SELECT COUNT(*) AS n FROM runs").fetchone()["n"]
        faulted = self._conn.execute(
            "SELECT COUNT(*) AS n FROM runs WHERE faulted = 1").fetchone()["n"]
        wards = self._conn.execute("SELECT COUNT(*) AS n FROM wards").fetchone()["n"]
        return {"runs": runs, "faulted": faulted, "wards": wards}

    def ward_growth(self) -> List[Dict[str, Any]]:
        """Cumulative ward count over time — real regression-growth trend."""
        rows = self._conn.execute("SELECT ts FROM wards ORDER BY ts").fetchall()
        out: List[Dict[str, Any]] = []
        for i, r in enumerate(rows, start=1):
            out.append({"ts": r["ts"], "cumulative_wards": i})
        return out

    def close(self) -> None:
        self._conn.close()
