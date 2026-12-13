# SWIGGY TRACE

**Understand the impact before shipping a code change.**

SWIGGY TRACE is an evidence-grounded code-change impact analysis and regression-test intelligence workbench for Python repositories. Given a Git commit or unified diff, it parses Python ASTs, maps changed symbols to downstream callers and tests, retrieves verbatim line-cited evidence, ranks test risk via deterministic dependency analysis alongside experimental ML models, enforces a human approval gate, and executes bounded `pytest` suites inside an isolated sandbox.

> **Attribution & Synthetic Data Notice:** SWIGGY TRACE has no affiliation with, access to, or integration with Swiggy internal repositories, telemetry, or production systems. Real-world validation uses locally cloned public open-source repositories (`pytest-dev/pluggy`, `pallets/itsdangerous`, `pallets/click`). The 6-service food-delivery codebase in `synthetic_repo/` is a synthetic demonstration repository.

---

## Capability Status

| Capability | Status |
| --- | --- |
| Multi-repository Git diff & commit ingestion (`pluggy`, `itsdangerous`, `click`, `synthetic_repo`) | **Implemented and tested** |
| Python AST symbol, import, call & constant extraction | **Implemented and tested** |
| Traceable dependency graph & BFS shortest-path blast radius | **Implemented and tested** |
| Line-cited verbatim evidence retrieval (`file:Lstart-Lend`) | **Implemented and tested** |
| 9-stage agent state machine (`INSPECT` → `REPORT`) with human approval gate | **Implemented and tested** |
| Sandboxed, allowlisted, time-bounded `pytest` runner | **Implemented and tested** |
| Security controls (secret redaction, prompt-injection detection, path/nodeid allowlisting) | **Implemented and tested** |
| Real OSS differential label extraction & benchmark (`12,588` pairs, `77` commits) | **Implemented and tested** |
| Dynamic runtime coverage tracing (`pytest-cov --cov-context=test`) & static+runtime fusion | **Implemented and tested** |
| Uncovered changed behaviour detection & syntax-validated regression test proposals | **Implemented and tested** |
| Provider-independent AI agent (Ollama, OpenAI-compatible, Deterministic fallback) & reviewed remediation | **Implemented and tested** (Ollama/OpenAI optional; deterministic fallback active offline) |
| SHAP per-prediction explainability (`TreeExplainer` / `LinearExplainer`), graph centrality & historical EDA | **Implemented and tested** |
| Lightweight MLOps (SHA-256 artifact versioning, prediction-vs-actual feedback, z-score drift monitoring) | **Implemented and tested** |
| Supervised ML regression predictor (`LogisticRegression`, `RandomForest`, `HistGradientBoosting`) | **Implemented but not fully validated (Experimental)** |
| Non-Python ASTs & OS-level Docker/gVisor container sandboxing | **Planned** |

---

## Architecture & Workflow

```text
Code Diff / Git Commit
  └─▶ 1. INSPECT  (diff validation, path checks, secret & injection scan)
        └─▶ 2. PARSE    (Python AST symbols, imports, calls, hunk mapping)
              └─▶ 3. TRACE    (dependency graph & BFS reachability distances)
                    └─▶ 4. RETRIEVE (verbatim line-cited source & test snippets)
                          └─▶ 5. SCORE    (19 pre-exec features + deterministic core + exp. ML)
                                └─▶ 6. EXPLAIN  (citation-backed drivers & uncertainty flags)
                                      └─▶ 7. APPROVE  (mandatory human review gate)
                                            └─▶ 8. EXECUTE  (isolated sandbox pytest)
                                                  └─▶ 9. REPORT   (outcomes & audit trail)
```

---

## Live Application Screenshots

### 1. Overview — Dependency Graph & Unified Diff (`real-pluggy` commit `f75132c`)
![SWIGGY TRACE Overview](screenshots/01-overview-graph-and-diff.png)

### 2. Tests — Affected Test Prioritisation, Evidence Panel & Human Approval Gate
![SWIGGY TRACE Tests and Evidence](screenshots/04-tests-and-evidence.png)

### 3. Reports — Isolated Sandbox `pytest` Execution & Audit Trail
![SWIGGY TRACE Sandbox Reports](screenshots/05-reports-and-audit.png)

### 4. Experiments — Real Open-Source vs. Synthetic Validation & Phase 8 Gate
![SWIGGY TRACE Experiments](screenshots/06-experiments-validation.png)

---

## ML Approach & Actual Measured Results

### Real Open-Source Benchmark (`data/real_dataset/real_benchmark.jsonl`)
- **Corpus:** `77` source-modifying commits across `pytest-dev/pluggy` (35, MIT), `pallets/itsdangerous` (30, BSD-3-Clause), and `pallets/click` (12, BSD-3-Clause) = **`12,588` supervised `(change, test)` pairs** (`24` confirmed change-attributed failures = **`0.191%`** positive rate, `0` missing values, `0` duplicate pairs, `0` synthetic records mixed).
- **Leave-One-Repo-Out Cross-Repository Results** ([real_evaluation_report.json](ml_artifacts/real_evaluation_report.json)):
  - `baseline_deterministic_dependency`: PR-AUC `0.0080`, Recall `0.4583` (`11/24` caught), Recall@10 `0.3167`, FN `13`
  - `baseline_changed_file_only`: PR-AUC `0.0044`, Recall `0.4167`, Recall@10 `0.3167`, FN `14`
  - `baseline_historical_behavior`: PR-AUC `0.0126`, Recall `0.0833`, Recall@5 `0.1667`, FN `22`
  - `ml_logistic_regression`: PR-AUC `0.0020`, Recall `0.0833`, FN `22`
  - `ml_random_forest`: PR-AUC `0.0015`, Recall `0.0000`, FN `24`
  - `ml_hist_gradient_boosting`: PR-AUC `0.0019`, Recall `0.0000`, FN `24`
- **Phase 8 Decision Gate (`EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE`):** With only `24` confirmed failures and supervised ML underperforming deterministic AST dependency ranking cross-repo, **deterministic AST analysis remains the primary triage core** and ML probabilities are explicitly marked **EXPERIMENTAL**.

### Separated Synthetic Benchmark (`ml_artifacts/evaluation_report.json`)
- **Corpus:** `24` synthetic mutations × `31` tests = `744` pairs (`21` failures = `2.82%`).
- **Temporal Holdout (Last 8 commits):** `random_forest` PR-AUC `0.5846`, `baseline_hybrid_rf_graph` PR-AUC `0.6885` vs. `baseline_changed_file_only` `0.0961`.
- Retained strictly for controlled demonstrations, edge cases, and tests—never as evidence of real-world generalization.

---

## Installation, Setup & Demo Instructions

### Prerequisites
- Python 3.11+ (verified on Python 3.14.10)
- Node.js 20+ & npm (verified on Node v20.20.2)
- Git 2.30+

### 1. Setup Environment & Build Frontend
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd frontend
npm install
npm run build
cd ..
```

### 2. Run Verified Test Suites
```powershell
# Platform unit, integration, security, ML, and API E2E tests (16 tests)
.\.venv\Scripts\python.exe -m pytest tests/

# Synthetic microservices demo repo tests (31 tests)
cd synthetic_repo
..\.venv\Scripts\python.exe -m pytest
cd ..
```

### 3. Launch Live Workspace
```powershell
$env:PYTHONPATH = "d:\reducate.ai\backend"
.\.venv\Scripts\python.exe -m uvicorn swiggy_trace.api:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000`.

### 4. GitHub & Static Preview Deployment (`Parvinder10`)
- Target GitHub repository: `https://github.com/Parvinder10/swiggy-trace`
- Target Vercel interface workspace: `https://vercel.com/Parvinder10`
- `vercel.json` and `frontend/public/demo-snapshot.json` allow deploying the read-only frontend UI directly to Vercel when no Python backend is hosted alongside it. (Remote creation/push and Vercel login require interactive account authentication on the target machine.)

---

## Documentation Index

- [Product Overview](docs/product-overview.md) & [Problem & Use Cases](docs/problem-and-use-cases.md)
- [Architecture](docs/architecture.md) & [Technical Design](docs/technical-design.md)
- [Data & ML Methodology](docs/data-and-ml-methodology.md) & [Experiments & Results](docs/experiments-and-results.md)
- [Security & Limitations](docs/security-and-limitations.md) & [Setup & Deployment](docs/setup-and-deployment.md)
- [Architecture Decision Records](docs/decisions/ADR-001-deterministic-core-and-decision-gate.md) · [ADR-002](docs/decisions/ADR-002-sandbox-execution-and-human-approval.md) · [ADR-003](docs/decisions/ADR-003-real-vs-synthetic-dataset-separation.md)
- [Research Design](research/experiment-design.md) · [Reproducibility](research/reproducibility.md) · [Benchmarks](benchmarks/README.md) · [Contributing](CONTRIBUTING.md)
