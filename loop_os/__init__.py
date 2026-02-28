"""Loop Engineering OS v2 — an Agent Reliability Platform.

Most people stop at loop engineering. The next levels are reliability,
observability, and evolution engineering for fleets of agents running unattended
at scale. This package implements those layers on top of Keystone:

- :mod:`loop_os.dsl`              loops as data (DAGs you can store and evolve)
- :mod:`loop_os.runtime`         the async LoopEngine + state machine
- :mod:`loop_os.spans`           OpenTelemetry-style span tracing
- :mod:`loop_os.taxonomy`        the 14-category failure taxonomy + classifier
- :mod:`loop_os.replay`          capture context and replay failures exactly
- :mod:`loop_os.repair_pipeline` the explicit multi-agent repair chain
- :mod:`loop_os.evaluator_factory` generate evaluators from real failures
- :mod:`loop_os.observatory`     Datadog-for-agents dashboard metrics
- :mod:`loop_os.evolution`       AutoML for agents (architecture/prompt/workflow)
- :mod:`loop_os.platform`        the Agent Reliability Platform orchestrator
"""

from .dsl import LoopDefinition, parse_loop
from .evaluator_factory import (
    EvaluatorFactory,
    FailureSample,
    GeneratedEvaluator,
)
from .evolution import (
    ArchitectureSearch,
    Candidate,
    EvolutionReport,
    PromptEvolution,
    WorkflowEvolution,
)
from .observatory import AgentObservatory, Dashboard
from .platform import AgentReliabilityPlatform, IncidentReport, PlatformReport
from .replay import ReplayBundle, ReplayEngine
from .repair_pipeline import (
    EvaluatorAgent,
    PatchAgent,
    RegressionAgent,
    RepairPipeline,
    RepairResult,
    ReplayAgent,
    RootCauseAgent,
)
from .runtime import (
    Checkpoint,
    LoopEngine,
    LoopRun,
    LoopState,
    NodeResult,
)
from .spans import Span, Tracer
from .taxonomy import Classification, FailureCategory, FailureClassifier

__all__ = [
    # dsl
    "LoopDefinition",
    "parse_loop",
    # runtime
    "LoopEngine",
    "LoopState",
    "LoopRun",
    "NodeResult",
    "Checkpoint",
    # spans
    "Tracer",
    "Span",
    # taxonomy
    "FailureCategory",
    "FailureClassifier",
    "Classification",
    # replay
    "ReplayEngine",
    "ReplayBundle",
    # repair pipeline
    "RepairPipeline",
    "RepairResult",
    "RootCauseAgent",
    "PatchAgent",
    "ReplayAgent",
    "EvaluatorAgent",
    "RegressionAgent",
    # evaluator factory
    "EvaluatorFactory",
    "GeneratedEvaluator",
    "FailureSample",
    # observatory
    "AgentObservatory",
    "Dashboard",
    # evolution
    "ArchitectureSearch",
    "PromptEvolution",
    "WorkflowEvolution",
    "Candidate",
    "EvolutionReport",
    # platform
    "AgentReliabilityPlatform",
    "PlatformReport",
    "IncidentReport",
]

__version__ = "2.0.0"
