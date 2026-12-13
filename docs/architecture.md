# SWIGGY TRACE — System Architecture

> **Notice:** All microservices in `synthetic_repo/` are synthetic demonstrations. Real-world validation uses locally cloned public OSS Git repositories (`pluggy`, `itsdangerous`, `click`) with zero access to Swiggy internal systems.

## End-to-End Agent State Machine & Data Flow

```mermaid
flowchart LR
    A["Code Diff / Git Commit / Scenario"] --> B["1. INSPECT: Validate Diff & Security Scan"]
    B --> C["2. PARSE: Python AST Symbols & Hunk Map"]
    C --> D["3. TRACE: Dependency Graph & BFS Paths"]
    D --> E["4. RETRIEVE: Line-Cited Source & Test Snippets"]
    E --> F["5. SCORE: Pre-Exec Features + Core/Exp Scorers"]
    F --> G["6. EXPLAIN: Evidence-Grounded Rationale"]
    G --> H{"7. APPROVE: Mandatory Human Gate"}
    H -->|Approve Selected NodeIDs| I["8. EXECUTE: Isolated Sandbox Pytest"]
    H -->|Reject| J["Audit Trail: Rejected (Zero Execution)"]
    I --> K["9. REPORT: Outcomes, Metrics & Audit Log"]
```

## Component Boundaries

| Layer | Module(s) | Responsibility |
| --- | --- | --- |
| **API & Serving** | `backend/swiggy_trace/api.py` | FastAPI endpoints for repositories, commits, scenarios, analysis runs, approval gate, ML reports, and static serving of `frontend/dist/`. |
| **Orchestration** | `backend/swiggy_trace/orchestrator.py` | Enforces `INSPECT → REPORT` state transitions, selects real vs. synthetic scoring rules, persists run JSONs to `audit_logs/`. |
| **Repo & Diff Ingestion** | `real_repo_registry.py`, `git_diff.py`, `scenarios.py` | Reads local Git commits (`git log`, `git diff P C -- src/`), parses unified diff hunks, and serves curated synthetic scenarios. |
| **Static Analysis** | `ast_analyzer.py`, `dependency_graph.py`, `test_discovery.py` | Parses Python ASTs, resolves local/imported calls and uppercase constants, builds `TraceGraph`, and computes BFS reachability distances. |
| **Evidence & Explanation** | `evidence_retriever.py`, `explainer.py` | Extracts verbatim line-numbered source/test slices and constructs deterministic, citation-backed rationales and uncertainty flags. |
| **ML & Real-Data Pipeline** | `features.py`, `real_data_extractor.py`, `real_experiments.py`, `ml_pipeline.py` | Extracts 19 pre-execution features, collects real differential `pytest` labels, runs leakage-safe splits & Phase 8 Decision Gate, separates synthetic experiments. |
| **Security & Sandbox** | `security.py`, `sandbox_executor.py` | Validates paths/nodeids, redacts secrets, flags prompt-injection patterns, scrubs env vars, and executes `pytest` in ephemeral temp copies (`shell=False`, timeout). |
| **Frontend Workspace** | `frontend/src/` | React + TypeScript + Vite workbench displaying state machine rail, SVG dependency graph, diff viewer, evidence drawer, approval bar, sandbox console, and ML validation tables. |
