# ADR-002: Mandatory Human Approval Gate and Ephemeral Sandbox Execution

- **Status:** Accepted
- **Date:** 2026-12-14

## Context
Automated code-change triage tools that execute tests directly against a working repository or accept arbitrary pytest command arguments risk corrupting local state, leaking environment secrets, or running unintended code.

## Decision
1. Split the agent state machine at Stage 7 (`APPROVE`): `INSPECT → PARSE → TRACE → RETRIEVE → SCORE → EXPLAIN` runs read-only and pauses with `approval_status = "PENDING"`.
2. Require explicit human approval via `POST /api/runs/{run_id}/approve` naming exact allowlisted nodeids before entering `EXECUTE`.
3. Execute `pytest` strictly inside an ephemeral `TemporaryDirectory` populated from `git archive <parent_sha>` (for real commits) or filtered copy, using `shell=False`, scrubbed environment variables (`sanitized_subprocess_env`), and a bounded timeout.

## Consequences
- Source repositories are never modified during analysis or execution.
- Rejected runs are locked permanently against execution in the persisted audit log.
