import type {
  AnalysisRun,
  CombinedMlReport,
  CommitItem,
  RepoItem,
  ScenarioItem,
} from "./types";

const BASE = "";

interface StaticSnapshot {
  repositories: RepoItem[];
  commitsByRepo: Record<string, CommitItem[]>;
  scenarios: ScenarioItem[];
  runs: AnalysisRun[];
  mlReport: CombinedMlReport;
  repoTrees: Record<string, string[]>;
  repoFiles: Record<string, Record<string, string>>;
  historicalEda?: Record<string, unknown>;
  mlopsOverview?: Record<string, unknown>;
}

let cachedSnapshot: StaticSnapshot | null = null;
let staticMode = false;

export function isStaticDemoMode(): boolean {
  return staticMode;
}

async function loadSnapshot(): Promise<StaticSnapshot> {
  if (cachedSnapshot) return cachedSnapshot;
  const res = await fetch("/demo-snapshot.json");
  if (!res.ok) throw new Error("Backend API unavailable and static demo snapshot not found.");
  cachedSnapshot = (await res.json()) as StaticSnapshot;
  staticMode = true;
  return cachedSnapshot;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  const ctype = res.headers.get("content-type") || "";
  if (!res.ok) {
    const body = await res.text();
    let msg = body;
    try {
      const parsed = JSON.parse(body);
      msg = parsed.detail || body;
    } catch {
      // keep raw text
    }
    throw new Error(msg || `HTTP ${res.status}`);
  }
  if (!ctype.includes("application/json")) {
    throw new Error("Non-JSON response from origin");
  }
  return res.json() as Promise<T>;
}

export async function fetchRepos(): Promise<RepoItem[]> {
  try {
    const data = await requestJson<{ repositories: RepoItem[] }>("/api/repos");
    return data.repositories;
  } catch {
    const snap = await loadSnapshot();
    return snap.repositories;
  }
}

export async function fetchRepoCommits(repoId: string, limit = 35): Promise<CommitItem[]> {
  try {
    const data = await requestJson<{ commits: CommitItem[] }>(
      `/api/repos/${encodeURIComponent(repoId)}/commits?limit=${limit}`
    );
    return data.commits;
  } catch {
    const snap = await loadSnapshot();
    return (snap.commitsByRepo[repoId] || []).slice(0, limit);
  }
}

export async function fetchScenarios(): Promise<ScenarioItem[]> {
  try {
    const data = await requestJson<{ scenarios: ScenarioItem[] }>("/api/scenarios");
    return data.scenarios;
  } catch {
    const snap = await loadSnapshot();
    return snap.scenarios;
  }
}

export async function fetchRuns(): Promise<AnalysisRun[]> {
  try {
    return await requestJson<AnalysisRun[]>("/api/runs");
  } catch {
    const snap = await loadSnapshot();
    return snap.runs;
  }
}

export async function analyzeChange(payload: {
  repo_id: string;
  commit_sha?: string;
  scenario_id?: string;
  raw_diff?: string;
  title?: string;
  model_name: "logistic_regression" | "random_forest" | "hist_gradient_boosting";
}): Promise<AnalysisRun> {
  try {
    return await requestJson<AnalysisRun>("/api/runs/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  } catch (err) {
    if (!staticMode) throw err;
    const snap = await loadSnapshot();
    const match =
      snap.runs.find(
        (r) =>
          r.repo_id === payload.repo_id &&
          ((payload.commit_sha && r.commit_sha === payload.commit_sha) ||
            (payload.scenario_id && r.scenario_id === payload.scenario_id))
      ) || snap.runs.find((r) => r.repo_id === payload.repo_id);
    if (match) return match;
    throw new Error(
      "Live Python AST & sandbox analysis requires the FastAPI backend; static Vercel preview displays pre-captured runs."
    );
  }
}

export async function approveRun(
  runId: string,
  payload: {
    approved_tests: string[];
    reviewer: string;
    decision: "APPROVE" | "REJECT";
    notes: string;
  }
): Promise<AnalysisRun> {
  try {
    return await requestJson<AnalysisRun>(`/api/runs/${runId}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  } catch (err) {
    if (!staticMode) throw err;
    throw new Error(
      "Sandboxed pytest execution requires the local FastAPI backend; static Vercel preview is read-only."
    );
  }
}

export async function approveRemediation(
  runId: string,
  payload: {
    decision: "APPROVE" | "REJECT";
    reviewer: string;
    notes: string;
  }
): Promise<AnalysisRun> {
  if (staticMode) {
    throw new Error(
      "Remediation sandbox verification requires the local FastAPI backend; static Vercel preview is read-only."
    );
  }
  return requestJson<AnalysisRun>(`/api/runs/${runId}/remediation/approve`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchMlReport(): Promise<CombinedMlReport> {
  try {
    return await requestJson<CombinedMlReport>("/api/ml/report");
  } catch {
    const snap = await loadSnapshot();
    return snap.mlReport;
  }
}

export async function fetchHistoricalEda(): Promise<Record<string, any> | null> {
  try {
    return await requestJson<Record<string, any>>("/api/analytics/eda");
  } catch {
    const snap = await loadSnapshot();
    return (snap.historicalEda as Record<string, any>) ?? null;
  }
}

export async function fetchMlopsOverview(): Promise<Record<string, any> | null> {
  try {
    return await requestJson<Record<string, any>>("/api/mlops/overview");
  } catch {
    const snap = await loadSnapshot();
    return (snap.mlopsOverview as Record<string, any>) ?? null;
  }
}

export async function fetchRepoTree(
  repoId: string
): Promise<{ repo_id: string; dataset_source: string; files: string[] }> {
  try {
    return await requestJson(`/api/repo/tree?repo_id=${encodeURIComponent(repoId)}`);
  } catch {
    const snap = await loadSnapshot();
    const repo = snap.repositories.find((r) => r.repo_id === repoId);
    return {
      repo_id: repoId,
      dataset_source: repo?.dataset_source || "real_oss",
      files: snap.repoTrees[repoId] || [],
    };
  }
}

export async function fetchRepoFile(
  repoId: string,
  path: string
): Promise<{ repo_id: string; path: string; content: string; secrets_redacted: number }> {
  try {
    return await requestJson(
      `/api/repo/file?repo_id=${encodeURIComponent(repoId)}&path=${encodeURIComponent(path)}`
    );
  } catch {
    const snap = await loadSnapshot();
    return {
      repo_id: repoId,
      path,
      content: snap.repoFiles[repoId]?.[path] || "[Preview unavailable in static snapshot]",
      secrets_redacted: 0,
    };
  }
}
