"""Tests for historical EDA, graph structural metrics, SHAP explainability, and MLOps tracking."""

from pathlib import Path

from fastapi.testclient import TestClient

from swiggy_trace.analytics import compute_historical_eda
from swiggy_trace.api import create_app
from swiggy_trace.config import ML_ARTIFACTS_DIR, SYNTHETIC_REPO_PATH
from swiggy_trace.mlops import get_mlops_overview, get_version_manifest
from swiggy_trace.models import AnalyzeRequest, ApprovalRequest
from swiggy_trace.orchestrator import TraceOrchestrator


def test_historical_eda_and_graph_metrics_and_shap(tmp_path: Path):
    eda = compute_historical_eda()
    assert eda["available"] is True
    assert eda["total_commits"] == 77
    assert eda["total_pairs"] == 12588
    assert eda["class_imbalance"]["positives"] == 24
    assert eda["class_imbalance"]["imbalance_ratio"] > 500.0
    assert len(eda["repository_reliability"]) == 3

    orch = TraceOrchestrator(
        repo_root=SYNTHETIC_REPO_PATH,
        artifacts_dir=ML_ARTIFACTS_DIR,
        audit_dir=tmp_path / "ds_audits",
    )
    run = orch.start_analysis(
        AnalyzeRequest(scenario_id="restaurants-surge-threshold", model_name="random_forest", collect_coverage=False)
    )
    top = run.predictions[0]
    assert top.graph_metrics is not None
    assert top.graph_metrics.changed_symbol_fan_out >= 1
    assert top.graph_metrics.affected_subgraph_size >= 1
    assert top.shap_method == "shap.TreeExplainer"
    assert top.shap_base_value is not None
    assert len(top.feature_attributions) == 5

    # Execute and verify MLOps feedback loop records prediction-vs-actual outcomes
    rec = [p.test_nodeid for p in run.predictions if p.recommended_for_run]
    orch.submit_approval(
        run.run_id,
        ApprovalRequest(approved_tests=rec, reviewer="ds-lead", decision="APPROVE", notes="Verify feedback"),
    )
    overview = get_mlops_overview(artifacts_dir=ML_ARTIFACTS_DIR, audit_dir=tmp_path / "ds_audits")
    assert overview["prediction_vs_actual"]["total_verified_outcomes"] == len(rec)
    assert overview["drift_monitoring"]["status"] == "INSUFFICIENT_OBSERVATIONS"


def test_mlops_manifest_and_api_endpoints(tmp_path: Path):
    manifest = get_version_manifest(artifacts_dir=ML_ARTIFACTS_DIR)
    assert manifest["real_benchmark_jsonl"]["exists"] is True
    assert manifest["real_benchmark_jsonl"]["sha256_16"] is not None

    app = create_app(
        repo_root=SYNTHETIC_REPO_PATH,
        artifacts_dir=ML_ARTIFACTS_DIR,
        audit_dir=tmp_path / "api_ds_audits",
    )
    client = TestClient(app)

    eda_res = client.get("/api/analytics/eda")
    assert eda_res.status_code == 200
    assert eda_res.json()["total_pairs"] == 12588

    mlops_res = client.get("/api/mlops/overview")
    assert mlops_res.status_code == 200
    assert "versions" in mlops_res.json()
    assert "drift_monitoring" in mlops_res.json()


def test_mlops_drift_transitions_above_threshold(tmp_path: Path):
    import json
    from swiggy_trace.mlops import load_verified_feedback_rows

    audit_dir = tmp_path / "drift_audits"
    audit_dir.mkdir(parents=True)
    fb_file = audit_dir / "feedback_log.jsonl"

    # Write 16 verified PASSED/FAILED rows with large churn shift + 2 SKIPPED rows that must be ignored
    lines = []
    for i in range(16):
        lines.append(
            json.dumps(
                {
                    "run_id": f"run-{i}",
                    "repo_id": "synthetic-swiggy-demo",
                    "test_nodeid": f"tests/test_pricing.py::test_{i}",
                    "predicted_score": 0.75,
                    "risk_tier": "HIGH",
                    "actual_status": "FAILED" if i < 2 else "PASSED",
                    "actual_fail": 1 if i < 2 else 0,
                    "features": {
                        "change_lines_added": 250,
                        "change_symbols_count": 8,
                        "min_dep_distance": 1,
                        "num_paths_to_changed_symbols": 3,
                        "affected_symbol_overlap_ratio": 0.8,
                    },
                }
            )
        )
    lines.append(json.dumps({"run_id": "skip-1", "actual_status": "SKIPPED", "risk_tier": "LOW", "actual_fail": 0}))
    fb_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    verified = load_verified_feedback_rows(audit_dir)
    assert len(verified) == 16
    ov = get_mlops_overview(artifacts_dir=ML_ARTIFACTS_DIR, audit_dir=audit_dir)
    assert ov["prediction_vs_actual"]["total_verified_outcomes"] == 16
    assert ov["drift_monitoring"]["status"] in ("STABLE", "DRIFT_DETECTED")
    assert ov["drift_monitoring"]["live_observations"] == 16
