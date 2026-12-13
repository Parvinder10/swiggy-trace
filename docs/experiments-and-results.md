# Experiments & Measured Results

All numbers below come directly from [real_evaluation_report.json](file:///d:/reducate.ai/ml_artifacts/real_evaluation_report.json) and [evaluation_report.json](file:///d:/reducate.ai/ml_artifacts/evaluation_report.json) executed in this codebase.

---

## 1. Real Open-Source Benchmark (12,588 Pairs · 77 Commits · 3 Repos)

### Dataset & Label Attribution Breakdown
| Repository | Commits | Confirmed Pass | Confirmed Change Failure | Infra Error (Excl.) | Skipped / Unknown (Excl.) | Flaky (Excl.) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `real-pluggy` (MIT) | 35 | 4,419 | **14** | 2 | 0 | 0 |
| `real-itsdangerous` (BSD-3-Clause) | 30 | 1,323 | **3** | 7 | 2 | 0 |
| `real-click` (BSD-3-Clause) | 12 | 6,822 | **7** | 2 | 480 | 0 |
| **Total Real OSS** | **77** | **12,564** | **24** (`0.191%`) | **11** | **482** | **0** |

### Cross-Repository Generalization (Leave-One-Repo-Out, 12,588 Pairs)
| Method | PR-AUC | F1 | Precision | Recall | Brier | P@3 / R@3 | R@5 / R@10 | FN (of 24) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline_changed_file_only` | 0.0044 | 0.0155 | 0.0079 | 0.4167 | 0.0755 | 0.10 / 0.08 | 0.13 / 0.32 | 14 |
| `baseline_deterministic_dependency` | **0.0080** | 0.0112 | 0.0057 | **0.4583** | 0.0888 | 0.10 / 0.08 | 0.13 / **0.32** | **13** |
| `baseline_historical_behavior` | **0.0126** | **0.0563** | **0.0426** | 0.0833 | 0.0046 | 0.07 / 0.08 | **0.17** / 0.23 | 22 |
| `ml_logistic_regression` | 0.0020 | 0.0023 | 0.0012 | 0.0833 | 0.1016 | 0.03 / 0.03 | 0.13 / 0.13 | 22 |
| `ml_random_forest` | 0.0015 | 0.0000 | 0.0000 | 0.0000 | 0.0192 | 0.00 / 0.00 | 0.00 / 0.03 | 24 |
| `ml_hist_gradient_boosting` | 0.0019 | 0.0000 | 0.0000 | 0.0000 | 0.0020 | 0.03 / 0.03 | 0.07 / 0.27 | 24 |
| `hybrid_graph_ranking` | 0.0052 | 0.0000 | 0.0000 | 0.0000 | 0.0191 | 0.07 / 0.08 | 0.13 / 0.25 | 24 |

### 5-Fold GroupKFold CV (Grouped by Commit SHA, 12,588 Pairs)
| Method | PR-AUC | F1 | Precision | Recall | Brier | P@3 / R@3 | R@5 / R@10 | FN (of 24) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `baseline_changed_file_only` | 0.0044 | 0.0155 | 0.0079 | 0.4167 | 0.0755 | 0.10 / 0.08 | 0.13 / 0.32 | 14 |
| `baseline_deterministic_dependency` | 0.0080 | 0.0112 | 0.0057 | **0.4583** | 0.0888 | 0.10 / 0.08 | 0.13 / **0.32** | **13** |
| `baseline_historical_behavior` | 0.0126 | **0.0563** | **0.0426** | 0.0833 | 0.0046 | 0.07 / 0.08 | 0.17 / 0.23 | 22 |
| `ml_logistic_regression` | 0.0048 | 0.0051 | 0.0026 | 0.2917 | 0.1551 | 0.10 / 0.07 | 0.10 / 0.15 | 17 |
| `ml_random_forest` | 0.0048 | 0.0000 | 0.0000 | 0.0000 | 0.0302 | 0.03 / 0.03 | 0.03 / 0.08 | 24 |
| `ml_hist_gradient_boosting` | 0.0037 | 0.0000 | 0.0000 | 0.0000 | 0.0027 | 0.00 / 0.00 | 0.07 / 0.28 | 24 |
| `hybrid_graph_ranking` | **0.0129** | 0.0000 | 0.0000 | 0.0000 | 0.0241 | 0.07 / 0.08 | **0.18** / 0.22 | 24 |

### Real Ablation & Error Analysis Findings
- **Ablation (Random Forest, 5-Fold GroupKFold)**:
  - `all_features`: PR-AUC `0.0048`, Brier `0.0302`, R@10 `0.0833`.
  - `without_dependency_graph`: PR-AUC `0.0048`, Brier `0.0333`, R@10 `0.0667`.
  - `without_historical_behavior`: PR-AUC `0.0033`, Brier `0.0300`, R@10 `0.1000`.
  - `diff_size_only`: PR-AUC `0.0025`, Brier `0.0640`, R@10 `0.1000`.
- **Calibration (Leave-One-Repo-Out RF)**: Severe overconfidence in mid/high bins (`0.2–0.4` mean predicted `0.2595` vs observed `0.0006`; `0.4–0.6` mean predicted `0.4764` vs observed `0.0000`).
- **Error Analysis**: In `real-pluggy` commits `d5220f7b`, `f75132c1`, and `b2d1c4c5`, tests in `testing/test_tracer.py` and `testing/test_pluginmanager.py` were connected at **AST hop distance 1–2**, so deterministic dependency analysis caught them, whereas cross-repo Random Forest assigned `0.014–0.029` probability due to `is_same_service=0` and small positive training count.

### Phase 8 Decision Gate Verdict
- **Status**: `EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE`
- **Primary Core**: `deterministic_dependency`
- **Rationale**: Only `24` confirmed failures exist (`< 30` minimum), and supervised ML underperformed the deterministic AST dependency baseline on Leave-One-Repo-Out PR-AUC (`0.0020` vs `0.0080`). Therefore, deterministic AST analysis remains the primary scoring core and ML is labeled experimental.

---

## 2. Synthetic Demo Benchmark (744 Pairs · 24 Mutations — Separated)
> **Warning:** Retained strictly for controlled edge cases and demo evaluation (`ml_artifacts/evaluation_report.json`). Not valid as evidence of real-world generalization.

- **Temporal Holdout (Last 8 of 24 commits)**:
  - `baseline_changed_file_only`: PR-AUC `0.0961`, F1 `0.1860`, Recall `0.8000`
  - `baseline_deterministic_dependency`: PR-AUC `0.2535`, F1 `0.2581`, Recall `0.8000`, R@5 `1.0000`
  - `logistic_regression`: PR-AUC `0.4918`, F1 `0.2326`, Recall `1.0000`
  - `random_forest`: PR-AUC `0.5846`, F1 `0.2581`, Recall `0.8000`, Brier `0.0518`
  - `baseline_hybrid_rf_graph`: PR-AUC `0.6885`, F1 `0.3200`, Recall `0.8000`, R@5 `1.0000`
  - `hist_gradient_boosting`: PR-AUC `0.7119`, F1 `0.6667`, Recall `0.6000`
- **5-Fold GroupKFold CV**:
  - `random_forest`: PR-AUC `0.4080`, F1 `0.3636`, Recall `0.8571` (vs `0.1238` without dependency graph and `0.0278` diff-size-only).
  - `hist_gradient_boosting`: PR-AUC `0.3681`, Recall `0.2857` (under-recalled minority failures on CV).
