# Product Overview — SWIGGY TRACE

**Product Promise:** *Understand the impact before shipping a code change.*

SWIGGY TRACE is an evidence-grounded code-change impact analysis and regression-test intelligence workbench for Python repositories. Given a Git commit or unified diff, it parses Python Abstract Syntax Trees (AST), maps diff hunks to changed symbols, constructs a traceable dependency graph, discovers affected tests, retrieves line-cited source and test evidence, scores risk using deterministic graph signals alongside experimental pre-execution ML models, pauses for explicit human approval, and runs bounded `pytest` suites inside an isolated temporary sandbox.

> **Scope & Attribution Notice:** SWIGGY TRACE has no affiliation with, access to, or integration with Swiggy's internal repositories, telemetry, or production systems. The 6-service food-delivery codebase (`synthetic_repo/`) is a synthetic demonstration repository.

## Capability Status Matrix

| Capability | Status | Evidence / Reference |
| --- | --- | --- |
| Multi-repository Git diff & commit ingestion (`real-pluggy`, `real-itsdangerous`, `real-click`, `synthetic_repo`) | **Implemented and tested** | `backend/swiggy_trace/real_repo_registry.py`, `git_diff.py`, `tests/test_real_data_pipeline.py` |
| Python AST symbol, import, call & constant extraction | **Implemented and tested** | `backend/swiggy_trace/ast_analyzer.py`, `tests/test_ast_and_graph.py` |
| Traceable dependency graph & BFS shortest-path blast radius | **Implemented and tested** | `backend/swiggy_trace/dependency_graph.py`, `tests/test_ast_and_graph.py` |
| Line-cited verbatim evidence retrieval | **Implemented and tested** | `backend/swiggy_trace/evidence_retriever.py`, `tests/test_ast_and_graph.py` |
| 9-stage agent state machine (`INSPECT` → `REPORT`) with human approval gate | **Implemented and tested** | `backend/swiggy_trace/orchestrator.py`, `tests/test_sandbox_and_orchestrator.py` |
| Sandboxed, allowlisted, time-bounded `pytest` runner | **Implemented and tested** | `backend/swiggy_trace/sandbox_executor.py`, `tests/test_api_e2e.py` |
| Security controls (secret redaction, prompt-injection detection, path/nodeid validation) | **Implemented and tested** | `backend/swiggy_trace/security.py`, `tests/test_security_and_diff.py` |
| Real OSS differential label extraction & benchmark (`12,588` pairs, `77` commits) | **Implemented and tested** | `backend/swiggy_trace/real_data_extractor.py`, `data/real_dataset/dataset_provenance.json` |
| Supervised ML regression-failure predictor (`LogisticRegression`, `RandomForest`, `HistGradientBoosting`) | **Implemented but not fully validated (Experimental)** | `backend/swiggy_trace/real_experiments.py` — only `24` real failures (`0.191%`); cross-repo ML did not beat deterministic AST baseline |
| Deterministic evidence-grounded explanation layer | **Partially implemented** | `backend/swiggy_trace/explainer.py` provides deterministic grounded summaries; no external LLM client is connected |
| Dynamic runtime coverage tracing (`pytest-cov` contexts) | **Planned** | Static AST cannot resolve dynamic hooks/reflection; recommended in Phase 8 audit |
| Non-Python language AST parsers (JS/TS/Go/Java) | **Planned** | Current parser supports Python `.py` files only |
