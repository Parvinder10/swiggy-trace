"""Tests for real-data ingestion, label quality, real-vs-synthetic separation, and Phase 8 Decision Gate."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from swiggy_trace.api import create_app
from swiggy_trace.config import ML_ARTIFACTS_DIR, SYNTHETIC_REPO_PATH
from swiggy_trace.real_experiments import load_real_rows
from swiggy_trace.real_repo_registry import REAL_DATASET_DIR, get_registered_repos, list_repo_commits


def test_real_repos_and_provenance_integrity():
    repos = get_registered_repos()
    assert "synthetic-swiggy-demo" in repos
    assert repos["synthetic-swiggy-demo"].dataset_source == "synthetic"
    if "real-pluggy" in repos:
        assert repos["real-pluggy"].dataset_source == "real_oss"

    rows = load_real_rows(REAL_DATASET_DIR / "real_benchmark.jsonl")
    assert len(rows) >= 10000
    assert all(r.label_fail in (0, 1) for r in rows)

    report = json.loads((ML_ARTIFACTS_DIR / "real_evaluation_report.json").read_text(encoding="utf-8"))
    assert report["dataset_source"] == "real_oss"
    assert report["mixed_with_synthetic"] is False
    assert all(report["leakage_checks"].values())
    assert report["dataset_summary"]["zero_missing_values"] is True
    assert report["decision_gate"]["ml_validation_status"] in (
        "EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE",
        "VALIDATED_REAL_DATA",
    )


def test_e2e_real_pluggy_commit_trace_and_sandbox_execution(tmp_path: Path):
    repos = get_registered_repos()
    if "real-pluggy" not in repos:
        pytest.skip("Local clone data/real_repos/pluggy not present in clean checkout.")
    app = create_app(
        repo_root=SYNTHETIC_REPO_PATH,
        artifacts_dir=ML_ARTIFACTS_DIR,
        audit_dir=tmp_path / "real_api_audits",
    )
    client = TestClient(app)

    repos_res = client.get("/api/repos")
    assert repos_res.status_code == 200
    repo_ids = [r["repo_id"] for r in repos_res.json()["repositories"]]
    assert "real-pluggy" in repo_ids

    commits_res = client.get("/api/repos/real-pluggy/commits", params={"limit": 40})
    assert commits_res.status_code == 200
    commits = commits_res.json()["commits"]
    target = next((c for c in commits if c["short_sha"] == "f75132c"), commits[0])

    # Analyze real pluggy commit f75132c ("Keep trace output str-based")
    analyze_res = client.post(
        "/api/runs/analyze",
        json={
            "repo_id": "real-pluggy",
            "commit_sha": target["sha"],
            "model_name": "random_forest",
        },
    )
    assert analyze_res.status_code == 200
    run = analyze_res.json()
    assert run["dataset_source"] == "real_oss"
    assert run["is_synthetic_demo"] is False
    assert run["primary_scoring_basis"] == "deterministic_core"
    assert run["current_stage"] == "APPROVE"
    assert run["parent_sha"] is not None

    recommended = [p["test_nodeid"] for p in run["predictions"] if p["recommended_for_run"]]
    assert len(recommended) >= 1

    # Approve up to 15 recommended tests and verify real pytest catches regression on parent+src_diff
    approve_res = client.post(
        f"/api/runs/{run['run_id']}/approve",
        json={
            "approved_tests": recommended[:15],
            "reviewer": "sre-reviewer",
            "decision": "APPROVE",
            "notes": "Verify real pluggy commit against parent snapshot",
        },
    )
    assert approve_res.status_code == 200
    done = approve_res.json()
    assert done["current_stage"] == "REPORT"
    assert done["execution_report"]["executed"] is True
    assert done["execution_report"]["total_executed"] >= 1
    if target["short_sha"] == "f75132c":
        assert done["execution_report"]["failed_count"] >= 1
