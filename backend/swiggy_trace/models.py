"""Typed domain schemas for SWIGGY TRACE state machine, graph, ML, and audit."""

from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class AgentStage(str, Enum):
    INSPECT = "INSPECT"
    PARSE = "PARSE"
    TRACE = "TRACE"
    RETRIEVE = "RETRIEVE"
    SCORE = "SCORE"
    EXPLAIN = "EXPLAIN"
    APPROVE = "APPROVE"
    EXECUTE = "EXECUTE"
    REPORT = "REPORT"


STAGE_ORDER: List[AgentStage] = [
    AgentStage.INSPECT,
    AgentStage.PARSE,
    AgentStage.TRACE,
    AgentStage.RETRIEVE,
    AgentStage.SCORE,
    AgentStage.EXPLAIN,
    AgentStage.APPROVE,
    AgentStage.EXECUTE,
    AgentStage.REPORT,
]


class DiffHunk(BaseModel):
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    added_lines: List[int] = Field(default_factory=list)
    removed_lines: List[int] = Field(default_factory=list)
    header: str = ""
    raw_lines: List[str] = Field(default_factory=list)


class FileChange(BaseModel):
    file_path: str
    service: str
    change_type: Literal["modified", "added", "deleted"] = "modified"
    lines_added: int = 0
    lines_deleted: int = 0
    hunks: List[DiffHunk] = Field(default_factory=list)
    changed_symbols: List[str] = Field(default_factory=list)
    diff_touches_signature_or_return: bool = False
    diff_touches_constants: bool = False
    diff_is_comment_or_docstring_only: bool = False


class SymbolInfo(BaseModel):
    symbol_id: str
    name: str
    kind: Literal["function", "method", "class", "constant", "module"]
    file_path: str
    service: str
    start_line: int
    end_line: int
    calls: List[str] = Field(default_factory=list)
    imports: List[str] = Field(default_factory=list)
    is_test: bool = False


class GraphNode(BaseModel):
    id: str
    label: str
    node_type: Literal["service", "file", "symbol", "test"]
    service: str
    file_path: str
    start_line: Optional[int] = None
    end_line: Optional[int] = None
    changed: bool = False
    risk_score: Optional[float] = None


class GraphEdge(BaseModel):
    source: str
    target: str
    edge_type: Literal["IMPORTS", "CALLS", "DEFINES", "TESTS", "CROSS_SERVICE"]
    file_path: str
    line_number: int
    evidence: str


class DependencyGraphPayload(BaseModel):
    nodes: List[GraphNode]
    edges: List[GraphEdge]
    changed_node_ids: List[str]
    affected_services: List[str]
    parse_warnings: List[str] = Field(default_factory=list)


class EvidenceSnippet(BaseModel):
    citation: str
    file_path: str
    start_line: int
    end_line: int
    role: Literal["diff_target", "dependency_callsite", "test_assertion", "constant_or_rule"]
    content: str
    redacted: bool = False
    injection_flagged: bool = False


class FeatureVector(BaseModel):
    change_lines_added: int
    change_lines_deleted: int
    change_files_count: int
    change_symbols_count: int
    cross_service_blast_radius: int
    is_same_service: int
    direct_file_hit: int
    direct_symbol_hit: int
    min_dep_distance: int
    num_paths_to_changed_symbols: int
    affected_symbol_overlap_ratio: float
    test_historical_fail_rate: float
    test_recent_fail_streak: int
    test_avg_duration_ms: float
    test_is_integration: int
    is_pricing_or_payment_critical: int
    diff_touches_signature_or_return: int
    diff_touches_constants: int
    diff_is_comment_or_docstring_only: int


class FeatureAttribution(BaseModel):
    feature: str
    value: float
    shap_value: float
    direction: Literal["increases_risk", "decreases_risk", "neutral"]


class GraphMetrics(BaseModel):
    changed_symbol_in_degree: int = 0
    changed_symbol_fan_out: int = 0
    test_usage_degree: int = 0
    affected_subgraph_size: int = 0
    centrality_score: float = 0.0


class TestRiskPrediction(BaseModel):
    test_nodeid: str
    test_name: str
    file_path: str
    service: str
    ml_failure_prob: float
    deterministic_score: float
    hybrid_score: float
    fusion_score: Optional[float] = None
    runtime_covered_lines: int = 0
    runtime_coverage_hit: bool = False
    graph_metrics: Optional[GraphMetrics] = None
    feature_attributions: List[FeatureAttribution] = Field(default_factory=list)
    shap_base_value: Optional[float] = None
    shap_method: Optional[str] = None
    scoring_basis: Literal["deterministic_core", "experimental_ml_assisted", "synthetic_demo"] = "deterministic_core"
    ml_is_experimental: bool = True
    confidence_level: Literal["HIGH", "MODERATE", "LOW_UNCERTAIN"] = "MODERATE"
    risk_tier: Literal["HIGH", "MEDIUM", "LOW"]
    min_dep_distance: int
    dependency_paths: List[List[str]] = Field(default_factory=list)
    direct_changed_symbols: List[str] = Field(default_factory=list)
    features: FeatureVector
    evidence: List[EvidenceSnippet] = Field(default_factory=list)
    explanation_summary: str = ""
    explanation_reasons: List[str] = Field(default_factory=list)
    uncertainty_note: Optional[str] = None
    recommended_for_run: bool = False


class UncoveredChangedSymbol(BaseModel):
    symbol_id: str
    file_path: str
    start_line: int
    end_line: int
    uncovered_lines: List[int] = Field(default_factory=list)
    reason: str


class CoverageImpactSummary(BaseModel):
    collected: bool = False
    timed_out: bool = False
    duration_ms: float = 0.0
    total_changed_lines_checked: int = 0
    covered_changed_lines_count: int = 0
    changed_line_coverage_pct: float = 0.0
    uncovered_changed_lines: Dict[str, List[int]] = Field(default_factory=dict)
    uncovered_symbols: List[UncoveredChangedSymbol] = Field(default_factory=list)
    runtime_hit_tests: Dict[str, int] = Field(default_factory=dict)
    notes: str = ""


class ProposedRegressionTest(BaseModel):
    proposal_id: str
    target_symbol: str
    target_file: str
    suggested_test_file: str
    test_name: str
    rationale: str
    code: str
    syntax_valid: bool = True
    status: Literal["PROPOSED_REQUIRES_APPROVAL", "APPROVED", "REJECTED"] = "PROPOSED_REQUIRES_APPROVAL"


class ProposedRemediation(BaseModel):
    remediation_id: str
    title: str
    rationale: str
    target_file: str
    unified_diff: str
    validation_errors: List[str] = Field(default_factory=list)
    approval_status: Literal["PENDING_REVIEW", "APPROVED_VERIFIED", "APPROVED_FAILED", "REJECTED"] = "PENDING_REVIEW"
    reviewer: Optional[str] = None
    review_notes: Optional[str] = None
    verification_report: Optional["SandboxExecutionReport"] = None


class AgentAnalysisPayload(BaseModel):
    provider_used: Literal["ollama", "openai_compatible", "deterministic_fallback"] = "deterministic_fallback"
    model_id: str = "deterministic-ast-v1"
    used_external_llm: bool = False
    grounding_verified: bool = True
    grounding_warnings: List[str] = Field(default_factory=list)
    tools_invoked: List[str] = Field(default_factory=list)
    executive_summary: str = ""
    failure_root_cause: Optional[str] = None
    recommended_actions: List[str] = Field(default_factory=list)
    proposed_remediation: Optional[ProposedRemediation] = None


class RemediationApprovalRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"] = "APPROVE"
    reviewer: str = "staff-engineer"
    notes: str = ""
    tests_to_run: List[str] = Field(default_factory=list)


class SecurityScanReport(BaseModel):
    secrets_redacted_count: int = 0
    secret_findings: List[str] = Field(default_factory=list)
    prompt_injection_warnings: List[str] = Field(default_factory=list)
    validation_errors: List[str] = Field(default_factory=list)


class ApprovalRequest(BaseModel):
    approved_tests: List[str] = Field(default_factory=list)
    reviewer: str = "staff-engineer"
    decision: Literal["APPROVE", "REJECT"] = "APPROVE"
    notes: str = ""


class SingleTestOutcome(BaseModel):
    test_nodeid: str
    status: Literal["PASSED", "FAILED", "ERROR", "SKIPPED"]
    duration_ms: float = 0.0
    predicted_prob: float = 0.0
    risk_tier: str = "LOW"
    failure_excerpt: str = ""


class SandboxExecutionReport(BaseModel):
    executed: bool
    command: str
    exit_code: int
    timed_out: bool = False
    duration_ms: float = 0.0
    total_executed: int = 0
    passed_count: int = 0
    failed_count: int = 0
    error_count: int = 0
    outcomes: List[SingleTestOutcome] = Field(default_factory=list)
    stdout: str = ""
    stderr: str = ""
    run_precision_at_recommended: Optional[float] = None
    run_recall_of_failures: Optional[float] = None


class AuditEvent(BaseModel):
    timestamp_utc: str
    stage: AgentStage
    status: Literal["ENTERED", "COMPLETED", "BLOCKED", "FAILED", "REJECTED"]
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class AnalyzeRequest(BaseModel):
    repo_id: str = "synthetic-swiggy-demo"
    commit_sha: Optional[str] = None
    scenario_id: Optional[str] = None
    raw_diff: Optional[str] = None
    title: Optional[str] = None
    model_name: Literal["logistic_regression", "random_forest", "hist_gradient_boosting"] = "random_forest"
    collect_coverage: bool = True
    agent_provider: Optional[Literal["auto", "ollama", "openai_compatible", "deterministic_fallback"]] = "auto"


class RegisterRepoRequest(BaseModel):
    repo_id: str
    path: str
    display_name: Optional[str] = None
    source_subdir: str = "src"
    test_subdir: str = "tests"
    license_name: str = "Local Git Repository"


class AnalysisRun(BaseModel):
    run_id: str
    created_at_utc: str
    title: str
    repo_id: str = "synthetic-swiggy-demo"
    repo_display_name: str = "Synthetic 6-Service Delivery Demo"
    dataset_source: Literal["real_oss", "synthetic"] = "synthetic"
    license_name: str = "Synthetic Demo Only"
    commit_sha: Optional[str] = None
    parent_sha: Optional[str] = None
    scenario_id: Optional[str] = None
    is_synthetic_demo: bool = True
    ml_validation_status: str = "EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE"
    primary_scoring_basis: Literal["deterministic_core", "synthetic_demo_ml"] = "deterministic_core"
    synthetic_disclaimer: str = (
        "No affiliation, access, or integration with Swiggy internal repositories or production data."
    )
    current_stage: AgentStage
    completed_stages: List[AgentStage] = Field(default_factory=list)
    model_used: str = "random_forest"
    raw_diff: str
    file_changes: List[FileChange] = Field(default_factory=list)
    security_scan: SecurityScanReport = Field(default_factory=SecurityScanReport)
    dependency_graph: Optional[DependencyGraphPayload] = None
    predictions: List[TestRiskPrediction] = Field(default_factory=list)
    approval_status: Literal["PENDING", "APPROVED", "REJECTED"] = "PENDING"
    approval_record: Optional[ApprovalRequest] = None
    execution_report: Optional[SandboxExecutionReport] = None
    coverage_summary: Optional[CoverageImpactSummary] = None
    proposed_tests: List[ProposedRegressionTest] = Field(default_factory=list)
    agent_analysis: Optional[AgentAnalysisPayload] = None
    audit_log: List[AuditEvent] = Field(default_factory=list)
    error_message: Optional[str] = None
