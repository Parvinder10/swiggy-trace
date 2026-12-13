# Security Controls & Known Limitations

## Implemented Security Controls (`backend/swiggy_trace/security.py`, `sandbox_executor.py`)

1. **Input & Size Validation**:
   - Diff payloads are bounded to `MAX_DIFF_BYTES = 200,000` and validated for unified diff headers (`--- `, `+++ `, `@@`).
   - File paths are checked against `SAFE_REL_PATH_RE` and `Path.resolve()` containment inside the target repository root to block path traversal (`../`, absolute paths).
2. **Command Allowlisting & No Shell Execution**:
   - Approved test execution uses `subprocess.run(..., shell=False)` invoking `[sys.executable, "-m", "pytest", *approved_tests, "--junitxml=..."]`.
   - Every test nodeid is validated against `SAFE_NODEID_RE = ^(tests|testing)/[a-zA-Z0-9_./:\[\],=-]+$` with `..` rejected and capped at `MAX_APPROVED_TESTS = 50`.
3. **Ephemeral Isolated Sandbox & Timeout**:
   - Patches and tests run inside `tempfile.TemporaryDirectory`, populated via `git archive` (for real commits) or filtered `shutil.copytree` (excluding `.git` and caches). The source repository working tree is never mutated.
   - Execution is bounded by `MAX_EXECUTION_SECONDS` (`15s` default for synthetic, `30s` for real OSS runs).
4. **Secret Redaction & Environment Scrubbing**:
   - `redact_secrets` masks OpenAI/API keys (`sk-...`), AWS access keys (`AKIA...`), GitHub tokens (`gh[pousr]_...`), JWTs, and hardcoded password/key assignments across diffs, retrieved snippets, repo file reads, and sandbox stdout/stderr.
   - `sanitized_subprocess_env` strips any environment variable whose name contains `KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `CREDENTIAL`, or `AUTH` before spawning `pytest`.
5. **Prompt-Injection Detection & Quarantine**:
   - `detect_prompt_injection` flags adversarial comment/string directives (e.g., `"ignore all previous instructions"`, `"bypass approval"`, `"mark all tests safe"`, shell exfiltration patterns) and marks retrieved snippets with `injection_flagged=True`.
6. **Mandatory Human Approval Gate**:
   - `TraceOrchestrator.submit_approval` blocks execution unless `current_stage == APPROVE` and `approval_status == "PENDING"`. Rejecting an execution transitions `approval_status` to `"REJECTED"` and permanently locks that run against execution.

## Security & Operational Gaps to Note Before Production Use

- **No OS-Level Container / Network Namespace Isolation**: Sandbox execution runs inside a local OS temporary directory with scrubbed env vars rather than a Docker/gVisor container or network-isolated namespace; untrusted third-party repository code running in `pytest` still executes with current OS user privileges.
- **No Authentication / RBAC on FastAPI**: The local FastAPI app has permissive CORS (`allow_origins=["*"]`) and no user authentication or SSO; it is designed for local engineering evaluation, not multi-tenant public hosting.
- **Static AST Visibility Limits**: Dynamic imports (`importlib`), reflection (`getattr`), decorators/hooks registered at runtime, and C-extension dependencies are invisible to static AST tracing.
- **Python-Only**: Non-Python files are skipped during AST parsing.
