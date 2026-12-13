"""Tests for P1 pytest-cov coverage fusion, test proposal, P2 AI agent, P4 security, and P5 remediation."""

import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from swiggy_trace.ai_agent import get_provider_status, validate_agent_grounding
from swiggy_trace.api import create_app
from swiggy_trace.config import ML_ARTIFACTS_DIR, SYNTHETIC_REPO_PATH
from swiggy_trace.coverage_analyzer import compute_static_runtime_fusion_score
from swiggy_trace.git_diff import parse_unified_diff
from swiggy_trace.models import AnalyzeRequest, ApprovalRequest, RemediationApprovalRequest
from swiggy_trace.orchestrator import TraceOrchestrator
from swiggy_trace.sandbox_executor import apply_unified_diff_in_directory
from swiggy_trace.security import validate_repo_relative_path


def test_p1_coverage_fusion_and_test_proposals(tmp_path: Path):
    orch = TraceOrchestrator(
        repo_root=SYNTHETIC_REPO_PATH,
        artifacts_dir=ML_ARTIFACTS_DIR,
        audit_dir=tmp_path / "cov_audits",
    )
    run = orch.start_analysis(
        AnalyzeRequest(
            scenario_id="delivery-fee-regression",
            model_name="random_forest",
            collect_coverage=True,
            agent_provider="deterministic_fallback",
        )
    )
    assert run.coverage_summary is not None
    assert run.coverage_summary.collected is True
    assert run.coverage_summary.total_changed_lines_checked >= 1
    assert any(p.runtime_coverage_hit for p in run.predictions)
    assert len(run.proposed_tests) >= 1
    assert all(pt.syntax_valid for pt in run.proposed_tests)

    # Static+runtime fusion must elevate score when runtime_covered_lines > 0
    boosted = compute_static_runtime_fusion_score(0.04, runtime_covered_lines=3, total_changed_lines=3)
    assert boosted >= 0.80


def test_p2_agent_grounding_and_p5_remediation_sandbox_verification(tmp_path: Path):
    ok, warns = validate_agent_grounding(
        "Impacted services/pricing/calculator.py and tests/test_pricing.py.",
        {"services/pricing/calculator.py", "tests/test_pricing.py"},
    )
    assert ok is True
    assert warns == []

    bad_ok, bad_warns = validate_agent_grounding(
        "Check invented/ghost_module.py for details.",
        {"services/pricing/calculator.py"},
    )
    assert bad_ok is False
    assert len(bad_warns) >= 1

    status = get_provider_status()
    assert status["deterministic_fallback_available"] is True

    # Full P5 loop: delivery-fee-regression -> fail in sandbox -> propose remediation -> approve -> pass!
    orch = TraceOrchestrator(
        repo_root=SYNTHETIC_REPO_PATH,
        artifacts_dir=ML_ARTIFACTS_DIR,
        audit_dir=tmp_path / "p5_audits",
    )
    run = orch.start_analysis(
        AnalyzeRequest(scenario_id="delivery-fee-regression", collect_coverage=True)
    )
    assert run.agent_analysis is not None
    assert run.agent_analysis.grounding_verified is True

    rec = [p.test_nodeid for p in run.predictions if p.recommended_for_run]
    executed = orch.submit_approval(
        run.run_id,
        ApprovalRequest(approved_tests=rec, reviewer="qa-lead", decision="APPROVE", notes="Run P5 demo"),
    )
    assert executed.execution_report is not None
    assert executed.execution_report.failed_count >= 1
    assert executed.agent_analysis is not None
    assert executed.agent_analysis.failure_root_cause is not None
    assert executed.agent_analysis.proposed_remediation is not None
    assert executed.agent_analysis.proposed_remediation.approval_status == "PENDING_REVIEW"

    # Human approves remediation -> isolated sandbox verifies all tests return to green
    remediated = orch.submit_remediation_approval(
        run.run_id,
        RemediationApprovalRequest(
            decision="APPROVE",
            reviewer="staff-eng",
            notes="Verify inverse remediation patch in sandbox",
        ),
    )
    rem = remediated.agent_analysis.proposed_remediation  # type: ignore[union-attr]
    assert rem is not None
    assert rem.approval_status == "APPROVED_VERIFIED"
    assert rem.verification_report is not None
    assert rem.verification_report.exit_code == 0
    assert rem.verification_report.failed_count == 0


def test_p4_security_sibling_prefix_and_new_deleted_file_diffs(tmp_path: Path):
    repo_dir = tmp_path / "repo"
    evil_dir = tmp_path / "repo_evil"
    repo_dir.mkdir()
    evil_dir.mkdir()
    (evil_dir / "secret.py").write_text("x = 1\n", encoding="utf-8")

    assert validate_repo_relative_path("../repo_evil/secret.py", repo_dir) is False
    assert validate_repo_relative_path("a\\b.py", repo_dir) is False
    assert validate_repo_relative_path("a\x00b.py", repo_dir) is False

    # Added and deleted files in unified diff apply cleanly in sandbox
    (repo_dir / "old_mod.py").write_text("x = 1\n", encoding="utf-8")
    diff = """diff --git a/new_mod.py b/new_mod.py
--- /dev/null
+++ b/new_mod.py
@@ -0,0 +1,2 @@
+def added_fn():
+    return 42
diff --git a/old_mod.py b/old_mod.py
--- a/old_mod.py
+++ /dev/null
@@ -1,1 +0,0 @@
-x = 1
"""
    fcs = parse_unified_diff(diff, repo_root=repo_dir)
    assert [fc.change_type for fc in fcs] == ["added", "deleted"]
    apply_unified_diff_in_directory(diff, repo_dir)
    assert (repo_dir / "new_mod.py").exists()
    assert not (repo_dir / "old_mod.py").exists()


def test_api_register_local_git_repo_and_agent_providers(tmp_path: Path):
    local_git = tmp_path / "sample_git_repo"
    (local_git / "src").mkdir(parents=True)
    (local_git / "tests").mkdir(parents=True)
    (local_git / "src" / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (local_git / "tests" / "test_calc.py").write_text(
        "from src.calc import add\n\ndef test_add():\n    assert add(1, 2) == 3\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init"], cwd=str(local_git), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(local_git), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(local_git), check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=str(local_git), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(local_git), check=True, capture_output=True)

    app = create_app(repo_root=SYNTHETIC_REPO_PATH, artifacts_dir=ML_ARTIFACTS_DIR, audit_dir=tmp_path / "api_aud")
    client = TestClient(app)

    prov = client.get("/api/agent/providers")
    assert prov.status_code == 200
    assert prov.json()["deterministic_fallback_available"] is True

    reg = client.post(
        "/api/repos/register",
        json={"repo_id": "local-sample-git", "path": str(local_git), "source_subdir": "src", "test_subdir": "tests"},
    )
    assert reg.status_code == 200
    assert reg.json()["repo_id"] == "local-sample-git"


def test_ollama_and_openai_provider_grounding_and_fallback(tmp_path: Path, monkeypatch):
    import json
    from types import SimpleNamespace
    import swiggy_trace.ai_agent as ai_agent

    orch = TraceOrchestrator(
        repo_root=SYNTHETIC_REPO_PATH,
        artifacts_dir=ML_ARTIFACTS_DIR,
        audit_dir=tmp_path / "llm_audits",
    )
    run = orch.start_analysis(
        AnalyzeRequest(scenario_id="delivery-safe-refactor", collect_coverage=False)
    )

    # 1. Mock healthy Ollama returning a grounded JSON response
    monkeypatch.setattr(ai_agent.OllamaProvider, "is_available", lambda self: True)
    monkeypatch.setattr(
        "httpx.post",
        lambda url, json=None, headers=None, timeout=None: SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {
                "message": {
                    "content": '{"executive_summary": "Verified services/delivery/dispatch.py refactor.", "failure_root_cause": null, "recommended_actions": ["Run delivery unit tests"]}'
                }
            },
        ),
    )
    ol_res = ai_agent.run_agent_analysis(run, preferred_provider="ollama")
    assert ol_res.provider_used == "ollama"
    assert ol_res.used_external_llm is True
    assert ol_res.grounding_verified is True

    # 2. Mock OpenAI-compatible returning a hallucinated file -> grounding check catches & falls back safely
    monkeypatch.setattr(ai_agent.OpenAICompatibleProvider, "is_available", lambda self: True)
    monkeypatch.setattr(
        "httpx.post",
        lambda url, json=None, headers=None, timeout=None: SimpleNamespace(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {
                "choices": [
                    {
                        "message": {
                            "content": '{"executive_summary": "Check hallucinated/fake_service.py.", "failure_root_cause": null, "recommended_actions": []}'
                        }
                    }
                ]
            },
        ),
    )
    oa_res = ai_agent.run_agent_analysis(run, preferred_provider="openai_compatible")
    assert oa_res.provider_used == "openai_compatible"
    assert oa_res.grounding_verified is False
    assert any("fake_service.py" in w for w in oa_res.grounding_warnings)
    assert "fake_service.py" not in oa_res.executive_summary
