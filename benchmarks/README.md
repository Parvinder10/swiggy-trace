# Benchmarks Directory Summary

SWIGGY TRACE separates real-world benchmarks from synthetic benchmarks at both storage and evaluation levels.

| Benchmark Artifact | Source | Size | Purpose |
| --- | --- | --- | --- |
| [real_benchmark.jsonl](file:///d:/reducate.ai/data/real_dataset/real_benchmark.jsonl) | `real-pluggy`, `real-itsdangerous`, `real-click` | 12,588 pairs (77 commits, 24 failures) | Primary real-world differential regression dataset |
| [dataset_provenance.json](file:///d:/reducate.ai/data/real_dataset/dataset_provenance.json) | Real OSS extractor | 3 repositories | Label-quality audit, missing-value & duplicate counts |
| [real_evaluation_report.json](file:///d:/reducate.ai/ml_artifacts/real_evaluation_report.json) | Real OSS experiments | 7 methods × 3 split schemes | Cross-repo, temporal, GroupKFold, ablations & Phase 8 Gate |
| [evaluation_report.json](file:///d:/reducate.ai/ml_artifacts/evaluation_report.json) | `synthetic_repo/` (`BENCHMARK_COMMITS`) | 744 pairs (24 synthetic edits, 21 failures) | Controlled synthetic baseline/ablation sanity benchmark (not real-world evidence) |

See [docs/experiments-and-results.md](file:///d:/reducate.ai/docs/experiments-and-results.md) for full measured metric tables.
