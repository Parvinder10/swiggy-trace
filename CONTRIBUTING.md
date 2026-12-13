# Contributing to SWIGGY TRACE

Thank you for your interest in contributing to SWIGGY TRACE.

## Engineering Principles

1. **Evidence Grounding**: Explanations, graph edges, and risk drivers must trace directly to parsed AST symbols, diff hunks, or retrieved source/test line numbers. Never fabricate dependencies or override deterministic findings.
2. **Real vs. Synthetic Separation**: Keep real open-source evaluation data (`data/real_dataset/`) strictly separated from synthetic demonstration data (`synthetic_repo/`, `scenarios.py`). Never present synthetic metrics as real-world generalization.
3. **Leakage Prevention**: All features in `backend/swiggy_trace/features.py` must be strictly pre-execution signals. Historical features at commit `t` must only aggregate outcomes from commits `< t`.
4. **Security & Sandboxing**: Never bypass `validate_repo_relative_path`, `validate_test_nodeids`, `sanitized_subprocess_env`, or the `APPROVE` human gate before test execution.

## Local Development Workflow

1. Create and activate the virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. Run the platform test suite and synthetic repo suite before submitting changes:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/
   cd synthetic_repo
   ..\.venv\Scripts\python.exe -m pytest
   ```
3. Build and check the frontend TypeScript types:
   ```powershell
   cd frontend
   npm install
   npm run build
   ```
4. Update relevant documentation in `docs/`, `research/`, or `benchmarks/` when modifying architecture, features, or evaluation protocols.
