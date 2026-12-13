# Technical Design

## 1. Repository Analysis & Diff-to-Symbol Mapping
- **Unified Diff Parsing** (`backend/swiggy_trace/git_diff.py`): `parse_unified_diff` validates target paths via `validate_repo_relative_path`, extracts `DiffHunk` line spans (`added_lines`, `removed_lines`), and sets structural change flags:
  - `diff_touches_signature_or_return`: `def `, `class `, or `return ` modified.
  - `diff_touches_constants`: uppercase constant assignment (`^[A-Z][A-Z0-9_]+\s*[:=]`) modified.
  - `diff_is_comment_or_docstring_only`: all changed non-blank lines are `#` comments or single-line docstrings.
- **Python AST Extraction** (`backend/swiggy_trace/ast_analyzer.py`):
  - `parse_repository_ast` parses all `.py` files (skipping `.venv`, `.git`, `__pycache__`, `.pytest_cache`, `build`, `dist`, `docs`, `examples`).
  - Automatically detects `src/` package layouts (`has_src_layout`) so `src/pluggy/_tracing.py` maps to module `pluggy._tracing`, matching real package imports.
  - Captures `module`, `class`, `function`, `method`, and module-level uppercase `constant` symbols with `[start_line, end_line]`, `ImportBinding`s, `CallSite`s, and uppercase `ast.Name` constant loads inside functions.
  - `map_changes_to_symbols` intersects diff hunk lines with symbol line spans to identify exact changed `SymbolInfo` IDs.

## 2. Traceable Dependency Graph & Test Discovery
- **Graph Construction** (`backend/swiggy_trace/dependency_graph.py`):
  - `build_dependency_graph` resolves `CallSite` targets against same-module symbols, explicit `ImportBinding`s, and single-match imported module methods.
  - Emits `GraphEdge` records with typed relationships (`CALLS`, `TESTS`, `CROSS_SERVICE`) and exact provenance (`file_path`, `line_number`, human-readable `evidence` string).
  - Maintains both forward usage (`caller → callee`) and reverse impact adjacency (`callee → dependent`).
- **Reachability & Blast Radius**:
  - `precompute_reachability_map` runs bounded BFS (`max_depth=8`) from each changed symbol across `impact_adj` in $O(|C| \cdot |E|)$ time so large repositories (e.g., `click` with 595 test functions) score in under 1 second.
  - `trace_impact_paths` reconstructs up to 3 concrete shortest paths `[changed_symbol, ..., test_symbol]` for UI provenance and explanation.
- **Test Discovery** (`backend/swiggy_trace/test_discovery.py`):
  - Discovers all `test_*` functions and `Test*.*test_*` methods under `tests/` and `testing/` directories (`test_*.py` / `*_test.py`), mapping them to pytest nodeids (`file_path::test_name` or `file_path::Class::method`).

## 3. Evidence Retrieval & Deterministic Explanations
- **Verbatim Retrieval** (`backend/swiggy_trace/evidence_retriever.py`):
  - `retrieve_evidence_for_test` reads up to 5 verbatim slices (`max_lines=24` each) covering: (1) the test function itself (`test_assertion`), (2) changed target symbols (`diff_target` / `constant_or_rule`), and (3) intermediate callsite lines (`dependency_callsite`).
  - All snippets pass through `redact_secrets` and `detect_prompt_injection` before returning to the API or UI.
- **Grounded Explanation** (`backend/swiggy_trace/explainer.py`):
  - `build_grounded_explanation` constructs deterministic summaries and bullet drivers citing only retrieved `[file:Lstart-Lend]` spans, AST paths, and feature flags.
  - Explicitly surfaces `uncertainty_note` when a test is statically disconnected (`min_dep_distance == 99`), missing snippet evidence, or when experimental ML probability diverges from deterministic graph score by `>= 0.40`.

## 4. Data Model & Pre-Execution Feature Engineering
- **Schemas** (`backend/swiggy_trace/models.py`):
  - Every `AnalysisRun` carries `repo_id`, `dataset_source` (`"real_oss"` or `"synthetic"`), `license_name`, `commit_sha`, `parent_sha`, `ml_validation_status`, `primary_scoring_basis`, `file_changes`, `security_scan`, `dependency_graph`, `predictions`, `approval_status`, `execution_report`, and `audit_log`.
- **19 Pre-Execution Features** (`backend/swiggy_trace/features.py`):
  - Change magnitude: `change_lines_added`, `change_lines_deleted`, `change_files_count`, `change_symbols_count`, `cross_service_blast_radius`.
  - Structural & graph impact: `is_same_service`, `direct_file_hit`, `direct_symbol_hit`, `min_dep_distance`, `num_paths_to_changed_symbols`, `affected_symbol_overlap_ratio`.
  - Causal historical behavior (strictly commits `< t`): `test_historical_fail_rate`, `test_recent_fail_streak`, `test_avg_duration_ms`.
  - Context & diff semantics: `test_is_integration`, `is_pricing_or_payment_critical`, `diff_touches_signature_or_return`, `diff_touches_constants`, `diff_is_comment_or_docstring_only`.

## 5. Agent State Machine & Approval Boundary
- `TraceOrchestrator` (`backend/swiggy_trace/orchestrator.py`) enforces `STAGE_ORDER`:
  1. `INSPECT` → validates diff syntax/size/paths, scans secrets/injections.
  2. `PARSE` → checks out `parent_sha` snapshot (for real commits) and parses AST symbols.
  3. `TRACE` → builds `TraceGraph`, discovers tests, computes BFS reachability.
  4. `RETRIEVE` → fetches verbatim line-cited evidence snippets.
  5. `SCORE` → computes 19 features, deterministic core score, and experimental ML score.
  6. `EXPLAIN` → generates grounded rationale and uncertainty notices.
  7. `APPROVE` (`BLOCKED`) → persists run and awaits explicit `POST /api/runs/{run_id}/approve`.
  8. `EXECUTE` → runs only approved nodeids in an isolated sandbox (skipped entirely if `REJECT`).
  9. `REPORT` → records per-test pass/fail outcomes, run recall/precision, and final audit event.
