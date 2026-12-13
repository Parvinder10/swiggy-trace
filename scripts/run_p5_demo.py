"""Reproducible P5 End-to-End Flagship Demonstration on synthetic_repo (delivery fee + controlled regression + remediation)."""

import json
import subprocess
import tempfile
from pathlib import Path

from swiggy_trace.config import ML_ARTIFACTS_DIR, PROJECT_ROOT, SYNTHETIC_REPO_PATH
from swiggy_trace.models import AnalyzeRequest, ApprovalRequest, RemediationApprovalRequest
from swiggy_trace.orchestrator import TraceOrchestrator
from swiggy_trace.real_repo_registry import register_local_repo
from swiggy_trace.sandbox_executor import copy_repo_to_sandbox


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="swiggy_trace_p5_demo_") as tmp:
        tmp_path = Path(tmp)
        demo_repo = tmp_path / "synthetic_git_demo"
        copy_repo_to_sandbox(SYNTHETIC_REPO_PATH, demo_repo)

        # Initialize a clean local Git repo on branch 'main'
        subprocess.run(["git", "init", "-b", "main"], cwd=str(demo_repo), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "demo@swiggy-trace.local"], cwd=str(demo_repo), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "SWIGGY TRACE Demo"], cwd=str(demo_repo), check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=str(demo_repo), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "baseline synthetic delivery repo"], cwd=str(demo_repo), check=True, capture_output=True)

        # Create a separate branch with a controlled delivery fee regression
        subprocess.run(["git", "checkout", "-b", "feat/delivery-fee-regression"], cwd=str(demo_repo), check=True, capture_output=True)
        calc_path = demo_repo / "services" / "pricing" / "calculator.py"
        orig = calc_path.read_text(encoding="utf-8")
        mutated = orig.replace(
            "    if item_total_paise >= FREE_DELIVERY_THRESHOLD_PAISE and distance_km <= 5.0:\n        return 0\n    extra_km = max(0.0, distance_km - 3.0)\n    extra_fee = int(round(extra_km * 600))",
            "    if item_total_paise >= FREE_DELIVERY_THRESHOLD_PAISE and distance_km <= 3.5:\n        return 0\n    extra_km = max(0.0, distance_km - 2.0)\n    extra_fee = int(round(extra_km * 800))",
        )
        assert orig != mutated, "Failed to apply delivery fee edit"
        calc_path.write_text(mutated, encoding="utf-8")
        subprocess.run(["git", "add", "services/pricing/calculator.py"], cwd=str(demo_repo), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "feat(pricing): alter delivery fee tiers (controlled regression)"], cwd=str(demo_repo), check=True, capture_output=True)

        head_sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=str(demo_repo), check=True, capture_output=True, text=True
        ).stdout.strip()

        register_local_repo(
            repo_id="p5-delivery-demo",
            repo_path=demo_repo,
            display_name="Synthetic Delivery Demo (Git Branch)",
            source_subdir="services",
            test_subdir="tests",
            license_name="Synthetic Demo Only",
        )

        orch = TraceOrchestrator(
            repo_root=SYNTHETIC_REPO_PATH,
            artifacts_dir=ML_ARTIFACTS_DIR,
            audit_dir=tmp_path / "audits",
        )

        # Steps 1-5: Analyze branch commit (AST + pytest-cov fusion + AI agent + proposed test)
        run = orch.start_analysis(
            AnalyzeRequest(
                repo_id="p5-delivery-demo",
                commit_sha=head_sha,
                model_name="random_forest",
                collect_coverage=True,
                agent_provider="auto",
            )
        )

        # Steps 6-7: Human approval & bounded sandbox execution
        recommended = [p.test_nodeid for p in run.predictions if p.recommended_for_run]
        executed = orch.submit_approval(
            run.run_id,
            ApprovalRequest(
                approved_tests=recommended,
                reviewer="principal-engineer",
                decision="APPROVE",
                notes="P5 delivery-fee regression verification",
            ),
        )

        # Steps 8-10: Detect failure, preview remediation, approve remediation, re-run to green
        remediated = orch.submit_remediation_approval(
            run.run_id,
            RemediationApprovalRequest(
                decision="APPROVE",
                reviewer="principal-engineer",
                notes="Approve remediation patch and verify in isolated sandbox",
            ),
        )

        rem = remediated.agent_analysis.proposed_remediation  # type: ignore[union-attr]
        summary = {
            "branch": "feat/delivery-fee-regression",
            "commit_sha": head_sha[:8],
            "changed_symbols": [s for fc in remediated.file_changes for s in fc.changed_symbols],
            "coverage_pct": remediated.coverage_summary.changed_line_coverage_pct if remediated.coverage_summary else None,
            "recommended_tests_count": len(recommended),
            "proposed_tests_count": len(remediated.proposed_tests),
            "initial_sandbox_exit_code": executed.execution_report.exit_code if executed.execution_report else None,
            "initial_sandbox_failures": executed.execution_report.failed_count if executed.execution_report else None,
            "agent_provider": remediated.agent_analysis.provider_used if remediated.agent_analysis else None,
            "failure_root_cause": remediated.agent_analysis.failure_root_cause if remediated.agent_analysis else None,
            "remediation_status": rem.approval_status if rem else None,
            "remediation_exit_code": rem.verification_report.exit_code if rem and rem.verification_report else None,
            "remediation_passed": rem.verification_report.passed_count if rem and rem.verification_report else None,
            "remediation_failed": rem.verification_report.failed_count if rem and rem.verification_report else None,
        }
        out_path = PROJECT_ROOT / "deliverables" / "p5_demo_report.json"
        out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
