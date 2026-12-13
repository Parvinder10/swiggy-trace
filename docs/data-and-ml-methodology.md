# Data & ML Methodology

## 1. Prediction Unit & Target
- **Prediction Unit**: A `(change, test_function)` pair `(C, T)`.
- **Target (`label_fail ∈ {0, 1}`)**: Probability that test function `T` fails reproducibly due to source-code change `C`, predicted strictly from information available **before** test execution.

## 2. Real Open-Source Dataset Provenance (`data/real_dataset/`)
Real-world validation uses three permissive-licensed, pure-Python open-source repositories selected for fast, reproducible `pytest` execution and multi-module structure:

| Repository ID | Upstream | License | Commits Processed | Rationale |
| --- | --- | --- | --- | --- |
| `real-pluggy` | `https://github.com/pytest-dev/pluggy` | MIT | 35 | Multi-module plugin/hook framework (`_callers`, `_hooks`, `_manager`, `_tracing`) with fast pytest suite (`testing/`). |
| `real-itsdangerous` | `https://github.com/pallets/itsdangerous` | BSD-3-Clause | 30 | Cryptographic signing library with cross-module class inheritance (`Signer`, `TimedSerializer`, `URLSafeSerializer`). |
| `real-click` | `https://github.com/pallets/click` | BSD-3-Clause | 12 | Large multi-module CLI framework (`core`, `parser`, `decorators`, `formatting`, `types`, `termui`) with 2,597 test cases. |

### Differential Label Attribution (`backend/swiggy_trace/real_data_extractor.py`)
For each chronological non-merge commit `C` modifying `src/**/*.py`:
1. Export parent commit `P` via `git archive` into an isolated temp directory and run baseline `pytest` (`P`).
2. Apply only the source diff (`git diff P C -- src/`) onto a fresh snapshot of `P` (`P + src_diff`) and run `pytest`.
3. Collapse parametrized JUnit testcases to the AST test-function nodeid (`base_nodeid`) so parametrized cases do not create duplicate inflation.
4. Classify each test outcome:
   - **`CONFIRMED_PASS` (`label = 0`)**: `PASSED` on both `P` and `P + src_diff`.
   - **`CONFIRMED_CHANGE_FAILURE` (`label = 1`)**: `PASSED` on `P`, `FAILED` on `P + src_diff`, and **reproducibly `FAILED` on repeat execution** of that test target.
   - **`UNRELATED_EXISTING_FAILURE` (excluded)**: Already `FAILED` on `P`.
   - **`FLAKY_OR_NONDETERMINISTIC` (excluded)**: `FAILED` initially on `P + src_diff`, but passed on repeat execution.
   - **`TEST_INFRASTRUCTURE_FAILURE` (excluded)**: Collection error, `ERROR`, timeout, or patch/archive failure.
   - **`SKIPPED_OR_UNKNOWN` (excluded)**: Skipped or environment-gated tests (e.g., 480 platform-specific skipped cases in `click`).

### Dataset Quality Checks (`data/real_dataset/dataset_provenance.json`)
- **Total supervised pairs**: `12,588` (`24` confirmed failures = `0.191%`, `12,564` confirmed passes).
- **Missing values**: `0` across all 19 feature columns (`zero_missing_values: true`).
- **Duplicates**: Deduplicated on `(repo_id, diff_hash, test_nodeid)` (`pair_duplicates_removed: 0`).
- **Contamination guard**: `load_real_rows` asserts `dataset_source == "real_oss"` for every record (`mixed_with_synthetic: false`).

## 3. Synthetic Dataset Policy (`synthetic_repo/`, `scenarios.py`)
- Synthetic data consists of the 6-service food-delivery demo (`orders`, `payments`, `restaurants`, `pricing`, `delivery`, `notifications`, 31 tests) and `24` hand-crafted mutations (`BENCHMARK_COMMITS`, `744` pairs, `21` failures = `2.82%`).
- Per Phase 6 policy, synthetic data is stored and evaluated separately (`ml_artifacts/evaluation_report.json`) and retained **only** for controlled demonstrations, edge cases, and unit/integration testing—never as evidence of real-world generalization.

## 4. Baselines & ML Models Compared
1. `baseline_changed_file_only`: Heuristic score based on `direct_file_hit` (0.85) or `is_same_service` (0.65), else 0.05.
2. `baseline_deterministic_dependency`: Pure AST graph hop distance + diff constant/signature/overlap signals (`0.03` for comment/docstring-only edits).
3. `baseline_historical_behavior`: Past-only historical test failure rate and consecutive failure streak.
4. `ml_logistic_regression`: `StandardScaler` + balanced `LogisticRegression` (`max_iter=1000`).
5. `ml_random_forest`: Balanced `RandomForestClassifier` (`n_estimators=150`, `max_depth=6`, `min_samples_leaf=4`).
6. `ml_hist_gradient_boosting`: `HistGradientBoostingClassifier` (`max_iter=80`, `max_depth=4`, `min_samples_leaf=15`).
7. `hybrid_graph_ranking`: Weighted blend of ML probability, deterministic graph score, and historical failure rate.

## 5. Leakage Prevention
- `assert_no_feature_leakage` blocks any post-execution tokens (`exit_code`, `actual_fail`, `stdout`, `stderr`, `outcome`, `future_`, `post_exec`).
- ASTs and features are extracted strictly from pre-change parent commit `P`.
- Historical failure rate and streak at commit `t` aggregate strictly from confirmed outcomes at commits `< t` within the same repo.
- Splits enforce commit-group disjointness (`GroupKFold` by `repo_id:commit_sha`), per-repo chronological temporal splits, and cross-repository Leave-One-Repo-Out splits.
