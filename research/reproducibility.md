# Research Reproducibility Guide

## Environment Determinism
- Random seeds are fixed (`random_state=42`) across `LogisticRegression`, `RandomForestClassifier`, and `HistGradientBoostingClassifier` in both `real_experiments.py` and `ml_pipeline.py`.
- All historical test features at commit `t` are computed strictly causally from commits `< t` processed in chronological order.
- Automated leakage checks run on every execution (`assert_no_feature_leakage`, commit-group disjointness assertions, temporal monotonicity assertions).

## Exact Reproduction Commands

### 1. Clone Real Open-Source Repositories (if not present in `data/real_repos/`)
```powershell
New-Item -ItemType Directory -Force -Path "data\real_repos" | Out-Null
git clone --depth 300 https://github.com/pytest-dev/pluggy.git data\real_repos\pluggy
git clone --depth 300 https://github.com/pallets/itsdangerous.git data\real_repos\itsdangerous
git clone --depth 250 https://github.com/pallets/click.git data\real_repos\click
```

### 2. Re-extract Real Differential Dataset (~14 minutes)
```powershell
$env:PYTHONPATH = "d:\reducate.ai\backend"
.\.venv\Scripts\python.exe -m swiggy_trace.real_data_extractor
```
Produces:
- `data/real_dataset/real_benchmark.jsonl`
- `data/real_dataset/dataset_provenance.json`

### 3. Re-run Real-Data Experiments & Decision Gate (~25 seconds)
```powershell
$env:PYTHONPATH = "d:\reducate.ai\backend"
.\.venv\Scripts\python.exe -m swiggy_trace.real_experiments
```
Produces:
- `ml_artifacts/real_evaluation_report.json`
- `ml_artifacts/real_trained_models.joblib`

### 4. Re-run Separated Synthetic Benchmark (~30 seconds)
```powershell
$env:PYTHONPATH = "d:\reducate.ai\backend"
.\.venv\Scripts\python.exe -m swiggy_trace.ml_pipeline
```
Produces:
- `ml_artifacts/evaluation_report.json`
- `ml_artifacts/trained_models.joblib`
