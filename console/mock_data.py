"""Mock incident corpus — a realistic fleet of failures to ingest.

These are raw incident records (loop, input, fault text, disposition) modelled on
real agent failures across many loop types. They are *ingested through the real
pipeline*: each fault is classified by the actual :class:`FailureClassifier`, and
repaired incidents are recorded in a real :class:`KnowledgeGraph` and ledger. So
the categories, severities, graph, and Cypher you see are genuinely computed —
only the raw fault text is seeded.

Spanning all 14 taxonomy categories and 7 loop families lets the console show the
breadth a real fleet would exhibit, instead of the single-agent slug demo alone.
"""

from __future__ import annotations

from typing import Any, Dict, List

# (loop, input/task, fault text, disposition)
# disposition: "repaired" | "unresolved" | "clear"
RAW_INCIDENTS: List[Dict[str, str]] = [
    # --- RAG / Research loops: retrieval + hallucination heavy ---------------
    {"loop": "RAG Loop", "input": "Finance Q3 research", "fault": "retrieval returned empty context", "status": "repaired"},
    {"loop": "RAG Loop", "input": "Legal precedent lookup", "fault": "retrieval index returned no documents", "status": "repaired"},
    {"loop": "RAG Loop", "input": "Medical guidelines", "fault": "retrieval returned empty context for query", "status": "unresolved"},
    {"loop": "Research Loop", "input": "News summarizer", "fault": "model hallucinated a citation that does not exist", "status": "repaired"},
    {"loop": "Research Loop", "input": "Competitor analysis", "fault": "fabricated source URL in summary", "status": "repaired"},
    {"loop": "Research Loop", "input": "Market sizing", "fault": "hallucinated revenue figure not in context", "status": "unresolved"},
    {"loop": "RAG Loop", "input": "Docs Q&A", "fault": "context window truncated, memory dropped earlier turns", "status": "repaired"},

    # --- Coding loops: tool + execution + reasoning -------------------------
    {"loop": "Coding Loop", "input": "Invoice parser", "fault": "parser raised runtime error on edge case format", "status": "repaired"},
    {"loop": "Coding Loop", "input": "PR #482 refactor", "fault": "tool call failed: function schema mismatch", "status": "repaired"},
    {"loop": "Coding Loop", "input": "API client gen", "fault": "execution exception: could not parse response", "status": "repaired"},
    {"loop": "Coding Loop", "input": "Migration script", "fault": "reasoning contradiction in dependency order", "status": "repaired"},
    {"loop": "Coding Loop", "input": "Test generator", "fault": "tool timeout invoking the test runner", "status": "unresolved"},
    {"loop": "Coding Loop", "input": "Lint autofix", "fault": "prompt format produced invalid diff", "status": "repaired"},

    # --- Support loops: tool + safety + planning ----------------------------
    {"loop": "Support Loop", "input": "Ticket triage", "fault": "hallucinated tool call to a nonexistent action", "status": "repaired"},
    {"loop": "Support Loop", "input": "Refund workflow", "fault": "tool call failed: payment API returned 500", "status": "repaired"},
    {"loop": "Support Loop", "input": "Escalation router", "fault": "planning loop did not produce a next step", "status": "unresolved"},
    {"loop": "Support Loop", "input": "Sentiment reply", "fault": "safety policy violation: toxic phrasing flagged", "status": "repaired"},

    # --- Data Pipeline loops: API + infra + cost ----------------------------
    {"loop": "Data Pipeline Loop", "input": "Nightly ETL", "fault": "schema mismatch: column not found", "status": "repaired"},
    {"loop": "Data Pipeline Loop", "input": "Warehouse sync", "fault": "http status code 429 rate limited by upstream API", "status": "repaired"},
    {"loop": "Data Pipeline Loop", "input": "Backfill job", "fault": "infrastructure OOM: worker crashed", "status": "unresolved"},
    {"loop": "Data Pipeline Loop", "input": "Embeddings batch", "fault": "token limit exceeded budget for the run", "status": "repaired"},
    {"loop": "Data Pipeline Loop", "input": "Dedup pass", "fault": "memory pressure truncated the batch", "status": "repaired"},

    # --- Infra loops: latency + infrastructure ------------------------------
    {"loop": "Infra Loop", "input": "Canary deploy", "fault": "latency deadline exceeded on health check", "status": "repaired"},
    {"loop": "Infra Loop", "input": "Autoscale tune", "fault": "infrastructure network partition during rollout", "status": "unresolved"},
    {"loop": "Infra Loop", "input": "Cert rotation", "fault": "api call failed: timeout connecting to vault", "status": "repaired"},

    # --- Autonomous Dev loops: planning + context + prompt ------------------
    {"loop": "Autonomous Dev Loop", "input": "Feature build", "fault": "context missing field required by the planner", "status": "repaired"},
    {"loop": "Autonomous Dev Loop", "input": "Spec to code", "fault": "prompt instruction ambiguity caused wrong format", "status": "repaired"},
    {"loop": "Autonomous Dev Loop", "input": "Self-review", "fault": "planning produced no actionable step", "status": "unresolved"},
    {"loop": "Autonomous Dev Loop", "input": "Doc writer", "fault": "cost limit reached before completion", "status": "repaired"},
]

# Per-loop fleet rollups (runs/success/latency/cost) for the Loops view.
MOCK_FLEET: List[Dict[str, Any]] = [
    {"name": "Coding Loop", "runs": 524, "success": 0.92, "latency": 28.4, "cost": 12.43},
    {"name": "Research Loop", "runs": 412, "success": 0.95, "latency": 34.7, "cost": 8.21},
    {"name": "RAG Loop", "runs": 312, "success": 0.94, "latency": 12.1, "cost": 4.02},
    {"name": "Support Loop", "runs": 210, "success": 0.90, "latency": 22.8, "cost": 6.55},
    {"name": "Data Pipeline Loop", "runs": 184, "success": 0.88, "latency": 41.2, "cost": 9.10},
    {"name": "Infra Loop", "runs": 96, "success": 0.86, "latency": 18.5, "cost": 3.40},
    {"name": "Autonomous Dev Loop", "runs": 73, "success": 0.83, "latency": 52.9, "cost": 14.80},
]
