import React from "react";
import { FileCheck2, Download, Terminal, Activity, Bot, ShieldCheck, Play, XCircle } from "lucide-react";
import type { AnalysisRun } from "../types";

interface Props {
  run: AnalysisRun;
  onExportRun: () => void;
  onApproveRemediation?: (decision: "APPROVE" | "REJECT") => void;
  submittingRemediation?: boolean;
}

export const ExecutionAuditView: React.FC<Props> = ({
  run,
  onExportRun,
  onApproveRemediation,
  submittingRemediation = false,
}) => {
  const exec = run.execution_report;
  const agent = run.agent_analysis;
  const rem = agent?.proposed_remediation;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="pane">
        <div className="pane-header">
          <h3 className="pane-title">
            <FileCheck2 size={15} color="#FC8019" />
            Sandbox Test Execution
          </h3>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            {exec && (
              <span className={`chip ${exec.exit_code === 0 ? "chip-success" : "chip-error"}`}>
                EXIT {exec.exit_code} · {exec.duration_ms.toFixed(0)} ms
              </span>
            )}
            <button className="btn" onClick={onExportRun} title="Export run JSON">
              <Download size={13} />
              Export
            </button>
          </div>
        </div>
        <div className="pane-body">
          {!exec ? (
            <div className="banner banner-orange">
              Awaiting test approval. Open <strong>Tests</strong> to approve and run a bounded subset.
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div className="kpi-bar">
                <div className="kpi-item">
                  <span className="kpi-label">Executed</span>
                  <span className="kpi-val">{exec.total_executed}</span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Passed</span>
                  <span className="kpi-val" style={{ color: "var(--success)" }}>{exec.passed_count}</span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Failed</span>
                  <span className="kpi-val" style={{ color: exec.failed_count > 0 ? "var(--error)" : "var(--charcoal)" }}>
                    {exec.failed_count}
                  </span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Recall of Failures</span>
                  <span className="kpi-val">
                    {exec.run_recall_of_failures != null
                      ? `${(exec.run_recall_of_failures * 100).toFixed(1)}%`
                      : "N/A"}
                  </span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Recommended Precision</span>
                  <span className="kpi-val">
                    {exec.run_precision_at_recommended != null
                      ? `${(exec.run_precision_at_recommended * 100).toFixed(1)}%`
                      : "N/A"}
                  </span>
                </div>
              </div>

              <div className="mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                Allowlisted command: {exec.command}
              </div>

              <table className="data-table">
                <thead>
                  <tr>
                    <th>Test Node</th>
                    <th>Outcome</th>
                    <th>Score</th>
                    <th>Tier</th>
                    <th>Duration</th>
                    <th>Failure Excerpt</th>
                  </tr>
                </thead>
                <tbody>
                  {exec.outcomes.map((o) => (
                    <tr key={o.test_nodeid}>
                      <td className="mono" style={{ fontSize: 12 }}>
                        {o.test_nodeid}
                      </td>
                      <td>
                        <span className={`chip ${o.status === "PASSED" ? "chip-success" : "chip-error"}`}>
                          {o.status}
                        </span>
                      </td>
                      <td className="mono">{(o.predicted_prob * 100).toFixed(0)}%</td>
                      <td>{o.risk_tier}</td>
                      <td className="mono">{o.duration_ms.toFixed(1)} ms</td>
                      <td className="mono" style={{ fontSize: 11, maxWidth: 340 }}>
                        {o.failure_excerpt || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div>
                <div className="kpi-label" style={{ marginBottom: 4, display: "flex", alignItems: "center", gap: 5 }}>
                  <Terminal size={12} /> Pytest Console Output
                </div>
                <pre className="code-block" style={{ maxHeight: 220, overflowY: "auto" }}>
                  {exec.stdout || "(no stdout)"}
                  {exec.stderr ? `\n--- STDERR ---\n${exec.stderr}` : ""}
                </pre>
              </div>
            </div>
          )}
        </div>
      </div>

      {agent && (
        <div className="pane">
          <div className="pane-header">
            <h3 className="pane-title">
              <Bot size={15} color="#FC8019" />
              AI Agent Analysis &amp; Reviewed Remediation
            </h3>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              <span className="chip chip-orange">
                {agent.provider_used} ({agent.model_id})
              </span>
              <span className={`chip ${agent.grounding_verified ? "chip-success" : "chip-error"}`}>
                <ShieldCheck size={11} style={{ marginRight: 3 }} />
                {agent.grounding_verified ? "Citations Verified" : "Grounding Warning"}
              </span>
            </div>
          </div>
          <div className="pane-body" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            <div style={{ fontSize: 13 }}>{agent.executive_summary}</div>

            {agent.failure_root_cause && (
              <div className="banner banner-error">
                <strong>Failure Root Cause:</strong> {agent.failure_root_cause}
              </div>
            )}

            {agent.recommended_actions.length > 0 && (
              <ul style={{ margin: "0 0 0 18px", fontSize: 12.5 }}>
                {agent.recommended_actions.map((act, i) => (
                  <li key={i}>{act}</li>
                ))}
              </ul>
            )}

            {rem && (
              <div
                style={{
                  border: "1px solid var(--border)",
                  borderRadius: "var(--radius-sm)",
                  padding: 12,
                  background: "var(--bg)",
                  display: "flex",
                  flexDirection: "column",
                  gap: 10,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <div>
                    <strong style={{ fontSize: 13 }}>{rem.title}</strong>
                    <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>{rem.rationale}</div>
                  </div>
                  <span
                    className={`chip ${
                      rem.approval_status === "APPROVED_VERIFIED"
                        ? "chip-success"
                        : rem.approval_status === "PENDING_REVIEW"
                        ? "chip-orange-solid"
                        : "chip-error"
                    }`}
                  >
                    {rem.approval_status}
                  </span>
                </div>

                <pre className="code-block" style={{ maxHeight: 170, overflowY: "auto" }}>
                  {rem.unified_diff}
                </pre>

                {rem.approval_status === "PENDING_REVIEW" && onApproveRemediation && (
                  <div style={{ display: "flex", gap: 8 }}>
                    <button
                      className="btn btn-primary"
                      disabled={submittingRemediation}
                      onClick={() => onApproveRemediation("APPROVE")}
                    >
                      <Play size={13} />
                      {submittingRemediation ? "Verifying…" : "Approve & Verify Remediation"}
                    </button>
                    <button
                      className="btn btn-danger"
                      disabled={submittingRemediation}
                      onClick={() => onApproveRemediation("REJECT")}
                    >
                      <XCircle size={13} />
                      Reject
                    </button>
                  </div>
                )}

                {rem.verification_report && (
                  <div className={`banner ${rem.verification_report.exit_code === 0 ? "banner-success" : "banner-error"}`}>
                    Sandbox remediation verification exited with code {rem.verification_report.exit_code} (
                    {rem.verification_report.passed_count} passed, {rem.verification_report.failed_count} failed in{" "}
                    {rem.verification_report.duration_ms.toFixed(0)} ms).
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      <div className="pane">
        <div className="pane-header">
          <h3 className="pane-title">
            <Activity size={15} color="#FC8019" />
            State Machine Audit Trail ({run.audit_log.length} events)
          </h3>
          <span className="chip mono">{run.run_id}</span>
        </div>
        <div className="pane-body">
          <table className="data-table">
            <thead>
              <tr>
                <th>UTC Timestamp</th>
                <th>Stage</th>
                <th>Status</th>
                <th>Message</th>
              </tr>
            </thead>
            <tbody>
              {run.audit_log.map((ev, idx) => (
                <tr key={idx}>
                  <td className="mono" style={{ fontSize: 11.5 }}>
                    {ev.timestamp_utc.replace("T", " ").slice(0, 19)}
                  </td>
                  <td className="mono" style={{ fontWeight: 600 }}>
                    {ev.stage}
                  </td>
                  <td>
                    <span
                      className={`chip ${
                        ev.status === "COMPLETED"
                          ? "chip-success"
                          : ev.status === "BLOCKED"
                          ? "chip-orange-solid"
                          : ev.status === "FAILED" || ev.status === "REJECTED"
                          ? "chip-error"
                          : ""
                      }`}
                    >
                      {ev.status}
                    </span>
                  </td>
                  <td>{ev.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
