# ADR-001: Retain Deterministic AST Core and Label Supervised ML as Experimental

- **Status:** Accepted (Phase 8 Decision Gate)
- **Date:** 2026-12-14

## Context
During Phase 1–5 real-world validation across 77 source-modifying commits in `pytest-dev/pluggy`, `pallets/itsdangerous`, and `pallets/click` (`12,588` `(change, test)` pairs), only `24` confirmed change-attributed failures (`0.191%`) occurred. Under Leave-One-Repo-Out cross-repository validation:
- `baseline_deterministic_dependency` achieved PR-AUC `0.0080` and Recall `0.4583` (`11/24` failures caught).
- `ml_logistic_regression`, `ml_random_forest`, and `ml_hist_gradient_boosting` achieved PR-AUC `0.0020`, `0.0015`, and `0.0019` respectively, with `22–24` false negatives at `threshold=0.5`.

## Decision
1. Retain deterministic AST dependency graph scoring (`compute_deterministic_dependency_score`) as the primary triage core for real repositories.
2. Mark supervised ML outputs as `EXPERIMENTAL` (`ml_validation_status = "EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE"`), never disguising deterministic scores as validated ML predictions.
3. Require `>= 30+` (ideally `>= 100`) confirmed real failures and superior cross-repo PR-AUC before promoting ML scoring above deterministic analysis.

## Consequences
- UI and API explicitly display `scoring_basis: deterministic_core` alongside `ML (Exp.)`.
- Future work must focus on expanding the real failure corpus and adding dynamic per-test coverage signals rather than tuning models on synthetic mutations.
