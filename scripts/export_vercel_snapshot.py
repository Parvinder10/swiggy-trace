"""Export a pre-computed real + synthetic snapshot for static Vercel preview."""

import json
import tempfile
from pathlib import Path

from swiggy_trace.analytics import compute_historical_eda
from swiggy_trace.config import ML_ARTIFACTS_DIR, PROJECT_ROOT, SYNTHETIC_REPO_PATH
from swiggy_trace.ml_pipeline import load_or_train_ml_bundle
from swiggy_trace.mlops import get_mlops_overview
from swiggy_trace.models import AnalyzeRequest, ApprovalRequest
from swiggy_trace.orchestrator import TraceOrchestrator
from swiggy_trace.real_repo_registry import REAL_DATASET_DIR, get_registered_repos, list_repo_commits
from swiggy_trace.scenarios import list_curated_scenarios


def main() -> None:
    out_path = PROJECT_ROOT / "frontend" / "public" / "demo-snapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    repos = get_registered_repos()
    repo_list = [
        {
            "repo_id": r.repo_id,
            "display_name": r.display_name,
            "dataset_source": r.dataset_source,
            "license_name": r.license_name,
            "upstream_url": r.upstream_url,
            "source_subdir": r.source_subdir,
            "test_subdir": r.test_subdir,
            "rationale": r.rationale,
        }
        for r in repos.values()
    ]

    commits_by_repo = {}
    repo_trees = {}
    repo_files = {}
    skip_parts = {"__pycache__", ".pytest_cache", ".git", ".venv"}

    for rid, r in repos.items():
        if r.dataset_source == "real_oss":
            commits_by_repo[rid] = list_repo_commits(r, limit=35, source_only=True)
        files = []
        for p in sorted(r.path.rglob("*.py")):
            if any(part in skip_parts for part in p.parts):
                continue
            files.append(p.relative_to(r.path).as_posix())
        repo_trees[rid] = files[:120]
        sample_files = {}
        for rel in files[:6]:
            try:
                sample_files[rel] = (r.path / rel).read_text(encoding="utf-8", errors="replace")[:6000]
            except Exception:
                pass
        repo_files[rid] = sample_files

    _, synth_report = load_or_train_ml_bundle(SYNTHETIC_REPO_PATH, ML_ARTIFACTS_DIR)
    real_report = json.loads((ML_ARTIFACTS_DIR / "real_evaluation_report.json").read_text(encoding="utf-8"))
    real_prov = json.loads((REAL_DATASET_DIR / "dataset_provenance.json").read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory() as tmp:
        orch = TraceOrchestrator(
            repo_root=SYNTHETIC_REPO_PATH,
            artifacts_dir=ML_ARTIFACTS_DIR,
            audit_dir=Path(tmp),
        )
        captured_runs = []

        # 1. Real pluggy commit f75132c executed
        pluggy_commits = commits_by_repo.get("real-pluggy", [])
        if pluggy_commits:
            f75 = next((c for c in pluggy_commits if c["short_sha"] == "f75132c"), pluggy_commits[0])
            r1 = orch.start_analysis(
                AnalyzeRequest(repo_id="real-pluggy", commit_sha=f75["sha"], model_name="random_forest", collect_coverage=False)
            )
            rec1 = [p.test_nodeid for p in r1.predictions if p.recommended_for_run]
            captured_runs.append(
                orch.submit_approval(
                    r1.run_id,
                    ApprovalRequest(
                        approved_tests=rec1[:20],
                        reviewer="staff-engineer",
                        decision="APPROVE",
                        notes="Pre-captured real pluggy commit sandbox run",
                    ),
                ).model_dump()
            )

        # 2. Real itsdangerous commit executed
        its_commits = commits_by_repo.get("real-itsdangerous", [])
        if its_commits:
            ic = its_commits[0]
            ri = orch.start_analysis(
                AnalyzeRequest(repo_id="real-itsdangerous", commit_sha=ic["sha"], model_name="random_forest", collect_coverage=False)
            )
            reci = [p.test_nodeid for p in ri.predictions if p.recommended_for_run][:15]
            if reci:
                captured_runs.append(
                    orch.submit_approval(
                        ri.run_id,
                        ApprovalRequest(
                            approved_tests=reci,
                            reviewer="staff-engineer",
                            decision="APPROVE",
                            notes="Pre-captured real itsdangerous commit sandbox run",
                        ),
                    ).model_dump()
                )
            else:
                captured_runs.append(ri.model_dump())

        # 3. Real click commit (b55b5e2 or head) executed
        click_commits = commits_by_repo.get("real-click", [])
        if click_commits:
            cc = next((c for c in click_commits if c["short_sha"] == "b55b5e2"), click_commits[0])
            rc = orch.start_analysis(
                AnalyzeRequest(repo_id="real-click", commit_sha=cc["sha"], model_name="random_forest", collect_coverage=False)
            )
            recc = [p.test_nodeid for p in rc.predictions if p.recommended_for_run][:15]
            if recc:
                captured_runs.append(
                    orch.submit_approval(
                        rc.run_id,
                        ApprovalRequest(
                            approved_tests=recc,
                            reviewer="staff-engineer",
                            decision="APPROVE",
                            notes="Pre-captured real click commit sandbox run",
                        ),
                    ).model_dump()
                )
            else:
                captured_runs.append(rc.model_dump())

        # 4. Synthetic scenarios executed
        for sid in ("restaurants-surge-threshold", "delivery-fee-regression", "pricing-coupon-threshold", "delivery-safe-refactor"):
            rs = orch.start_analysis(
                AnalyzeRequest(
                    repo_id="synthetic-swiggy-demo",
                    scenario_id=sid,
                    model_name="random_forest",
                )
            )
            recs = [p.test_nodeid for p in rs.predictions if p.recommended_for_run]
            if recs:
                captured_runs.append(
                    orch.submit_approval(
                        rs.run_id,
                        ApprovalRequest(
                            approved_tests=recs,
                            reviewer="staff-engineer",
                            decision="APPROVE",
                            notes=f"Pre-captured synthetic {sid} run",
                        ),
                    ).model_dump()
                )
            else:
                captured_runs.append(rs.model_dump())

        mlops_snapshot = get_mlops_overview(artifacts_dir=ML_ARTIFACTS_DIR, audit_dir=Path(tmp))

    payload = {
        "repositories": repo_list,
        "commitsByRepo": commits_by_repo,
        "scenarios": list_curated_scenarios(SYNTHETIC_REPO_PATH),
        "runs": captured_runs,
        "mlReport": {
            "real_report": real_report,
            "real_provenance": real_prov,
            "synthetic_report": synth_report,
        },
        "repoTrees": repo_trees,
        "repoFiles": repo_files,
        "historicalEda": compute_historical_eda(),
        "mlopsOverview": mlops_snapshot,
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
