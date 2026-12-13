# Problem Statement & Use Cases

## The Problem
When engineers modify shared business logic, configuration constants, or cross-module helpers in a multi-module or microservices codebase:
1. **Changed-file-only test selection misses transitive regressions**: Modifying a threshold or return format in one module frequently breaks callers or integration tests in downstream modules that never touch the changed file directly.
2. **Running full test suites on every local edit is slow or noisy**: Full suites across large repositories (e.g., `pallets/click` with 2,597 test cases) add latency during iterative development.
3. **Opaque "black-box" risk scores lack engineering trust**: Without verbatim source/test citations and traceable call paths, engineers cannot verify *why* a test is flagged or safely decide which subset to run before merging.
4. **Unchecked automated test execution is unsafe**: Executing untrusted diffs or unvalidated test nodeids directly in a working repository risks workspace corruption, secret leakage, or command injection.

## Core Use Cases Supported Today

### 1. Real Open-Source Commit Impact Analysis
- **Workflow**: Select a registered real Git repository (`pytest-dev/pluggy`, `pallets/itsdangerous`, or `pallets/click`) and a historical commit, or paste a custom unified diff.
- **Outcome**: SWIGGY TRACE extracts the diff against its parent commit `P`, parses `P`'s Python AST, traces impacted callers and tests, retrieves exact line-cited snippets (`file:Lstart-Lend`), ranks affected tests via the deterministic AST dependency core, and lets an engineer approve and run a bounded subset inside an isolated `git archive` sandbox.
- **Verified Example**: On `pytest-dev/pluggy` commit `f75132c` (*"Keep trace output str-based"*), deterministic AST tracing flagged `14` HIGH-risk tests across `testing/test_tracer.py` and `testing/test_pluginmanager.py`; sandbox execution against `P + src_diff` caught `7` real failing testcases (`Exit 1`, `0.72s` pytest runtime).

### 2. Synthetic Cross-Service Impact Demonstration
- **Workflow**: Select the synthetic 6-service food-delivery repository (`orders`, `payments`, `restaurants`, `pricing`, `delivery`, `notifications`) and run one of 5 curated scenarios (e.g., `restaurants-surge-threshold`, `pricing-coupon-threshold`, `delivery-safe-refactor`).
- **Outcome**: Demonstrates multi-hop cross-service blast radius (e.g., `SURGE_LOAD_THRESHOLD` in `restaurants/catalog.py` → `delivery/dispatch.py` & `pricing/calculator.py` → `orders/orchestrator.py` → `test_integration_checkout.py`) and safe-refactor verification.

### 3. Reproducible Regression Research & Ablation Auditing
- **Workflow**: Run `real_data_extractor.py` and `real_experiments.py` to benchmark changed-file-only, deterministic AST dependency, historical failure-rate, hybrid, and ML baselines under strict temporal and leave-one-repo-out splits without synthetic contamination.
