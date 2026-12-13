"""API and end-to-end tests via FastAPI TestClient."""

from pathlib import Path

from fastapi.testclient import TestClient

from swiggy_trace.api import create_app
from swiggy_trace.config import ML_ARTIFACTS_DIR, SYNTHETIC_REPO_PATH


def _client(tmp_path: Path) -> TestClient:
    app = create_app(
        repo_root=SYNTHETIC_REPO_PATH,
        artifacts_dir=ML_ARTIFACTS_DIR,
        audit_dir=tmp_path / "api_audits",
    )
    return TestClient(app)


def test_health_scenarios_repo_and_ml_endpoints(tmp_path: Path):
    client = _client(tmp_path)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["is_synthetic_demo"] is True

    sc = client.get("/api/scenarios")
    assert sc.status_code == 200
    assert len(sc.json()["scenarios"]) >= 5

    tree = client.get("/api/repo/tree")
    assert tree.status_code == 200
    assert "services/pricing/calculator.py" in tree.json()["files"]

    # Path traversal blocked
    bad_file = client.get("/api/repo/file", params={"path": "../pyproject.toml"})
    assert bad_file.status_code == 400

    ml = client.get("/api/ml/report")
    assert ml.status_code == 200
    payload = ml.json()
    assert payload["synthetic_report"]["leakage_checks"]["pre_execution_features_only"] is True
    assert payload["real_report"]["dataset_source"] == "real_oss"
    assert payload["real_report"]["mixed_with_synthetic"] is False


def test_e2e_safe_refactor_analyze_and_execute(tmp_path: Path):
    client = _client(tmp_path)

    analyze_res = client.post(
        "/api/runs/analyze",
        json={"scenario_id": "delivery-safe-refactor", "model_name": "random_forest"},
    )
    assert analyze_res.status_code == 200
    run = analyze_res.json()
    assert run["current_stage"] == "APPROVE"
    run_id = run["run_id"]

    # Invalid nodeid rejected at approval gate
    bad_approve = client.post(
        f"/api/runs/{run_id}/approve",
        json={
            "approved_tests": ["tests/test_delivery.py; whoami"],
            "reviewer": "eng",
            "decision": "APPROVE",
            "notes": "",
        },
    )
    assert bad_approve.status_code == 400

    # Valid approval runs real sandbox pytest and passes
    ok_approve = client.post(
        f"/api/runs/{run_id}/approve",
        json={
            "approved_tests": [
                "tests/test_delivery.py::test_travel_minutes_increases_in_rain",
                "tests/test_delivery.py::test_estimate_total_eta_combines_prep_and_travel",
            ],
            "reviewer": "eng",
            "decision": "APPROVE",
            "notes": "Verified safe refactor",
        },
    )
    assert ok_approve.status_code == 200
    finished = ok_approve.json()
    assert finished["current_stage"] == "REPORT"
    assert finished["execution_report"]["exit_code"] == 0
    assert finished["execution_report"]["passed_count"] == 2
    assert finished["execution_report"]["failed_count"] == 0

    # Verify run retrieval
    get_res = client.get(f"/api/runs/{run_id}")
    assert get_res.status_code == 200
    assert get_res.json()["run_id"] == run_id
