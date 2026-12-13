export type AgentStage =
  | "INSPECT"
  | "PARSE"
  | "TRACE"
  | "RETRIEVE"
  | "SCORE"
  | "EXPLAIN"
  | "APPROVE"
  | "EXECUTE"
  | "REPORT";

export const STAGE_ORDER: AgentStage[] = [
  "INSPECT",
  "PARSE",
  "TRACE",
  "RETRIEVE",
  "SCORE",
  "EXPLAIN",
  "APPROVE",
  "EXECUTE",
  "REPORT",
];

export interface RepoItem {
  repo_id: string;
  display_name: string;
  dataset_source: "real_oss" | "synthetic";
  license_name: string;
  upstream_url: string;
  source_subdir: string;
  test_subdir: string;
  rationale: string;
}

export interface CommitItem {
  sha: string;
  short_sha: string;
  committed_at: string;
  author: string;
  subject: string;
}

export interface DiffHunk {
  old_start: number;
  old_count: number;
  new_start: number;
  new_count: number;
  added_lines: number[];
  removed_lines: number[];
  header: string;
  raw_lines: string[];
}

export interface FileChange {
  file_path: string;
  service: string;
  change_type: string;
  lines_added: number;
  lines_deleted: number;
  hunks: DiffHunk[];
  changed_symbols: string[];
  diff_touches_signature_or_return: boolean;
  diff_touches_constants: boolean;
  diff_is_comment_or_docstring_only: boolean;
}

export interface GraphNode {
  id: string;
  label: string;
  node_type: "service" | "file" | "symbol" | "test";
  service: string;
  file_path: string;
  start_line?: number;
  end_line?: number;
  changed: boolean;
  risk_score?: number | null;
}

export interface GraphEdge {
  source: string;
  target: string;
  edge_type: "IMPORTS" | "CALLS" | "DEFINES" | "TESTS" | "CROSS_SERVICE";
  file_path: string;
  line_number: number;
  evidence: string;
}

export interface DependencyGraphPayload {
  nodes: GraphNode[];
  edges: GraphEdge[];
  changed_node_ids: string[];
  affected_services: string[];
  parse_warnings: string[];
}

export interface EvidenceSnippet {
  citation: string;
  file_path: string;
  start_line: number;
  end_line: number;
  role: string;
  content: string;
  redacted: boolean;
  injection_flagged: boolean;
}

export interface FeatureVector {
  change_lines_added: number;
  change_lines_deleted: number;
  change_files_count: number;
  change_symbols_count: number;
  cross_service_blast_radius: number;
  is_same_service: number;
  direct_file_hit: number;
  direct_symbol_hit: number;
  min_dep_distance: number;
  num_paths_to_changed_symbols: number;
  affected_symbol_overlap_ratio: number;
  test_historical_fail_rate: number;
  test_recent_fail_streak: number;
  test_avg_duration_ms: number;
  test_is_integration: number;
  is_pricing_or_payment_critical: number;
  diff_touches_signature_or_return: number;
  diff_touches_constants: number;
  diff_is_comment_or_docstring_only: number;
}

export interface FeatureAttribution {
  feature: string;
  value: number;
  shap_value: number;
  direction: "increases_risk" | "decreases_risk" | "neutral";
}

export interface GraphMetrics {
  changed_symbol_in_degree: number;
  changed_symbol_fan_out: number;
  test_usage_degree: number;
  affected_subgraph_size: number;
  centrality_score: number;
}

export interface TestRiskPrediction {
  test_nodeid: string;
  test_name: string;
  file_path: string;
  service: string;
  ml_failure_prob: number;
  deterministic_score: number;
  hybrid_score: number;
  fusion_score?: number | null;
  runtime_covered_lines?: number;
  runtime_coverage_hit?: boolean;
  graph_metrics?: GraphMetrics | null;
  feature_attributions?: FeatureAttribution[];
  shap_base_value?: number | null;
  shap_method?: string | null;
  scoring_basis: "deterministic_core" | "experimental_ml_assisted" | "synthetic_demo";
  ml_is_experimental: boolean;
  confidence_level: "HIGH" | "MODERATE" | "LOW_UNCERTAIN";
  risk_tier: "HIGH" | "MEDIUM" | "LOW";
  min_dep_distance: number;
  dependency_paths: string[][];
  direct_changed_symbols: string[];
  features: FeatureVector;
  evidence: EvidenceSnippet[];
  explanation_summary: string;
  explanation_reasons: string[];
  uncertainty_note?: string | null;
  recommended_for_run: boolean;
}

export interface UncoveredChangedSymbol {
  symbol_id: string;
  file_path: string;
  start_line: number;
  end_line: number;
  uncovered_lines: number[];
  reason: string;
}

export interface CoverageImpactSummary {
  collected: boolean;
  timed_out: boolean;
  duration_ms: number;
  total_changed_lines_checked: number;
  covered_changed_lines_count: number;
  changed_line_coverage_pct: number;
  uncovered_changed_lines: Record<string, number[]>;
  uncovered_symbols: UncoveredChangedSymbol[];
  runtime_hit_tests: Record<string, number>;
  notes: string;
}

export interface ProposedRegressionTest {
  proposal_id: string;
  target_symbol: string;
  target_file: string;
  suggested_test_file: string;
  test_name: string;
  rationale: string;
  code: string;
  syntax_valid: boolean;
  status: "PROPOSED_REQUIRES_APPROVAL" | "APPROVED" | "REJECTED";
}

export interface ProposedRemediation {
  remediation_id: string;
  title: string;
  rationale: string;
  target_file: string;
  unified_diff: string;
  validation_errors: string[];
  approval_status: "PENDING_REVIEW" | "APPROVED_VERIFIED" | "APPROVED_FAILED" | "REJECTED";
  reviewer?: string | null;
  review_notes?: string | null;
  verification_report?: SandboxExecutionReport | null;
}

export interface AgentAnalysisPayload {
  provider_used: "ollama" | "openai_compatible" | "deterministic_fallback";
  model_id: string;
  used_external_llm: boolean;
  grounding_verified: boolean;
  grounding_warnings: string[];
  tools_invoked: string[];
  executive_summary: string;
  failure_root_cause?: string | null;
  recommended_actions: string[];
  proposed_remediation?: ProposedRemediation | null;
}

export interface SecurityScanReport {
  secrets_redacted_count: number;
  secret_findings: string[];
  prompt_injection_warnings: string[];
  validation_errors: string[];
}

export interface SingleTestOutcome {
  test_nodeid: string;
  status: "PASSED" | "FAILED" | "ERROR" | "SKIPPED";
  duration_ms: number;
  predicted_prob: number;
  risk_tier: string;
  failure_excerpt: string;
}

export interface SandboxExecutionReport {
  executed: boolean;
  command: string;
  exit_code: number;
  timed_out: boolean;
  duration_ms: number;
  total_executed: number;
  passed_count: number;
  failed_count: number;
  error_count: number;
  outcomes: SingleTestOutcome[];
  stdout: string;
  stderr: string;
  run_precision_at_recommended?: number | null;
  run_recall_of_failures?: number | null;
}

export interface AuditEvent {
  timestamp_utc: string;
  stage: AgentStage;
  status: "ENTERED" | "COMPLETED" | "BLOCKED" | "FAILED" | "REJECTED";
  message: string;
  details: Record<string, unknown>;
}

export interface AnalysisRun {
  run_id: string;
  created_at_utc: string;
  title: string;
  repo_id: string;
  repo_display_name: string;
  dataset_source: "real_oss" | "synthetic";
  license_name: string;
  commit_sha?: string | null;
  parent_sha?: string | null;
  scenario_id?: string | null;
  is_synthetic_demo: boolean;
  ml_validation_status: string;
  primary_scoring_basis: "deterministic_core" | "synthetic_demo_ml";
  synthetic_disclaimer: string;
  current_stage: AgentStage;
  completed_stages: AgentStage[];
  model_used: string;
  raw_diff: string;
  file_changes: FileChange[];
  security_scan: SecurityScanReport;
  dependency_graph?: DependencyGraphPayload | null;
  predictions: TestRiskPrediction[];
  approval_status: "PENDING" | "APPROVED" | "REJECTED";
  execution_report?: SandboxExecutionReport | null;
  coverage_summary?: CoverageImpactSummary | null;
  proposed_tests?: ProposedRegressionTest[];
  agent_analysis?: AgentAnalysisPayload | null;
  audit_log: AuditEvent[];
  error_message?: string | null;
}

export interface ScenarioItem {
  scenario_id: string;
  title: string;
  service: string;
  severity_hint: string;
  description: string;
  raw_diff: string;
}

export interface MetricBlock {
  total_pairs?: number;
  total_positives?: number;
  precision: number;
  recall: number;
  f1: number;
  pr_auc: number;
  brier_score: number;
  confusion_matrix: { tn: number; fp: number; fn: number; tp: number };
  false_negatives?: number;
  precision_at_3: number;
  recall_at_3: number;
  precision_at_5: number;
  recall_at_5: number;
  precision_at_10: number;
  recall_at_10: number;
}

export interface RealMlReport {
  generated_at_utc: string;
  dataset_source: "real_oss";
  mixed_with_synthetic: boolean;
  dataset_summary: {
    total_supervised_pairs: number;
    confirmed_change_failures: number;
    confirmed_passes: number;
    positive_failure_rate: number;
    pair_duplicates_removed: number;
    zero_missing_values: boolean;
  };
  repositories: {
    repo_id: string;
    display_name: string;
    license: string;
    processed_commits: number;
    label_counts: Record<string, number>;
  }[];
  leakage_checks: Record<string, boolean>;
  decision_gate: {
    ml_validation_status: string;
    primary_recommended_core: string;
    sufficient_real_positive_samples: boolean;
    ml_beats_deterministic_cross_repo: boolean;
    rationale: string;
    additional_data_required: string[];
  };
  temporal_holdout_metrics: Record<string, MetricBlock>;
  leave_one_repo_out_metrics: Record<string, MetricBlock>;
  group_kfold_cv_metrics: Record<string, MetricBlock>;
  ablation_experiments_gkf: Record<string, MetricBlock>;
  feature_importances_rf: { feature: string; importance: number }[];
  calibration_bins_loro_rf: {
    bin: string;
    count: number;
    mean_predicted_prob: number | null;
    observed_fail_rate: number | null;
  }[];
  error_analysis_loro_rf: {
    sample_false_negatives: {
      repo_id: string;
      commit_sha: string;
      subject: string;
      test_nodeid: string;
      predicted_prob: number;
      min_dep_distance: number;
      is_same_service: number;
    }[];
    sample_false_positives: {
      repo_id: string;
      commit_sha: string;
      subject: string;
      test_nodeid: string;
      predicted_prob: number;
      min_dep_distance: number;
    }[];
  };
}

export interface SyntheticMlReport {
  generated_at_utc: string;
  is_synthetic: boolean;
  dataset_summary: {
    total_commits: number;
    total_tests: number;
    total_pairs: number;
    positive_failures: number;
    positive_rate: number;
    temporal_train_commits: number;
    temporal_test_commits: number;
    generation_protocol: string;
    limitations: string;
  };
  leakage_checks: Record<string, boolean>;
  temporal_holdout_metrics: Record<string, MetricBlock>;
  group_kfold_cv_metrics: Record<string, MetricBlock>;
  ablation_experiments: Record<string, MetricBlock>;
  feature_importances: { feature: string; importance: number }[];
  calibration_bins_rf_holdout: {
    bin: string;
    count: number;
    mean_predicted_prob: number | null;
    observed_fail_rate: number | null;
  }[];
  error_analysis: {
    sample_false_positives: {
      commit_id: string;
      test_nodeid: string;
      predicted_prob: number;
      min_dep_distance: number;
      reason: string;
    }[];
    sample_false_negatives: {
      commit_id: string;
      test_nodeid: string;
      predicted_prob: number;
      min_dep_distance: number;
      reason: string;
    }[];
  };
  boosting_justification: string;
}

export interface CombinedMlReport {
  real_report: RealMlReport | null;
  real_provenance: {
    extraction_protocol: string;
    repositories: {
      repo_id: string;
      rationale: string;
      upstream_url: string;
      license: string;
      infra_commits_skipped: number;
      duplicates_skipped: number;
    }[];
  } | null;
  synthetic_report: SyntheticMlReport;
}
