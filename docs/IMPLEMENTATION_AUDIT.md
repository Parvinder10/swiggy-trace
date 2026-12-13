# SWIGGY TRACE — Implementation Audit (Baseline Before Gap-Fix Execution)

**Audit Timestamp (UTC):** `2026-12-13T20:46:30Z` (`2026-12-14 02:16 IST`)  
**Repository:** `https://github.com/Parvinder10/swiggy-trace` (Head at audit start: `ff1da59`)  
**External Backup Created:** `D:\reducate_backups\swiggy_trace_backup_20261214_021559` (contains `repo.bundle` + clean working files copy)

---

## 1. Baseline Verification at Audit Start

| Check | Result | Notes |
| --- | --- | --- |
| Backend unit & integration tests (`pytest tests/`) | **16 passed** (`8.85s`) | 1 Starlette `TestClient` deprecation warning |
| Synthetic repo test suite (`pytest synthetic_repo/tests/`) | **31 passed** (`0.10s`) | All 6 synthetic services + integration tests green |
| Frontend production build (`npm run build`) | **Passed** (`8.61s`) | `tsc` clean, Vite bundle `200.36 kB` (`gzip: 61.64 kB`) |
| `pytest-cov` / `coverage` in baseline `.venv` | **Not installed initially** | Installed `pytest-cov==7.1.0` & `coverage==7.18.0` for P1 |
| Local Ollama daemon (`127.0.0.1:11434`) | **Unreachable / Not running** | No LLM integration existed yet; deterministic fallback required |

---

## 2. Gap Classification Across Priorities P0–P6

### P0 — Complete Working Vertical Slice
- **Implemented:** Unified diff parsing (`git_diff.py`), Python AST symbol/call extraction (`ast_analyzer.py`), traceable caller/dependency graph (`dependency_graph.py`), static test discovery (`test_discovery.py`), verbatim line-cited evidence retrieval (`evidence_retriever.py`), 9-stage orchestrator (`orchestrator.py`) with server-side `APPROVE` gate, isolated temp-dir `pytest` sandbox (`sandbox_executor.py`), persistent JSON audit logs (`audit_logs/`).
- **Partial / Missing:**
  - `real_repo_registry.py` only registers 3 cloned OSS repos (`real-pluggy`, `real-itsdangerous`, `real-click`) plus `synthetic-swiggy-demo`; there is no API endpoint to register/inspect an arbitrary local Git repository safely, nor a branch/ref-range diff endpoint (`base_ref..target_ref`) for local Git testing.
  - `requirements.txt` and `pyproject.toml` omit `pytest-cov` / `coverage`.

### P1 — Coverage Intelligence, Failure Analysis & Test Proposal
- **Missing:**
  - No `pytest-cov` runtime coverage integration (`--cov-context=test` per-test line mapping).
  - No static + runtime coverage fusion score or per-test covered-lines evidence.
  - No detector for uncovered changed lines / uncovered changed symbols.
  - No automatic syntax-validated proposal of new regression tests targeting uncovered changes or observed failures.

### P2 — Provider-Independent AI Agent & Reviewed Remediation
- **Missing:**
  - `explainer.py` is purely template-based; no provider interface exists for Ollama (`http://127.0.0.1:11434`), OpenAI-compatible APIs, or deterministic fallback inside a structured agent workflow.
  - `.env.example` explicitly notes that external LLM integration is inactive.
  - No bounded read-only tool loop or citation validator (`validate_agent_grounding`) to verify LLM outputs against AST/diff/coverage evidence.
  - No structured `ProposedRemediation` workflow requiring human approval (`APPROVE` -> sandbox verification `EXECUTE`) before previewing/verifying fixes.

### P3 — ML & Research Rigor
- **Implemented & Verified:**
  - Frozen `data/real_dataset/real_benchmark.jsonl` holds **77 real OSS commits**, **12,588** supervised pairs, **24** confirmed change failures (`0.191%`), `0` missing values, `0` duplicates, `0` synthetic contamination.
  - `real_experiments.py` implements 5 baselines (changed-file, deterministic AST, historical failure rate, hybrid graph, LogReg/RF/HistGB), temporal holdout, Leave-One-Repo-Out, 5-fold commit-grouped CV, ablations, calibration bins, error analysis, and the Phase 8 Decision Gate (`EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE`).
- **Keep Intact / Verify:** Preserve `real_benchmark.jsonl` verbatim; document provenance & determinism clearly without inflating metrics.

### P4 — Security Hardening
- **Implemented:** `SECRET_PATTERNS`, `INJECTION_PATTERNS`, `validate_diff_input`, `validate_test_nodeids`, `sanitized_subprocess_env`.
- **Partial / Bugs Found:**
  - `validate_repo_relative_path()` in `security.py` uses `str(resolved).startswith(str(repo_root.resolve()))`, which is vulnerable to sibling-directory prefix collisions (e.g., `/tmp/repo` vs `/tmp/repo_evil`). Must switch to `Path.is_relative_to(...)`, reject NUL bytes/backslashes/colons, and enforce strict containment.
  - Sandbox environment must force `PYTHONNOUSERSITE=1` and keep `COVERAGE_FILE` inside `TemporaryDirectory` so host/user packages and `.coverage` artifacts cannot leak.
  - `git_diff.py` and nodeid validation should support custom local repo test folders cleanly without weakening command-injection protections.

### P5 — End-to-End Synthetic Delivery Demonstration
- **Partial:** Curated scenarios exist (`CURATED_SCENARIOS`), including coupon/threshold/COD examples, **but** there is no end-to-end **delivery fee calculation** change → AST + coverage trace → test ranking → proposed test → human approval → sandbox execution → controlled branch regression → root-cause explanation → approved remediation rerun workflow.

### P6 — Frontend Workspace UI
- **Implemented:** Swiggy orange (`#FC8019`) + warm/white palette, compact `lucide-react` navigation (`Overview`, `Repositories`, `Changes`, `Impact`, `Tests`, `Experiments`, `Reports`), interactive SVG dependency graph, diff viewer, test risk table, evidence panel, audit log, separated Real vs. Synthetic ML views.
- **Missing in UI:** Surfaces for runtime coverage / uncovered changed behaviour, proposed regression tests, AI Copilot provider status (Ollama / OpenAI-compatible / Deterministic Fallback), grounded citation checks, and human-approved remediation sandbox verification.
