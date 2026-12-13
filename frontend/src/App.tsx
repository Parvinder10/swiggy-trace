import React, { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Download,
  FileCheck2,
  FlaskConical,
  FolderGit2,
  GitBranch,
  GitCommitHorizontal,
  LayoutDashboard,
  Network,
  Play,
} from "lucide-react";
import {
  analyzeChange,
  approveRemediation,
  approveRun,
  fetchHistoricalEda,
  fetchMlReport,
  fetchMlopsOverview,
  fetchRepoCommits,
  fetchRepos,
  fetchRuns,
  fetchScenarios,
  isStaticDemoMode,
} from "./api";
import { DependencyGraphView } from "./components/DependencyGraphView";
import { DiffViewer } from "./components/DiffViewer";
import { ExecutionAuditView } from "./components/ExecutionAuditView";
import { MlEvaluationView } from "./components/MlEvaluationView";
import { RepositoriesView } from "./components/RepositoriesView";
import { StateMachineRail } from "./components/StateMachineRail";
import { TestRiskWorkbench } from "./components/TestRiskWorkbench";
import type {
  AnalysisRun,
  CombinedMlReport,
  CommitItem,
  RepoItem,
  ScenarioItem,
} from "./types";

type NavSection =
  | "overview"
  | "repositories"
  | "changes"
  | "impact"
  | "tests"
  | "experiments"
  | "reports";

type ModelChoice = "random_forest" | "logistic_regression" | "hist_gradient_boosting";

export const App: React.FC = () => {
  const [repos, setRepos] = useState<RepoItem[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState<string>("real-pluggy");
  const [commits, setCommits] = useState<CommitItem[]>([]);
  const [selectedCommitSha, setSelectedCommitSha] = useState<string>("");

  const [scenarios, setScenarios] = useState<ScenarioItem[]>([]);
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>("");
  const [useCustomDiff, setUseCustomDiff] = useState(false);
  const [customDiff, setCustomDiff] = useState("");
  const [modelName, setModelName] = useState<ModelChoice>("random_forest");

  const [runs, setRuns] = useState<AnalysisRun[]>([]);
  const [activeRun, setActiveRun] = useState<AnalysisRun | null>(null);
  const [mlReport, setMlReport] = useState<CombinedMlReport | null>(null);
  const [edaReport, setEdaReport] = useState<Record<string, any> | null>(null);
  const [mlopsReport, setMlopsReport] = useState<Record<string, any> | null>(null);

  const [section, setSection] = useState<NavSection>("overview");
  const [selectedTestNodeid, setSelectedTestNodeid] = useState<string | null>(null);
  const [approvedSet, setApprovedSet] = useState<Set<string>>(new Set());
  const [reviewer, setReviewer] = useState("staff-engineer");
  const [approvalNotes, setApprovalNotes] = useState("Verified AST path & citations.");

  const [loading, setLoading] = useState(false);
  const [submittingApproval, setSubmittingApproval] = useState(false);
  const [submittingRemediation, setSubmittingRemediation] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const syncSelectionFromRun = (run: AnalysisRun) => {
    setActiveRun(run);
    setSelectedTestNodeid(run.predictions[0]?.test_nodeid ?? null);
    const rec = run.predictions.filter((p) => p.recommended_for_run).map((p) => p.test_nodeid);
    setApprovedSet(new Set(rec));
  };

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [repoList, scList, existingRuns, report, eda, mlops] = await Promise.all([
          fetchRepos(),
          fetchScenarios(),
          fetchRuns(),
          fetchMlReport(),
          fetchHistoricalEda(),
          fetchMlopsOverview(),
        ]);
        if (cancelled) return;
        setRepos(repoList);
        const defaultRepo =
          repoList.find((r) => r.dataset_source === "real_oss")?.repo_id ||
          repoList[0]?.repo_id ||
          "synthetic-swiggy-demo";
        setSelectedRepoId(defaultRepo);

        if (defaultRepo !== "synthetic-swiggy-demo") {
          const cList = await fetchRepoCommits(defaultRepo, 35);
          if (!cancelled) {
            setCommits(cList);
            const preferred = cList.find((c) => c.short_sha === "f75132c") || cList[0];
            if (preferred) setSelectedCommitSha(preferred.sha);
          }
        }

        setScenarios(scList);
        if (scList.length > 0) {
          setSelectedScenarioId(scList[0].scenario_id);
          setCustomDiff(scList[0].raw_diff);
        }
        setRuns(existingRuns);
        setMlReport(report);
        setEdaReport(eda);
        setMlopsReport(mlops);
        if (existingRuns.length > 0) {
          syncSelectionFromRun(existingRuns[0]);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(err instanceof Error ? err.message : String(err));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const handleRepoChange = async (repoId: string) => {
    setSelectedRepoId(repoId);
    setUseCustomDiff(false);
    setErrorMsg(null);
    if (repoId !== "synthetic-swiggy-demo") {
      try {
        const cList = await fetchRepoCommits(repoId, 35);
        setCommits(cList);
        const preferred = cList.find((c) => c.short_sha === "f75132c") || cList[0];
        setSelectedCommitSha(preferred?.sha || "");
      } catch (err) {
        setErrorMsg(err instanceof Error ? err.message : String(err));
      }
    }
  };

  const handleScenarioChange = (sid: string) => {
    setSelectedScenarioId(sid);
    const sc = scenarios.find((s) => s.scenario_id === sid);
    if (sc) setCustomDiff(sc.raw_diff);
  };

  const handleRunAnalysis = async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const payload = useCustomDiff
        ? {
            repo_id: selectedRepoId,
            raw_diff: customDiff,
            title: `Custom Diff (${selectedRepoId})`,
            model_name: modelName,
          }
        : selectedRepoId === "synthetic-swiggy-demo"
        ? {
            repo_id: selectedRepoId,
            scenario_id: selectedScenarioId,
            model_name: modelName,
          }
        : {
            repo_id: selectedRepoId,
            commit_sha: selectedCommitSha,
            model_name: modelName,
          };

      const run = await analyzeChange(payload);
      syncSelectionFromRun(run);
      setRuns((prev) => [run, ...prev.filter((r) => r.run_id !== run.run_id)]);
      if (section === "repositories" || section === "experiments" || section === "reports") {
        setSection("impact");
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  const handleToggleApproveTest = (nodeid: string) => {
    setApprovedSet((prev) => {
      const next = new Set(prev);
      if (next.has(nodeid)) next.delete(nodeid);
      else next.add(nodeid);
      return next;
    });
  };

  const handleBulkSelect = (mode: "recommended" | "high" | "all" | "clear") => {
    if (!activeRun) return;
    if (mode === "clear") return setApprovedSet(new Set());
    if (mode === "all") return setApprovedSet(new Set(activeRun.predictions.map((p) => p.test_nodeid)));
    if (mode === "high") {
      return setApprovedSet(
        new Set(activeRun.predictions.filter((p) => p.risk_tier === "HIGH").map((p) => p.test_nodeid))
      );
    }
    return setApprovedSet(
      new Set(activeRun.predictions.filter((p) => p.recommended_for_run).map((p) => p.test_nodeid))
    );
  };

  const handleDecision = async (decision: "APPROVE" | "REJECT") => {
    if (!activeRun) return;
    setSubmittingApproval(true);
    setErrorMsg(null);
    try {
      const updated = await approveRun(activeRun.run_id, {
        approved_tests: decision === "APPROVE" ? Array.from(approvedSet) : [],
        reviewer: reviewer.trim() || "staff-engineer",
        decision,
        notes: approvalNotes.trim(),
      });
      setActiveRun(updated);
      setRuns((prev) => prev.map((r) => (r.run_id === updated.run_id ? updated : r)));
      setSection("reports");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmittingApproval(false);
    }
  };

  const handleRemediationDecision = async (decision: "APPROVE" | "REJECT") => {
    if (!activeRun) return;
    setSubmittingRemediation(true);
    setErrorMsg(null);
    try {
      const updated = await approveRemediation(activeRun.run_id, {
        decision,
        reviewer: reviewer.trim() || "staff-engineer",
        notes: approvalNotes.trim(),
      });
      setActiveRun(updated);
      setRuns((prev) => prev.map((r) => (r.run_id === updated.run_id ? updated : r)));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmittingRemediation(false);
    }
  };

  const renderGraphAndDiff = (run: AnalysisRun) => (
    <div className="split-pane">
      <DependencyGraphView
        graph={run.dependency_graph}
        onSelectTestNode={(testName) => {
          const found = run.predictions.find((p) => p.test_name === testName);
          if (found) {
            setSelectedTestNodeid(found.test_nodeid);
            setSection("tests");
          }
        }}
      />
      <DiffViewer
        rawDiff={run.raw_diff}
        fileChanges={run.file_changes}
        securityScan={run.security_scan}
      />
    </div>
  );

  const handleExportRun = () => {
    if (!activeRun) return;
    const blob = new Blob([JSON.stringify(activeRun, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${activeRun.run_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const isSelectedSynthetic = selectedRepoId === "synthetic-swiggy-demo";
  const highCount = activeRun?.predictions.filter((p) => p.risk_tier === "HIGH").length ?? 0;
  const medCount = activeRun?.predictions.filter((p) => p.risk_tier === "MEDIUM").length ?? 0;
  const flaggedCount = highCount + medCount;

  const navGroups: {
    heading: string;
    items: { id: NavSection; label: string; hint: string; icon: React.ReactNode; badge?: number }[];
  }[] = [
    {
      heading: "Start",
      items: [
        {
          id: "overview",
          label: "Overview",
          hint: "Executive release summary & impact overview",
          icon: <LayoutDashboard size={16} />,
        },
      ],
    },
    {
      heading: "Explore",
      items: [
        {
          id: "repositories",
          label: "Repositories",
          hint: "Browse connected real OSS & demo codebases",
          icon: <FolderGit2 size={16} />,
        },
        {
          id: "changes",
          label: "Changes",
          hint: "Inspect modified lines & affected symbols",
          icon: <GitCommitHorizontal size={16} />,
        },
        {
          id: "impact",
          label: "Impact",
          hint: "Visual trace from edited code to downstream tests",
          icon: <Network size={16} />,
        },
      ],
    },
    {
      heading: "Verify",
      items: [
        {
          id: "tests",
          label: "Tests",
          hint: "Prioritised test risks, code evidence & sign-off",
          icon: <FlaskConical size={16} />,
          badge: flaggedCount > 0 ? flaggedCount : undefined,
        },
        {
          id: "experiments",
          label: "Experiments",
          hint: "Real vs. synthetic ML benchmarks & safety gate",
          icon: <BarChart3 size={16} />,
        },
        {
          id: "reports",
          label: "Reports",
          hint: "Sandbox pytest outcomes & review audit log",
          icon: <FileCheck2 size={16} />,
        },
      ],
    },
  ];

  const sectionMeta: Record<NavSection, { title: string; subtitle: string }> = {
    overview: {
      title: "Overview",
      subtitle: "Summary of what changed, what might break, and release readiness",
    },
    repositories: {
      title: "Repositories",
      subtitle: "Browse connected open-source and synthetic demonstration codebases",
    },
    changes: {
      title: "Changes",
      subtitle: "Inspect exact modified lines, symbols, and security scan checks",
    },
    impact: {
      title: "Impact",
      subtitle: "Visual dependency trace from changed code to downstream tests",
    },
    tests: {
      title: "Tests",
      subtitle: "Prioritised regression tests, retrieved evidence, and human approval",
    },
    experiments: {
      title: "Experiments",
      subtitle: "Real open-source vs. synthetic benchmark results and Phase 8 gate",
    },
    reports: {
      title: "Reports",
      subtitle: "Isolated sandbox test results and tamper-evident review audit trail",
    },
  };

  return (
    <div className="shell-root">
      {/* Compact Left Navigation Rail */}
      <aside className="sidebar">
        <div>
          <div className="sidebar-brand">
            <div className="brand-badge">
              <GitBranch size={17} strokeWidth={2.4} />
            </div>
            <div className="brand-text-wrap">
              <div className="brand-name">SWIGGY TRACE</div>
              <div className="brand-sub">Change Intelligence</div>
            </div>
          </div>

          <nav className="nav-list" aria-label="Primary Navigation">
            {navGroups.map((grp) => (
              <div key={grp.heading}>
                <div className="nav-group-label">{grp.heading}</div>
                {grp.items.map((item) => (
                  <button
                    key={item.id}
                    title={item.hint}
                    className={`nav-item ${section === item.id ? "active" : ""}`}
                    onClick={() => setSection(item.id)}
                  >
                    <span className="nav-item-left">
                      {item.icon}
                      <span className="nav-label">{item.label}</span>
                    </span>
                    {item.badge != null && <span className="nav-count">{item.badge}</span>}
                  </button>
                ))}
              </div>
            ))}
          </nav>
        </div>

        <div className="sidebar-footer">
          <div className="mono" style={{ fontWeight: 600, color: "var(--charcoal)" }}>
            CORE: AST GRAPH
          </div>
          <div style={{ marginTop: 2 }}>ML: Experimental</div>
          <div style={{ marginTop: 2 }}>No Swiggy internal data</div>
        </div>
      </aside>

      {/* Main Workspace Column */}
      <div className="main-column">
        {/* Workspace Header */}
        <header className="workspace-header">
          <div className="header-title-group">
            <div>
              <h1 className="page-title">{sectionMeta[section].title}</h1>
              <p className="page-subtitle">{sectionMeta[section].subtitle}</p>
            </div>
            {activeRun && (
              <span
                className={`chip ${
                  activeRun.dataset_source === "real_oss" ? "chip-success" : "chip-orange"
                }`}
              >
                {activeRun.dataset_source === "real_oss" ? "REAL OSS" : "SYNTHETIC DEMO"} ·{" "}
                {activeRun.license_name}
              </span>
            )}
            <span className="chip chip-orange">
              {activeRun?.primary_scoring_basis === "deterministic_core"
                ? "Deterministic Core · ML Exp."
                : activeRun
                ? "Synthetic Demo ML"
                : "Ready"}
            </span>
          </div>

          <div className="toolbar-group">
            {runs.length > 0 && (
              <select
                aria-label="Run history"
                className="input-select"
                value={activeRun?.run_id || ""}
                onChange={(e) => {
                  const found = runs.find((r) => r.run_id === e.target.value);
                  if (found) syncSelectionFromRun(found);
                }}
              >
                {runs.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id} · {r.repo_id} · {r.current_stage}
                  </option>
                ))}
              </select>
            )}
            <button
              className="btn btn-icon"
              title="Export active run JSON"
              disabled={!activeRun}
              onClick={handleExportRun}
            >
              <Download size={15} />
            </button>
          </div>
        </header>

        {/* Central Repo, Commit/Change & Action Toolbar */}
        <section className="toolbar">
          <div className="toolbar-group">
            <span className="field-label">Repo</span>
            <select
              aria-label="Repository"
              className="input-select"
              value={selectedRepoId}
              onChange={(e) => handleRepoChange(e.target.value)}
            >
              {repos.map((r) => (
                <option key={r.repo_id} value={r.repo_id}>
                  {r.display_name} [{r.license_name}]
                </option>
              ))}
            </select>

            <span className="field-label">{isSelectedSynthetic ? "Scenario" : "Commit"}</span>
            {!isSelectedSynthetic ? (
              <select
                aria-label="Git commit"
                className="input-select"
                value={selectedCommitSha}
                disabled={useCustomDiff}
                onChange={(e) => setSelectedCommitSha(e.target.value)}
                style={{ minWidth: 280, maxWidth: 390 }}
              >
                {commits.map((c) => (
                  <option key={c.sha} value={c.sha}>
                    {c.short_sha} · {c.subject.slice(0, 52)}
                  </option>
                ))}
              </select>
            ) : (
              <select
                aria-label="Synthetic scenario"
                className="input-select"
                value={selectedScenarioId}
                disabled={useCustomDiff}
                onChange={(e) => handleScenarioChange(e.target.value)}
                style={{ minWidth: 280 }}
              >
                {scenarios.map((sc) => (
                  <option key={sc.scenario_id} value={sc.scenario_id}>
                    [{sc.service}] {sc.title}
                  </option>
                ))}
              </select>
            )}

            <label style={{ fontSize: 12, display: "flex", alignItems: "center", gap: 5, cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={useCustomDiff}
                onChange={(e) => setUseCustomDiff(e.target.checked)}
              />
              Custom diff
            </label>
          </div>

          <div className="toolbar-group">
            <select
              aria-label="Experimental ML model"
              className="input-select"
              value={modelName}
              onChange={(e) => setModelName(e.target.value as ModelChoice)}
            >
              <option value="random_forest">RF (Exp.)</option>
              <option value="logistic_regression">LR (Exp.)</option>
              <option value="hist_gradient_boosting">HGB (Exp.)</option>
            </select>

            <button
              className="btn btn-primary"
              disabled={loading || (!selectedCommitSha && !selectedScenarioId && !customDiff.trim())}
              onClick={handleRunAnalysis}
            >
              <Play size={13} />
              {loading ? "Tracing…" : "Analyse"}
            </button>
          </div>
        </section>

        {useCustomDiff && (
          <div style={{ padding: "12px 24px", background: "var(--white)", borderBottom: "1px solid var(--border)" }}>
            <div className="kpi-label" style={{ marginBottom: 6 }}>
              Unified Diff ({selectedRepoId})
            </div>
            <textarea
              className="code-block"
              style={{ width: "100%", minHeight: 140, resize: "vertical" }}
              value={customDiff}
              onChange={(e) => setCustomDiff(e.target.value)}
            />
          </div>
        )}

        {/* 9-Stage Agent Pipeline Strip */}
        <StateMachineRail run={activeRun} />

        {/* Main Workspace Body */}
        <main className="workspace-body">
          {isStaticDemoMode() && (
            <div className="banner banner-orange">
              <strong>Static Vercel Preview:</strong> Displaying pre-captured real OSS &amp; synthetic runs. Run the local FastAPI backend for live custom-diff tracing,{" "}
              <code>pytest-cov</code> coverage fusion, and sandbox test execution.
            </div>
          )}
          {errorMsg && <div className="banner banner-error">{errorMsg}</div>}
          {activeRun?.error_message && (
            <div className="banner banner-error">{activeRun.error_message}</div>
          )}

          {section === "repositories" && (
            <RepositoriesView
              repos={repos}
              selectedRepoId={selectedRepoId}
              onSelectRepo={handleRepoChange}
            />
          )}

          {section === "experiments" && (
            <MlEvaluationView report={mlReport} eda={edaReport} mlops={mlopsReport} />
          )}

          {!activeRun &&
            section !== "repositories" &&
            section !== "experiments" && (
              <div className="pane">
                <div className="pane-header">
                  <h2 className="pane-title">
                    <Activity size={15} color="#FC8019" />
                    Workspace Ready
                  </h2>
                </div>
                <div className="pane-body">
                  Select a repository and commit above, then click <strong>Analyse</strong> to trace
                  AST dependencies, inspect evidence, and approve bounded test execution.
                </div>
              </div>
            )}

          {activeRun && section === "overview" && (
            <>
              <div className="kpi-bar">
                <div className="kpi-item">
                  <span className="kpi-label">Repository</span>
                  <span className="kpi-val">{activeRun.repo_id}</span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Commit / Scenario</span>
                  <span className="kpi-val">
                    {activeRun.commit_sha
                      ? activeRun.commit_sha.slice(0, 8)
                      : activeRun.scenario_id || "custom"}
                  </span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Flagged Tests</span>
                  <span className="kpi-val" style={{ color: highCount > 0 ? "var(--error)" : "var(--charcoal)" }}>
                    {highCount} HIGH · {medCount} MED
                  </span>
                </div>
                <div className="kpi-item">
                  <span className="kpi-label">Release Check</span>
                  <span className="kpi-val" style={{ color: activeRun.execution_report?.failed_count ? "var(--error)" : flaggedCount > 0 ? "var(--orange-deep)" : "var(--success)" }}>
                    {activeRun.execution_report
                      ? activeRun.execution_report.failed_count > 0
                        ? `Hold · ${activeRun.execution_report.failed_count} regression(s) found`
                        : `Passed · ${activeRun.execution_report.passed_count} test(s) green`
                      : flaggedCount > 0
                      ? `Review ${flaggedCount} test(s) before release`
                      : "Low risk · No linked tests flagged"}
                  </span>
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <button className="btn btn-outline-orange" onClick={() => setSection("impact")}>
                    Trace
                  </button>
                  <button className="btn btn-primary" onClick={() => setSection("tests")}>
                    Review ({flaggedCount})
                  </button>
                </div>
              </div>

              {renderGraphAndDiff(activeRun)}
            </>
          )}

          {activeRun && section === "changes" && (
            <DiffViewer
              rawDiff={activeRun.raw_diff}
              fileChanges={activeRun.file_changes}
              securityScan={activeRun.security_scan}
            />
          )}

          {activeRun && section === "impact" && renderGraphAndDiff(activeRun)}

          {activeRun && section === "tests" && (
            <TestRiskWorkbench
              run={activeRun}
              selectedTestNodeid={selectedTestNodeid}
              onSelectTest={setSelectedTestNodeid}
              approvedSet={approvedSet}
              onToggleApproveTest={handleToggleApproveTest}
              onBulkSelect={handleBulkSelect}
              reviewer={reviewer}
              onReviewerChange={setReviewer}
              notes={approvalNotes}
              onNotesChange={setApprovalNotes}
              onApproveExecute={() => handleDecision("APPROVE")}
              onReject={() => handleDecision("REJECT")}
              submittingApproval={submittingApproval}
            />
          )}

          {activeRun && section === "reports" && (
            <ExecutionAuditView
              run={activeRun}
              onExportRun={handleExportRun}
              onApproveRemediation={handleRemediationDecision}
              submittingRemediation={submittingRemediation}
            />
          )}
        </main>
      </div>
    </div>
  );
};

export default App;
