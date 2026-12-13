# SWIGGY TRACE — Real-Data-First Validation & Implementation Audit

## 1. Phase 1 Audit: Synthetic Dependence Identified & Remediated
Prior to this upgrade:
- `synthetic_repo/` (6 synthetic services, 31 tests) and `BENCHMARK_COMMITS` (24 hand-crafted mutations = 744 pairs) were the **only** source of ML training, historical test behavior, and benchmark metrics.
- Those synthetic metrics (`RandomForest` Temporal PR-AUC `0.5846`, GroupKFold PR-AUC `0.4080`) reflected controlled threshold/logic mutations on a small 31-test repo and could not support claims of real-world generalization.

## 2. Phase 2–4: Real Open-Source Repositories & Differential Label Attribution
Three permissive-licensed open-source Python repositories were ingested into `data/real_repos/`:
- `pytest-dev/pluggy` (**MIT**): 35 source-modifying commits extracted (`4,419` confirmed passes, **`14` confirmed change failures**, `2` infra errors excluded).
- `pallets/itsdangerous` (**BSD-3-Clause**): 30 source-modifying commits extracted (`1,323` confirmed passes, **`3` confirmed change failures**, `7` infra errors excluded, `2` skipped/unknown excluded).
- `pallets/click` (**BSD-3-Clause**): 12 source-modifying commits extracted (`6,822` confirmed passes, **`7` confirmed change failures**, `2` infra errors excluded, `480` skipped/unknown excluded).

**Total Real Supervised Dataset (`data/real_dataset/real_benchmark.jsonl`)**:
- **77 real commits**, **12,588 `(change, test)` pairs** (`24` confirmed change-attributed failures = **0.191% positive rate**), **0 missing values**, **0 duplicate pairs**, **0 synthetic records mixed**.

### Attribution Rules (`real_data_extractor.py`)
For each commit `C` with parent `P` touching `src/**/*.py`:
1. Export `P` via `git archive` and run baseline `pytest` (`P`).
2. Apply only `git diff P C -- src/` onto `P` (`P + src_diff`) and run `pytest`.
3. Only tests that **PASSED on `P`**, **FAILED on `P + src_diff`**, and **FAILED deterministically on repeat execution** receive `CONFIRMED_CHANGE_FAILURE` (`label = 1`).
4. Collection/import errors (`TEST_INFRASTRUCTURE_FAILURE`), pre-existing failures (`UNRELATED_EXISTING_FAILURE`), non-deterministic repeats (`FLAKY_OR_NONDETERMINISTIC`), and skipped tests (`SKIPPED_OR_UNKNOWN`) are excluded.

## 3. Phase 5–8: Real-World Experimental Findings & Decision Gate
On the 12,588 real OSS pairs (Leave-One-Repo-Out across the 3 repositories):
- `baseline_deterministic_dependency`: **Recall = 0.4583 (11/24)**, **PR-AUC = 0.0080**, **Recall@10 = 0.3167**.
- `baseline_changed_file_only`: **Recall = 0.4167 (10/24)**, **PR-AUC = 0.0044**.
- `baseline_historical_behavior`: **PR-AUC = 0.0126** (Recall = 0.0833).
- `ml_logistic_regression`: **PR-AUC = 0.0020**, Recall = 0.0833.
- `ml_random_forest`: **PR-AUC = 0.0015**, Recall = 0.0000 (at 0.5 threshold; 24/24 false negatives).
- `ml_hist_gradient_boosting`: **PR-AUC = 0.0019**, Recall = 0.0000.

**Phase 8 Decision Gate Output (`ml_validation_status = EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE`)**:
1. Only 24 confirmed change-attributed failures exist across 77 commits (0.191% rate, below >= 30+ independent failure threshold).
2. Supervised ML models trained on 2 repositories did **not** beat deterministic AST dependency ranking on the held-out 3rd repository (`0.0020` vs `0.0080` PR-AUC).
3. Therefore, **deterministic AST dependency analysis is retained as the reliable core**, and ML probability scores are explicitly labeled **EXPERIMENTAL** in both API responses and the UI.

## 4. What Is Real vs Synthetic vs Unvalidated
- **Real Data**: All 77 OSS commits, 12,588 pairs, differential pytest labels, Leave-One-Repo-Out / Temporal / GroupKFold real metrics, and real commit sandbox runs in the UI.
- **Synthetic Data**: `synthetic_repo/` (6 services, 31 tests), 5 curated demo scenarios, and 24 `BENCHMARK_COMMITS` (744 pairs) stored strictly separately in `ml_artifacts/evaluation_report.json`.
- **Unvalidated Assumptions**: Static Python AST cannot observe dynamic runtime hooks, reflection, or monkeypatching; cross-repo supervised ML generalization remains unvalidated until `>=100` confirmed failures across `>=10` diverse repositories plus dynamic coverage traces are collected.
