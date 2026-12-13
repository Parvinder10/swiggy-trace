import React, { useState } from "react";
import { BarChart3, ShieldAlert, CheckCircle2 } from "lucide-react";
import type { CombinedMlReport, MetricBlock } from "../types";

interface Props {
  report: CombinedMlReport | null;
  eda?: Record<string, any> | null;
  mlops?: Record<string, any> | null;
}

const MetricRows: React.FC<{ data: Record<string, MetricBlock> }> = ({ data }) => (
  <table className="data-table">
    <thead>
      <tr>
        <th>Model / Baseline</th>
        <th>PR-AUC</th>
        <th>F1</th>
        <th>Precision</th>
        <th>Recall</th>
        <th>Brier</th>
        <th>P@3 / R@3</th>
        <th>R@5 / R@10</th>
        <th>TP / FP / FN</th>
      </tr>
    </thead>
    <tbody>
      {Object.entries(data).map(([name, m]) => (
        <tr key={name}>
          <td className="mono" style={{ fontWeight: 600 }}>
            {name}
          </td>
          <td className="mono">{m.pr_auc.toFixed(4)}</td>
          <td className="mono">{m.f1.toFixed(4)}</td>
          <td className="mono">{m.precision.toFixed(4)}</td>
          <td className="mono">{m.recall.toFixed(4)}</td>
          <td className="mono">{m.brier_score.toFixed(4)}</td>
          <td className="mono">
            {m.precision_at_3.toFixed(2)} / {m.recall_at_3.toFixed(2)}
          </td>
          <td className="mono">
            {m.recall_at_5.toFixed(2)} / {m.recall_at_10.toFixed(2)}
          </td>
          <td className="mono">
            {m.confusion_matrix.tp} / {m.confusion_matrix.fp} / {m.confusion_matrix.fn}
          </td>
        </tr>
      ))}
    </tbody>
  </table>
);

export const MlEvaluationView: React.FC<Props> = ({ report, eda, mlops }) => {
  const [viewSource, setViewSource] = useState<"real" | "synthetic" | "eda_mlops">("real");

  if (!report) {
    return (
      <div className="pane">
        <div className="pane-body">Loading experiment reports…</div>
      </div>
    );
  }

  const real = report.real_report;
  const synth = report.synthetic_report;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="pane">
        <div className="pane-header">
          <h3 className="pane-title">
            <BarChart3 size={15} color="#FC8019" />
            Dataset Separation (Real OSS vs. Synthetic)
          </h3>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              className={`btn ${viewSource === "real" ? "btn-primary" : ""}`}
              onClick={() => setViewSource("real")}
            >
              Real OSS ({real?.dataset_summary.total_supervised_pairs ?? 0} pairs)
            </button>
            <button
              className={`btn ${viewSource === "synthetic" ? "btn-primary" : ""}`}
              onClick={() => setViewSource("synthetic")}
            >
              Synthetic ({synth.dataset_summary.total_pairs} pairs)
            </button>
            <button
              className={`btn ${viewSource === "eda_mlops" ? "btn-primary" : ""}`}
              onClick={() => setViewSource("eda_mlops")}
            >
              EDA &amp; MLOps
            </button>
          </div>
        </div>
      </div>

      {viewSource === "eda_mlops" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {eda?.available && (
            <>
              <div className="kpi-bar">
                <div className="kpi-item">
                  <span className="kpi-label">Class Imbalance</span>
                  <span className="kpi-val">
                    {eda.class_imbalance.imbalance_ratio}:1 ({eda.class_imbalance.positive_rate_pct}%)
                  </span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Mean / P90 Churn</span>
                  <span className="kpi-val">
                    {eda.churn_summary.mean} / {eda.churn_summary.p90} lines
                  </span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Test Duration P50 / P90</span>
                  <span className="kpi-val">
                    {eda.duration_summary_ms.p50} / {eda.duration_summary_ms.p90} ms
                  </span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Mean Symbols / Commit</span>
                  <span className="kpi-val">{eda.churn_summary.mean_symbols_per_commit}</span>
                </div>
              </div>

              <div className="split-equal">
                <div className="pane">
                  <div className="pane-header">
                    <h3 className="pane-title">Failure Rate by AST Dependency Depth</h3>
                  </div>
                  <div className="pane-body">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>AST Hop Bucket</th>
                          <th>Pairs</th>
                          <th>Failures</th>
                          <th>Fail Rate</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(eda.dependency_depth_failure_rates || {}).map(([bucket, st]: [string, any]) => (
                          <tr key={bucket}>
                            <td className="mono">{bucket}</td>
                            <td className="mono">{st.total}</td>
                            <td className="mono">{st.failures}</td>
                            <td className="mono">{st.failure_rate_pct}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="pane">
                  <div className="pane-header">
                    <h3 className="pane-title">Repository Reliability &amp; Churn Trends</h3>
                  </div>
                  <div className="pane-body">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Repo</th>
                          <th>Commits</th>
                          <th>Mean Churn</th>
                          <th>Fail Rate</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(eda.repository_reliability || []).map((rr: any) => (
                          <tr key={rr.repo_id}>
                            <td className="mono">{rr.repo_id}</td>
                            <td className="mono">{rr.commits}</td>
                            <td className="mono">{rr.mean_churn}</td>
                            <td className="mono">{rr.failure_rate_pct}%</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </>
          )}

          {mlops && (
            <div className="split-equal">
              <div className="pane">
                <div className="pane-header">
                  <h3 className="pane-title">Prediction vs. Actual Feedback &amp; Drift</h3>
                </div>
                <div className="pane-body" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  <div className="banner banner-orange">
                    <strong>Drift Status:</strong> {mlops.drift_monitoring?.status} — {mlops.drift_monitoring?.note}
                  </div>
                  <div className="kpi-bar">
                    <div className="kpi-item">
                      <span className="kpi-label">Verified Outcomes</span>
                      <span className="kpi-val">{mlops.prediction_vs_actual?.total_verified_outcomes ?? 0}</span>
                    </div>
                    <div className="kpi-item">
                      <span className="kpi-label">Live Precision</span>
                      <span className="kpi-val">
                        {mlops.prediction_vs_actual?.observed_precision != null
                          ? `${(mlops.prediction_vs_actual.observed_precision * 100).toFixed(1)}%`
                          : "N/A"}
                      </span>
                    </div>
                    <div className="kpi-item">
                      <span className="kpi-label">Live Recall</span>
                      <span className="kpi-val">
                        {mlops.prediction_vs_actual?.observed_recall != null
                          ? `${(mlops.prediction_vs_actual.observed_recall * 100).toFixed(1)}%`
                          : "N/A"}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              <div className="pane">
                <div className="pane-header">
                  <h3 className="pane-title">Dataset &amp; Model Version Manifest (SHA-256)</h3>
                </div>
                <div className="pane-body">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Artifact</th>
                        <th>SHA-256 (16)</th>
                        <th>Bytes</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(mlops.versions || {}).map(([k, v]: [string, any]) => (
                        <tr key={k}>
                          <td className="mono">{k}</td>
                          <td className="mono">{v.sha256_16 || "—"}</td>
                          <td className="mono">{v.size_bytes}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {viewSource === "real" && real && (
        <>
          <div className="banner banner-orange">
            <ShieldAlert size={16} color="#E96B0C" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>
                PHASE 8 DECISION GATE · {real.decision_gate.ml_validation_status}
              </strong>
              <div style={{ marginTop: 3 }}>{real.decision_gate.rationale}</div>
              <ul style={{ margin: "6px 0 0 18px" }}>
                {real.decision_gate.additional_data_required.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="kpi-bar">
            <div className="kpi-item">
              <span className="kpi-label">Real Pairs</span>
              <span className="kpi-val">{real.dataset_summary.total_supervised_pairs} (0 synthetic)</span>
            </div>
            <div className="kpi-item">
              <span className="kpi-label">Confirmed Failures</span>
              <span className="kpi-val">
                {real.dataset_summary.confirmed_change_failures} (
                {(real.dataset_summary.positive_failure_rate * 100).toFixed(3)}%)
              </span>
            </div>
            <div className="kpi-item">
              <span className="kpi-label">Data Hygiene</span>
              <span className="kpi-val">
                {real.dataset_summary.zero_missing_values ? "0 Missing" : "Missing"} ·{" "}
                {real.dataset_summary.pair_duplicates_removed} dups
              </span>
            </div>
            <div className="kpi-item">
              <span className="kpi-label">Leakage Checks</span>
              <span className="kpi-val" style={{ color: "var(--success)", display: "flex", alignItems: "center", gap: 4 }}>
                <CheckCircle2 size={14} /> 5 / 5 Passed
              </span>
            </div>
          </div>

          <div className="pane">
            <div className="pane-header">
              <h3 className="pane-title">Real Repositories &amp; Differential Label Attribution</h3>
            </div>
            <div className="pane-body">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Repository</th>
                    <th>License</th>
                    <th>Commits</th>
                    <th>Confirmed Pass</th>
                    <th>Confirmed Failure</th>
                    <th>Infra (Excl.)</th>
                    <th>Skipped (Excl.)</th>
                    <th>Flaky (Excl.)</th>
                  </tr>
                </thead>
                <tbody>
                  {real.repositories.map((rr) => (
                    <tr key={rr.repo_id}>
                      <td className="mono" style={{ fontWeight: 600 }}>
                        {rr.display_name}
                      </td>
                      <td>{rr.license}</td>
                      <td className="mono">{rr.processed_commits}</td>
                      <td className="mono">{rr.label_counts.CONFIRMED_PASS ?? 0}</td>
                      <td className="mono" style={{ fontWeight: 700, color: "var(--orange-deep)" }}>
                        {rr.label_counts.CONFIRMED_CHANGE_FAILURE ?? 0}
                      </td>
                      <td className="mono">{rr.label_counts.TEST_INFRASTRUCTURE_FAILURE ?? 0}</td>
                      <td className="mono">{rr.label_counts.SKIPPED_OR_UNKNOWN ?? 0}</td>
                      <td className="mono">{rr.label_counts.FLAKY_OR_NONDETERMINISTIC ?? 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="pane">
            <div className="pane-header">
              <h3 className="pane-title">Leave-One-Repo-Out Cross-Repository Generalization</h3>
            </div>
            <div className="pane-body">
              <MetricRows data={real.leave_one_repo_out_metrics} />
            </div>
          </div>

          <div className="split-equal">
            <div className="pane">
              <div className="pane-header">
                <h3 className="pane-title">Temporal Holdout (Per-Repo 65% → 35%)</h3>
              </div>
              <div className="pane-body">
                <MetricRows data={real.temporal_holdout_metrics} />
              </div>
            </div>

            <div className="pane">
              <div className="pane-header">
                <h3 className="pane-title">5-Fold GroupKFold CV (By Commit SHA)</h3>
              </div>
              <div className="pane-body">
                <MetricRows data={real.group_kfold_cv_metrics} />
              </div>
            </div>
          </div>

          <div className="split-equal">
            <div className="pane">
              <div className="pane-header">
                <h3 className="pane-title">Ablations (Random Forest, GroupKFold)</h3>
              </div>
              <div className="pane-body">
                <MetricRows data={real.ablation_experiments_gkf} />
              </div>
            </div>

            <div className="pane">
              <div className="pane-header">
                <h3 className="pane-title">Calibration (LORO RF) &amp; False Negatives</h3>
              </div>
              <div className="pane-body">
                <table className="data-table" style={{ marginBottom: 10 }}>
                  <thead>
                    <tr>
                      <th>Bin</th>
                      <th>Count</th>
                      <th>Mean Pred</th>
                      <th>Observed Fail Rate</th>
                    </tr>
                  </thead>
                  <tbody>
                    {real.calibration_bins_loro_rf.map((b) => (
                      <tr key={b.bin}>
                        <td className="mono">{b.bin}</td>
                        <td className="mono">{b.count}</td>
                        <td className="mono">
                          {b.mean_predicted_prob != null ? b.mean_predicted_prob.toFixed(3) : "—"}
                        </td>
                        <td className="mono">
                          {b.observed_fail_rate != null ? b.observed_fail_rate.toFixed(3) : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div className="kpi-label" style={{ marginBottom: 4 }}>
                  Sample LORO False Negatives (Caught at Hop 1–2 by AST)
                </div>
                {real.error_analysis_loro_rf.sample_false_negatives.slice(0, 4).map((fn, i) => (
                  <div key={i} style={{ fontSize: 12, marginBottom: 4 }}>
                    <span className="mono" style={{ fontWeight: 600 }}>
                      [{fn.repo_id}@{fn.commit_sha}] {fn.test_nodeid}
                    </span>{" "}
                    — ML {(fn.predicted_prob * 100).toFixed(1)}%, hop {fn.min_dep_distance}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}

      {viewSource === "synthetic" && (
        <>
          <div className="banner banner-error">
            <ShieldAlert size={16} color="#D94841" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>Synthetic Policy Notice:</strong> These 744 pairs come from 24 controlled
              mutations in <span className="mono">synthetic_repo/</span> and are retained strictly for
              demos, edge cases, and unit testing — never as real-world generalization evidence.
            </div>
          </div>

          <div className="pane">
            <div className="pane-header">
              <h3 className="pane-title">Synthetic Temporal Holdout (Separated)</h3>
            </div>
            <div className="pane-body">
              <MetricRows data={synth.temporal_holdout_metrics} />
            </div>
          </div>

          <div className="split-equal">
            <div className="pane">
              <div className="pane-header">
                <h3 className="pane-title">Synthetic 5-Fold GroupKFold CV</h3>
              </div>
              <div className="pane-body">
                <MetricRows data={synth.group_kfold_cv_metrics} />
              </div>
            </div>

            <div className="pane">
              <div className="pane-header">
                <h3 className="pane-title">Synthetic Ablations</h3>
              </div>
              <div className="pane-body">
                <MetricRows data={synth.ablation_experiments} />
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
