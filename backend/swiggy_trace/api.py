"""FastAPI application exposing real OSS & synthetic Git analysis, provenance, and ML validation."""

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from swiggy_trace.ai_agent import get_provider_status
from swiggy_trace.analytics import compute_historical_eda
from swiggy_trace.config import AUDIT_LOG_DIR, FRONTEND_DIST_DIR, ML_ARTIFACTS_DIR, SYNTHETIC_REPO_PATH
from swiggy_trace.ml_pipeline import load_or_train_ml_bundle, run_full_ml_experiment
from swiggy_trace.mlops import get_mlops_overview, record_experiment_run
from swiggy_trace.models import (
    AnalysisRun,
    AnalyzeRequest,
    ApprovalRequest,
    RegisterRepoRequest,
    RemediationApprovalRequest,
)
from swiggy_trace.orchestrator import TraceOrchestrator
from swiggy_trace.real_experiments import run_real_experiments
from swiggy_trace.real_repo_registry import (
    REAL_DATASET_DIR,
    get_registered_repos,
    get_repo_descriptor,
    list_repo_commits,
    register_local_repo,
)
from swiggy_trace.scenarios import list_curated_scenarios
from swiggy_trace.security import redact_secrets, validate_repo_relative_path


def create_app(
    repo_root: Path = SYNTHETIC_REPO_PATH,
    artifacts_dir: Path = ML_ARTIFACTS_DIR,
    audit_dir: Path | None = None,
) -> FastAPI:
    app = FastAPI(
        title="SWIGGY TRACE API",
        version="0.2.0",
        description="Evidence-grounded code-change impact and regression-test intelligence (Real OSS + Synthetic Demo).",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    orchestrator = (
        TraceOrchestrator(repo_root=repo_root, artifacts_dir=artifacts_dir, audit_dir=audit_dir)
        if audit_dir is not None
        else TraceOrchestrator(repo_root=repo_root, artifacts_dir=artifacts_dir)
    )

    @app.get("/api/health")
    def health() -> Dict[str, Any]:
        repos = get_registered_repos()
        return {
            "status": "ok",
            "platform": "SWIGGY TRACE",
            "is_synthetic_demo": True,
            "synthetic_repo_exists": repo_root.exists(),
            "real_oss_repos_available": [
                r.repo_id for r in repos.values() if r.dataset_source == "real_oss"
            ],
        }

    @app.get("/api/repos")
    def get_repos() -> Dict[str, Any]:
        repos = get_registered_repos()
        return {
            "repositories": [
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
        }

    @app.get("/api/repos/{repo_id}/commits")
    def get_repo_commits(repo_id: str, limit: int = Query(30, ge=1, le=100)) -> Dict[str, Any]:
        try:
            repo = get_repo_descriptor(repo_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        commits = list_repo_commits(repo, limit=limit, source_only=True)
        return {
            "repo_id": repo.repo_id,
            "dataset_source": repo.dataset_source,
            "commits": commits,
        }

    @app.get("/api/scenarios")
    def get_scenarios() -> Dict[str, Any]:
        return {
            "is_synthetic": True,
            "scenarios": list_curated_scenarios(repo_root),
        }

    @app.get("/api/repo/tree")
    def get_repo_tree(repo_id: str = Query("synthetic-swiggy-demo")) -> Dict[str, Any]:
        try:
            repo = get_repo_descriptor(repo_id)
            target_root = repo_root if repo_id == "synthetic-swiggy-demo" else repo.path
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        files: List[str] = []
        skip_parts = {"__pycache__", ".pytest_cache", ".git", ".venv"}
        for p in sorted(target_root.rglob("*.py")):
            if any(part in skip_parts for part in p.parts):
                continue
            files.append(p.relative_to(target_root).as_posix())
        return {"repo_id": repo_id, "dataset_source": repo.dataset_source, "files": files}

    @app.get("/api/repo/file")
    def get_repo_file(
        path: str = Query(..., min_length=1), repo_id: str = Query("synthetic-swiggy-demo")
    ) -> Dict[str, Any]:
        try:
            repo = get_repo_descriptor(repo_id)
            target_root = repo_root if repo_id == "synthetic-swiggy-demo" else repo.path
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        if not validate_repo_relative_path(path, target_root):
            raise HTTPException(status_code=400, detail="Invalid or unsafe repository path.")
        target = target_root / path
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="File not found in repository.")
        content = target.read_text(encoding="utf-8", errors="replace")
        masked, findings = redact_secrets(content)
        return {"repo_id": repo_id, "path": path, "content": masked, "secrets_redacted": len(findings)}

    @app.get("/api/ml/report")
    def get_ml_report() -> Dict[str, Any]:
        """Return separated real-OSS evaluation report and synthetic demo evaluation report."""
        _, synth_report = load_or_train_ml_bundle(repo_root, artifacts_dir)
        real_report_path = artifacts_dir / "real_evaluation_report.json"
        prov_path = REAL_DATASET_DIR / "dataset_provenance.json"
        real_report = (
            json.loads(real_report_path.read_text(encoding="utf-8"))
            if real_report_path.exists()
            else None
        )
        real_provenance = (
            json.loads(prov_path.read_text(encoding="utf-8")) if prov_path.exists() else None
        )
        return {
            "real_report": real_report,
            "real_provenance": real_provenance,
            "synthetic_report": synth_report,
        }

    @app.get("/api/analytics/eda")
    def get_analytics_eda() -> Dict[str, Any]:
        return compute_historical_eda()

    @app.get("/api/mlops/overview")
    def get_mlops_status() -> Dict[str, Any]:
        effective_audit = audit_dir if audit_dir is not None else AUDIT_LOG_DIR
        return get_mlops_overview(artifacts_dir=artifacts_dir, audit_dir=effective_audit)

    @app.post("/api/ml/retrain")
    def retrain_ml(x_admin_token: Optional[str] = Header(default=None)) -> Dict[str, Any]:
        expected = os.environ.get("SWIGGY_TRACE_ADMIN_TOKEN")
        if expected and x_admin_token != expected:
            raise HTTPException(status_code=403, detail="Invalid or missing X-Admin-Token.")
        if os.environ.get("VERCEL") and not expected:
            raise HTTPException(status_code=403, detail="Retraining disabled in hosted environment without SWIGGY_TRACE_ADMIN_TOKEN.")
        synth = run_full_ml_experiment(repo_root=repo_root, artifacts_dir=artifacts_dir)
        real = (
            run_real_experiments(artifacts_dir=artifacts_dir)
            if (REAL_DATASET_DIR / "real_benchmark.jsonl").exists()
            else None
        )
        return {"real_report": real, "synthetic_report": synth}

    @app.post("/api/runs/analyze", response_model=AnalysisRun)
    def analyze_change(req: AnalyzeRequest) -> AnalysisRun:
        try:
            return orchestrator.start_analysis(req)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/runs", response_model=List[AnalysisRun])
    def list_runs() -> List[AnalysisRun]:
        return orchestrator.list_runs()

    @app.get("/api/runs/{run_id}", response_model=AnalysisRun)
    def get_run(run_id: str) -> AnalysisRun:
        run = orchestrator.get_run(run_id)
        if not run:
            raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
        return run

    @app.get("/api/agent/providers")
    def get_agent_providers() -> Dict[str, Any]:
        return get_provider_status()

    @app.post("/api/repos/register")
    def register_repo(req: RegisterRepoRequest) -> Dict[str, Any]:
        try:
            desc = register_local_repo(
                repo_id=req.repo_id,
                repo_path=Path(req.path),
                display_name=req.display_name,
                source_subdir=req.source_subdir,
                test_subdir=req.test_subdir,
                license_name=req.license_name,
            )
            return {
                "repo_id": desc.repo_id,
                "display_name": desc.display_name,
                "dataset_source": desc.dataset_source,
                "license_name": desc.license_name,
                "source_subdir": desc.source_subdir,
                "test_subdir": desc.test_subdir,
            }
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/approve", response_model=AnalysisRun)
    def approve_run(run_id: str, approval: ApprovalRequest) -> AnalysisRun:
        try:
            return orchestrator.submit_approval(run_id, approval)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/runs/{run_id}/remediation/approve", response_model=AnalysisRun)
    def approve_remediation(run_id: str, approval: RemediationApprovalRequest) -> AnalysisRun:
        try:
            return orchestrator.submit_remediation_approval(run_id, approval)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if FRONTEND_DIST_DIR.exists():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/")
        def serve_index() -> FileResponse:
            return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))

    return app


app = create_app()
