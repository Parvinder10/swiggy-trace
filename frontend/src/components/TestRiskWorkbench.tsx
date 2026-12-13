import React from "react";
import { FlaskConical, Play, ShieldCheck, XCircle, AlertTriangle, FileSearch } from "lucide-react";
import type { AnalysisRun, TestRiskPrediction } from "../types";

interface Props {
  run: AnalysisRun;
  selectedTestNodeid: string | null;
  onSelectTest: (nodeid: string) => void;
  approvedSet: Set<string>;
  onToggleApproveTest: (nodeid: string) => void;
  onBulkSelect: (mode: "recommended" | "high" | "all" | "clear") => void;
  reviewer: string;
  onReviewerChange: (val: string) => void;
  notes: string;
  onNotesChange: (val: string) => void;
  onApproveExecute: () => void;
  onReject: () => void;
  submittingApproval: boolean;
}

export const TestRiskWorkbench: React.FC<Props> = ({
  run,
  selectedTestNodeid,
  onSelectTest,
  approvedSet,
  onToggleApproveTest,
  onBulkSelect,
  reviewer,
  onReviewerChange,
  notes,
  onNotesChange,
  onApproveExecute,
  onReject,
  submittingApproval,
}) => {
  const activePred: TestRiskPrediction | undefined =
    run.predictions.find((p) => p.test_nodeid === selectedTestNodeid) || run.predictions[0];

  const canApprove = run.current_stage === "APPROVE" && run.approval_status === "PENDING";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Provenance & Scoring Basis Banner */}
      <div className={`banner ${run.dataset_source === "real_oss" ? "banner-orange" : "banner-error"}`}>
        <ShieldCheck size={16} color={run.dataset_source === "real_oss" ? "#E96B0C" : "#D94841"} style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>Scoring Basis:</strong>{" "}
          <span className="mono">{run.repo_display_name}</span> ({run.license_name}) ·{" "}
          {run.commit_sha
            ? `Commit ${run.commit_sha.slice(0, 8)} (parent ${run.parent_sha?.slice(0, 8) ?? "?"})`
            : `Scenario ${run.scenario_id ?? "custom"}`}{" "}
          ·{" "}
          {run.primary_scoring_basis === "deterministic_core"
            ? "Deterministic AST Dependency Core drives triage; ML score is EXPERIMENTAL."
            : "Synthetic Demo Mode (24 synthetic mutations — not real-world validated)."}
        </div>
      </div>

      {/* Human Approval Gate Bar */}
      <div
        className={`approval-gate ${
          run.approval_status === "APPROVED"
            ? "approved"
            : run.approval_status === "REJECTED"
            ? "rejected"
            : ""
        }`}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span className={`chip ${canApprove ? "chip-orange-solid" : run.approval_status === "APPROVED" ? "chip-success" : "chip-error"}`}>
            GATE: {run.approval_status}
          </span>
          <span style={{ fontSize: 13, fontWeight: 500 }}>
            {canApprove
              ? `${approvedSet.size} test(s) queued for sandbox execution.`
              : run.approval_status === "APPROVED"
              ? `Executed ${run.execution_report?.total_executed ?? approvedSet.size} test(s) in isolated sandbox.`
              : "Execution rejected; sandbox untouched."}
          </span>
        </div>

        {canApprove && (
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <input
              type="text"
              className="input-text"
              value={reviewer}
              onChange={(e) => onReviewerChange(e.target.value)}
              placeholder="Reviewer"
              aria-label="Reviewer name"
              style={{ width: 125 }}
            />
            <input
              type="text"
              className="input-text"
              value={notes}
              onChange={(e) => onNotesChange(e.target.value)}
              placeholder="Approval note"
              aria-label="Approval note"
              style={{ width: 195 }}
            />
            <button
              className="btn btn-primary"
              disabled={submittingApproval || approvedSet.size === 0}
              onClick={onApproveExecute}
            >
              <Play size={13} />
              {submittingApproval ? "Running…" : `Run tests (${approvedSet.size})`}
            </button>
            <button
              className="btn btn-danger"
              disabled={submittingApproval}
              onClick={onReject}
            >
              <XCircle size={13} />
              Reject
            </button>
          </div>
        )}
      </div>

      <div className="split-pane">
        {/* Affected Test List */}
        <div className="pane">
          <div className="pane-header">
            <h3 className="pane-title">
              <FlaskConical size={15} color="#FC8019" />
              Affected Tests ({run.predictions.length})
            </h3>
            {canApprove && (
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <button className="btn" onClick={() => onBulkSelect("recommended")}>
                  Recommended
                </button>
                <button className="btn" onClick={() => onBulkSelect("high")}>
                  High
                </button>
                <button className="btn" onClick={() => onBulkSelect("all")}>
                  All
                </button>
                <button className="btn" onClick={() => onBulkSelect("clear")}>
                  Clear
                </button>
              </div>
            )}
          </div>
          <div style={{ maxHeight: 540, overflowY: "auto" }}>
            <table className="data-table" style={{ tableLayout: "fixed" }}>
              <thead>
                <tr>
                  <th style={{ width: 34 }}>Run</th>
                  <th>Test</th>
                  <th style={{ width: 68 }}>Tier</th>
                  <th style={{ width: 54 }}>Core</th>
                  <th style={{ width: 58 }}>ML</th>
                  <th style={{ width: 78 }}>Conf.</th>
                  <th style={{ width: 38 }}>Hop</th>
                </tr>
              </thead>
              <tbody>
                {run.predictions.map((p) => {
                  const isSel = activePred?.test_nodeid === p.test_nodeid;
                  const tierClass =
                    p.risk_tier === "HIGH"
                      ? "chip-error"
                      : p.risk_tier === "MEDIUM"
                      ? "chip-orange"
                      : "chip-success";
                  return (
                    <tr
                      key={p.test_nodeid}
                      className={isSel ? "selected-row" : ""}
                      onClick={() => onSelectTest(p.test_nodeid)}
                    >
                      <td onClick={(e) => e.stopPropagation()}>
                        <input
                          type="checkbox"
                          disabled={!canApprove}
                          checked={approvedSet.has(p.test_nodeid)}
                          onChange={() => onToggleApproveTest(p.test_nodeid)}
                          aria-label={`Select ${p.test_name}`}
                        />
                      </td>
                      <td style={{ overflow: "hidden" }}>
                        <div
                          className="mono"
                          style={{
                            fontWeight: 600,
                            fontSize: 11.5,
                            whiteSpace: "nowrap",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                          }}
                          title={p.test_name}
                        >
                          {p.test_name}
                        </div>
                        <div
                          style={{
                            fontSize: 10.5,
                            color: "var(--text-secondary)",
                            whiteSpace: "nowrap",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                          }}
                          title={p.file_path}
                        >
                          {p.file_path}
                        </div>
                      </td>
                      <td>
                        <span className={`chip ${tierClass}`}>{p.risk_tier}</span>
                      </td>
                      <td className="mono" style={{ fontWeight: 600 }}>
                        {(p.deterministic_score * 100).toFixed(0)}%
                      </td>
                      <td className="mono" style={{ fontSize: 11, color: "var(--text-secondary)" }}>
                        {(p.ml_failure_prob * 100).toFixed(0)}%
                      </td>
                      <td>
                        <span className="chip" style={{ fontSize: 10 }}>
                          {p.confidence_level === "LOW_UNCERTAIN" ? "LOW" : p.confidence_level}
                        </span>
                      </td>
                      <td className="mono">
                        {p.min_dep_distance >= 99 ? "—" : `${p.min_dep_distance}`}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Evidence Panel */}
        <div className="pane">
          <div className="pane-header">
            <h3 className="pane-title">
              <FileSearch size={15} color="#FC8019" />
              Evidence &amp; Coverage Panel
            </h3>
            {activePred && (
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {activePred.runtime_coverage_hit && (
                  <span className="chip chip-success">
                    pytest-cov: {activePred.runtime_covered_lines} line(s)
                  </span>
                )}
                <span className="chip chip-orange">{activePred.scoring_basis}</span>
                <span className="chip">{activePred.confidence_level}</span>
              </div>
            )}
          </div>
          <div className="pane-body">
            {!activePred ? (
              <div style={{ color: "var(--text-secondary)" }}>
                Select a test row to inspect evidence and AST paths.
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                <div>
                  <div className="mono" style={{ fontWeight: 700, fontSize: 12.5 }}>
                    {activePred.test_nodeid}
                  </div>
                  <div style={{ marginTop: 4 }}>{activePred.explanation_summary}</div>
                </div>

                {activePred.uncertainty_note && (
                  <div className="banner banner-orange">
                    <AlertTriangle size={14} color="#E96B0C" style={{ flexShrink: 0, marginTop: 2 }} />
                    <div>
                      <strong>Uncertainty:</strong> {activePred.uncertainty_note}
                    </div>
                  </div>
                )}

                <div>
                  <div className="kpi-label" style={{ marginBottom: 4 }}>
                    Drivers &amp; Provenance
                  </div>
                  <ul style={{ margin: 0, paddingLeft: 18 }}>
                    {activePred.explanation_reasons.map((r, idx) => (
                      <li key={idx} style={{ marginBottom: 4 }}>
                        {r}
                      </li>
                    ))}
                  </ul>
                </div>

                {activePred.dependency_paths.length > 0 && (
                  <div>
                    <div className="kpi-label" style={{ marginBottom: 4 }}>
                      AST Dependency Paths
                    </div>
                    {activePred.dependency_paths.map((path, idx) => (
                      <div
                        key={idx}
                        className="mono"
                        style={{
                          fontSize: 11.5,
                          background: "var(--bg)",
                          padding: "6px 9px",
                          border: "1px solid var(--border)",
                          borderRadius: "var(--radius-sm)",
                          marginBottom: 4,
                        }}
                      >
                        {path.join(" → ")}
                      </div>
                    ))}
                  </div>
                )}

                {activePred.graph_metrics && (
                  <div>
                    <div className="kpi-label" style={{ marginBottom: 4 }}>
                      Graph Structural Intelligence
                    </div>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <span className="chip">
                        fan-out: {activePred.graph_metrics.changed_symbol_fan_out}
                      </span>
                      <span className="chip">
                        in-degree: {activePred.graph_metrics.changed_symbol_in_degree}
                      </span>
                      <span className="chip">
                        subgraph: {activePred.graph_metrics.affected_subgraph_size} nodes
                      </span>
                      <span className="chip chip-orange">
                        centrality: {(activePred.graph_metrics.centrality_score * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>
                )}

                {activePred.feature_attributions && activePred.feature_attributions.length > 0 && (
                  <div>
                    <div className="kpi-label" style={{ marginBottom: 4 }}>
                      Explainable AI · {activePred.shap_method || "SHAP"} (Base{" "}
                      {activePred.shap_base_value != null ? activePred.shap_base_value.toFixed(3) : "—"})
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                      {activePred.feature_attributions.map((attr) => (
                        <div
                          key={attr.feature}
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            fontSize: 11.5,
                            padding: "4px 8px",
                            background: "var(--bg)",
                            border: "1px solid var(--border)",
                            borderRadius: "var(--radius-sm)",
                          }}
                        >
                          <span className="mono">
                            {attr.feature} = <strong>{attr.value}</strong>
                          </span>
                          <span
                            className={`chip ${
                              attr.direction === "increases_risk"
                                ? "chip-error"
                                : attr.direction === "decreases_risk"
                                ? "chip-success"
                                : ""
                            }`}
                          >
                            {attr.shap_value >= 0 ? `+${attr.shap_value.toFixed(4)}` : attr.shap_value.toFixed(4)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div>
                  <div className="kpi-label" style={{ marginBottom: 4 }}>
                    Pre-Execution Feature Signals
                  </div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <span className="chip">
                      overlap: {(activePred.features.affected_symbol_overlap_ratio * 100).toFixed(0)}%
                    </span>
                    <span className="chip">
                      paths: {activePred.features.num_paths_to_changed_symbols}
                    </span>
                    <span className="chip">
                      const: {activePred.features.diff_touches_constants ? "yes" : "no"}
                    </span>
                    <span className="chip">
                      sig/ret: {activePred.features.diff_touches_signature_or_return ? "yes" : "no"}
                    </span>
                    <span className="chip">
                      comment_only: {activePred.features.diff_is_comment_or_docstring_only ? "yes" : "no"}
                    </span>
                  </div>
                </div>

                {run.coverage_summary?.collected && (
                  <div className="banner banner-orange">
                    <div>
                      <strong>Runtime Coverage (pytest-cov):</strong>{" "}
                      {run.coverage_summary.changed_line_coverage_pct.toFixed(1)}% of changed lines covered (
                      {run.coverage_summary.covered_changed_lines_count}/
                      {run.coverage_summary.total_changed_lines_checked}).
                      {run.coverage_summary.uncovered_symbols.length > 0 && (
                        <span>
                          {" "}
                          Uncovered symbol(s):{" "}
                          {run.coverage_summary.uncovered_symbols.map((u) => u.symbol_id).join(", ")}.
                        </span>
                      )}
                    </div>
                  </div>
                )}

                {run.proposed_tests && run.proposed_tests.length > 0 && (
                  <div>
                    <div className="kpi-label" style={{ marginBottom: 4 }}>
                      Proposed Regression Tests ({run.proposed_tests.length})
                    </div>
                    {run.proposed_tests.map((pt) => (
                      <div key={pt.proposal_id} style={{ marginBottom: 8 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, marginBottom: 3 }}>
                          <span className="mono" style={{ fontWeight: 600 }}>
                            {pt.suggested_test_file}::{pt.test_name}
                          </span>
                          <span className={`chip ${pt.syntax_valid ? "chip-orange" : "chip-error"}`}>
                            {pt.syntax_valid ? "AST valid · needs approval" : "syntax error"}
                          </span>
                        </div>
                        <pre className="code-block" style={{ maxHeight: 120, overflowY: "auto" }}>
                          {pt.code}
                        </pre>
                      </div>
                    ))}
                  </div>
                )}

                <div>
                  <div className="kpi-label" style={{ marginBottom: 6 }}>
                    Retrieved Source &amp; Test Citations ({activePred.evidence.length})
                  </div>
                  {activePred.evidence.length === 0 ? (
                    <div className="banner banner-orange">No verbatim snippets retrieved.</div>
                  ) : (
                    activePred.evidence.map((ev) => (
                      <div key={ev.citation} style={{ marginBottom: 10 }}>
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            fontSize: 11.5,
                            marginBottom: 3,
                          }}
                        >
                          <span className="mono" style={{ fontWeight: 600 }}>
                            {ev.citation}
                          </span>
                          <span className="chip chip-orange">{ev.role}</span>
                        </div>
                        <pre className="code-block" style={{ maxHeight: 160, overflowY: "auto" }}>
                          {ev.content}
                        </pre>
                      </div>
                    ))
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
