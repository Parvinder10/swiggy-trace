# ADR-003: Strict Separation of Real Open-Source and Synthetic Datasets

- **Status:** Accepted
- **Date:** 2026-12-14

## Context
Early v1 experiments evaluated models solely on 24 hand-crafted mutations in `synthetic_repo/` (`744` pairs, `2.82%` failure rate), producing optimistic PR-AUC (`0.4080` CV / `0.5846` temporal) that did not generalize to real-world commit imbalance (`0.191%` failure rate).

## Decision
1. Store real open-source benchmarks (`data/real_dataset/real_benchmark.jsonl`, `ml_artifacts/real_evaluation_report.json`, `ml_artifacts/real_trained_models.joblib`) completely separately from synthetic artifacts (`ml_artifacts/evaluation_report.json`, `ml_artifacts/trained_models.joblib`).
2. Tag every record with `dataset_source` (`"real_oss"` or `"synthetic"`) and enforce runtime assertions (`load_real_rows` rejects non-real rows).
3. Restrict synthetic data strictly to demos, rare edge cases, and unit/integration testing.

## Consequences
- Synthetic benchmark results cannot contaminate real-world metrics or real-repository inference.
