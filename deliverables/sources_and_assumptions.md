# Sources, Calculations & Assumptions Notes

## 1. Internal Measured Measurements (Observed in Repository)
- **Real OSS Benchmark (`data/real_dataset/real_benchmark.jsonl`, `ml_artifacts/real_evaluation_report.json`)**:
  - `real-pluggy` (MIT, `https://github.com/pytest-dev/pluggy`): 35 commits, 4,419 passes, 14 confirmed failures, 2 infra excluded.
  - `real-itsdangerous` (BSD-3-Clause, `https://github.com/pallets/itsdangerous`): 30 commits, 1,323 passes, 3 confirmed failures, 7 infra excluded, 2 skipped excluded.
  - `real-click` (BSD-3-Clause, `https://github.com/pallets/click`): 12 commits, 6,822 passes, 7 confirmed failures, 2 infra excluded, 480 skipped excluded.
  - Total: 12,588 pairs, 24 confirmed failures (`0.191%`), Leave-One-Repo-Out deterministic AST PR-AUC `0.0080` / Recall `0.4583` (`11/24`), LogReg PR-AUC `0.0020`, RF PR-AUC `0.0015`.
- **Separated Synthetic Benchmark (`ml_artifacts/evaluation_report.json`)**:
  - 24 mutations × 31 tests = 744 pairs, 21 failures (`2.82%`), RF Temporal PR-AUC `0.5846`, Hybrid RF+Graph PR-AUC `0.6885`.
- **Live E2E Sandbox Runs**:
  - `real-pluggy` commit `f75132c`: 14 HIGH-risk tests flagged; 16 testcases executed in `3,761 ms`, `9` passed, `7` failed (`Recall of Failures: 71.4%`, `Recommended Precision: 41.7%`).
  - `synthetic_repo` `restaurants-surge-threshold`: 10 tests flagged (3 HIGH, 7 MEDIUM); sandbox caught `AssertionError: assert 26 == 22` in `test_prep_time_adds_surge_penalty`.

## 2. External Publicly Documented Sources
- **Planto.ai (`planto.ai`)**: Public product documentation describes `PlantoOS` agent orchestration, `Medhara` memory & governance substrate, typed persistent memory with TTL/provenance, a 6-layer policy governance stack, replayable DAG execution lineage, and local/edge deployment capabilities.
- **HP Z Workstations (`hp.com`)**:
  - **HP Z6 G5**: Single-socket Intel Xeon w9 (up to 36 cores), up to 1 TB DDR5-4800 ECC RAM, up to 3× NVIDIA RTX 6000 Ada GPUs (48 GB GDDR6 ECC each = up to 144 GB combined VRAM), up to 104 TB storage.
  - **HP Z8 Fury G5**: Single-socket Intel Xeon W-3400/W-3500 (up to 56–60 cores), up to 2 TB DDR5-4800 ECC RAM, up to 4× NVIDIA RTX 6000 Ada GPUs (up to 192 GB combined VRAM), up to 136 TB storage.

## 3. Calculation Notes & Explicit Assumptions
- **VRAM Sizing (Assumed / Estimated)**:
  - 7B–14B parameter open-weights model in 4-bit quantization (`Q4_K_M`) requires ~4.5–9 GB weights + ~4–8 GB KV cache/runtime overhead = ~10–17 GB VRAM, fitting within a single 48 GB RTX 6000 Ada GPU for 4–8 concurrent explanation requests.
  - 70B INT4 weights (~38–42 GB) plus long-context KV cache (~16–32 GB) + embedding model exceed 1× 48 GB GPU and therefore assume multi-GPU configurations (2–4× RTX 6000 Ada on Z6 G5 or Z8 Fury G5).
- **Proposed Pilot CI Reduction Formula (Proposed Pilot Target)**:
  - `CI Compute Reduction = 1 - (mean_approved_tests_per_PR / total_suite_tests_per_PR)`. Proposed `>= 40%` target is a hypothesis to be measured during Weeks 1–6 shadow execution, not a current measurement.
