# Setup, Verification & Local Deployment

## Prerequisites
- **Python**: 3.11+ (verified on Python 3.14.10 on Windows)
- **Node.js & npm**: Node 20+ (verified on Node v20.20.2, npm 10.8.2)
- **Git**: 2.30+ (verified on Git 2.53.0)

## 1. Install Backend & ML Dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```
*(If running `pallets/itsdangerous` real-data extraction, also install `freezegun`: `.\.venv\Scripts\python.exe -m pip install freezegun`.)*

## 2. Build Frontend Assets
```powershell
cd frontend
npm install
npm run build
cd ..
```
This compiles TypeScript (`tsc`) and outputs static assets into `frontend/dist/`, which FastAPI serves automatically at `/`.

## 3. Run Test Suites
```powershell
# Platform unit, integration, security, ML, and API E2E tests (16 tests)
.\.venv\Scripts\python.exe -m pytest tests/

# Synthetic 6-service microservices repo tests (31 tests)
cd synthetic_repo
..\.venv\Scripts\python.exe -m pytest
cd ..
```

## 4. Reproduce ML Benchmarks (Optional — Artifacts Included)
Pre-computed artifacts exist in `ml_artifacts/` and `data/real_dataset/`. To re-run from scratch:
```powershell
$env:PYTHONPATH = "d:\reducate.ai\backend"

# Optional: re-clone OSS repositories into data/real_repos/ if absent
# git clone --depth 300 https://github.com/pytest-dev/pluggy.git data/real_repos/pluggy
# git clone --depth 300 https://github.com/pallets/itsdangerous.git data/real_repos/itsdangerous
# git clone --depth 250 https://github.com/pallets/click.git data/real_repos/click

# Re-extract differential real OSS labels (~14 mins across 77 commits)
.\.venv\Scripts\python.exe -m swiggy_trace.real_data_extractor

# Re-run leakage-safe real-data experiments & Decision Gate (~25s)
.\.venv\Scripts\python.exe -m swiggy_trace.real_experiments

# Re-run separated synthetic benchmark (~30s)
.\.venv\Scripts\python.exe -m swiggy_trace.ml_pipeline
```

## 5. Run the Live Application
```powershell
$env:PYTHONPATH = "d:\reducate.ai\backend"
.\.venv\Scripts\python.exe -m uvicorn swiggy_trace.api:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in your browser.
