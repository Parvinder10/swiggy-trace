"""Lightweight MLOps: dataset/model versioning, experiment tracking, feedback loop, and drift monitoring."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

from swiggy_trace.config import AUDIT_LOG_DIR, ML_ARTIFACTS_DIR
from swiggy_trace.features import FEATURE_COLUMNS
from swiggy_trace.models import AnalysisRun
from swiggy_trace.real_repo_registry import REAL_DATASET_DIR


def _sha256_short(path: Path) -> str | None:
    if not path.exists() or not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def get_version_manifest(
    artifacts_dir: Path = ML_ARTIFACTS_DIR,
    dataset_dir: Path = REAL_DATASET_DIR,
) -> Dict[str, Any]:
    """Return SHA-256 version hashes for datasets, model bundles, and evaluation reports."""
    tracked = {
        "real_benchmark_jsonl": dataset_dir / "real_benchmark.jsonl",
        "real_provenance_json": dataset_dir / "dataset_provenance.json",
        "real_model_bundle": artifacts_dir / "real_trained_models.joblib",
        "real_eval_report": artifacts_dir / "real_evaluation_report.json",
        "synthetic_model_bundle": artifacts_dir / "trained_models.joblib",
        "synthetic_eval_report": artifacts_dir / "evaluation_report.json",
    }
    manifest: Dict[str, Any] = {}
    for name, fp in tracked.items():
        manifest[name] = {
            "exists": fp.exists(),
            "sha256_16": _sha256_short(fp),
            "size_bytes": fp.stat().st_size if fp.exists() else 0,
        }
    return manifest


def record_experiment_run(
    report: Dict[str, Any],
    artifacts_dir: Path = ML_ARTIFACTS_DIR,
) -> None:
    """Append a structured experiment tracking record to experiment_history.jsonl."""
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    log_path = artifacts_dir / "experiment_history.jsonl"
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_source": report.get("dataset_source", "real_oss"),
        "total_pairs": report.get("dataset_summary", {}).get("total_supervised_pairs"),
        "confirmed_failures": report.get("dataset_summary", {}).get("confirmed_change_failures"),
        "decision_gate_status": report.get("decision_gate", {}).get("ml_validation_status"),
        "loro_det_pr_auc": report.get("leave_one_repo_out_metrics", {})
        .get("baseline_deterministic_dependency", {})
        .get("pr_auc"),
        "loro_rf_pr_auc": report.get("leave_one_repo_out_metrics", {})
        .get("ml_random_forest", {})
        .get("pr_auc"),
        "loro_hgb_pr_auc": report.get("leave_one_repo_out_metrics", {})
        .get("ml_hist_gradient_boosting", {})
        .get("pr_auc"),
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def record_execution_feedback(
    run: AnalysisRun,
    audit_dir: Path = AUDIT_LOG_DIR,
) -> int:
    """Record prediction-vs-actual outcomes from a verified sandbox execution."""
    if not run.execution_report or not run.execution_report.executed:
        return 0
    audit_dir.mkdir(parents=True, exist_ok=True)
    fb_path = audit_dir / "feedback_log.jsonl"
    preds_by_id = {p.test_nodeid: p for p in run.predictions}
    written = 0
    with fb_path.open("a", encoding="utf-8") as f:
        for outcome in run.execution_report.outcomes:
            if outcome.status == "SKIPPED":
                continue
            base_id = outcome.test_nodeid.split("[", 1)[0]
            pred = preds_by_id.get(outcome.test_nodeid) or preds_by_id.get(base_id)
            actual_fail = 1 if outcome.status in ("FAILED", "ERROR") else 0
            rec = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "run_id": run.run_id,
                "repo_id": run.repo_id,
                "dataset_source": run.dataset_source,
                "scoring_basis": run.primary_scoring_basis,
                "test_nodeid": outcome.test_nodeid,
                "predicted_score": pred.hybrid_score if pred else outcome.predicted_prob,
                "deterministic_score": pred.deterministic_score if pred else 0.0,
                "ml_failure_prob": pred.ml_failure_prob if pred else 0.0,
                "risk_tier": pred.risk_tier if pred else outcome.risk_tier,
                "recommended_for_run": pred.recommended_for_run if pred else False,
                "actual_status": outcome.status,
                "actual_fail": actual_fail,
                "features": pred.features.model_dump() if pred else None,
            }
            f.write(json.dumps(rec) + "\n")
            written += 1
    return written


def _compute_drift_summary(
    live_rows: List[Dict[str, Any]],
    dataset_path: Path = REAL_DATASET_DIR / "real_benchmark.jsonl",
) -> Dict[str, Any]:
    """Compare live feature distributions against reference real_benchmark.jsonl."""
    feat_rows = [r["features"] for r in live_rows if r.get("features")]
    if len(feat_rows) < 15 or not dataset_path.exists():
        return {
            "status": "INSUFFICIENT_OBSERVATIONS",
            "live_observations": len(feat_rows),
            "min_required": 15,
            "drifted_features": [],
            "note": "Need >= 15 executed prediction-feedback pairs for reliable drift estimation.",
        }

    ref_lines = [
        json.loads(line)["features"]
        for line in dataset_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    drifted: List[Dict[str, Any]] = []
    monitored = [
        "change_lines_added",
        "change_symbols_count",
        "min_dep_distance",
        "num_paths_to_changed_symbols",
        "affected_symbol_overlap_ratio",
    ]
    for col in monitored:
        ref_vals = np.array([float(r[col]) for r in ref_lines], dtype=float)
        live_vals = np.array([float(r[col]) for r in feat_rows], dtype=float)
        ref_mean = float(np.mean(ref_vals))
        ref_std = max(1e-3, float(np.std(ref_vals)))
        live_mean = float(np.mean(live_vals))
        z_shift = abs(live_mean - ref_mean) / ref_std
        if z_shift >= 1.5:
            drifted.append(
                {
                    "feature": col,
                    "ref_mean": round(ref_mean, 3),
                    "live_mean": round(live_mean, 3),
                    "z_shift": round(z_shift, 2),
                }
            )
    return {
        "status": "DRIFT_DETECTED" if drifted else "STABLE",
        "live_observations": len(feat_rows),
        "min_required": 15,
        "drifted_features": drifted,
        "note": (
            f"Detected {len(drifted)} shifted feature(s) (|z| >= 1.5)."
            if drifted
            else "Live feature means remain within 1.5 std of reference distribution."
        ),
    }


def load_verified_feedback_rows(
    audit_dir: Path = AUDIT_LOG_DIR,
) -> List[Dict[str, Any]]:
    """Load strictly verified PASSED/FAILED feedback rows (never SKIPPED/ERROR/unverified)."""
    fb_path = audit_dir / "feedback_log.jsonl"
    if not fb_path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    for line in fb_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("actual_status") in ("PASSED", "FAILED"):
            rows.append(rec)
    return rows


def get_mlops_overview(
    artifacts_dir: Path = ML_ARTIFACTS_DIR,
    audit_dir: Path = AUDIT_LOG_DIR,
    dataset_dir: Path = REAL_DATASET_DIR,
) -> Dict[str, Any]:
    """Return unified MLOps status: artifact versions, experiment runs, prediction-vs-actual, and drift."""
    live_rows = load_verified_feedback_rows(audit_dir=audit_dir)

    tp = sum(1 for r in live_rows if r["risk_tier"] in ("HIGH", "MEDIUM") and r["actual_fail"] == 1)
    fp = sum(1 for r in live_rows if r["risk_tier"] in ("HIGH", "MEDIUM") and r["actual_fail"] == 0)
    fn = sum(1 for r in live_rows if r["risk_tier"] == "LOW" and r["actual_fail"] == 1)
    tn = sum(1 for r in live_rows if r["risk_tier"] == "LOW" and r["actual_fail"] == 0)

    hist_path = artifacts_dir / "experiment_history.jsonl"
    exp_runs: List[Dict[str, Any]] = []
    if hist_path.exists():
        for line in hist_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                exp_runs.append(json.loads(line))

    return {
        "versions": get_version_manifest(artifacts_dir=artifacts_dir, dataset_dir=dataset_dir),
        "experiment_history": exp_runs[-10:],
        "prediction_vs_actual": {
            "total_verified_outcomes": len(live_rows),
            "confusion_matrix": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
            "observed_precision": round(tp / max(1, tp + fp), 4) if (tp + fp) else None,
            "observed_recall": round(tp / max(1, tp + fn), 4) if (tp + fn) else None,
            "recent_mismatches": [
                {
                    "run_id": r["run_id"],
                    "repo_id": r["repo_id"],
                    "test_nodeid": r["test_nodeid"],
                    "risk_tier": r["risk_tier"],
                    "predicted_score": r["predicted_score"],
                    "actual_status": r["actual_status"],
                }
                for r in reversed(live_rows)
                if (r["risk_tier"] in ("HIGH", "MEDIUM") and r["actual_fail"] == 0)
                or (r["risk_tier"] == "LOW" and r["actual_fail"] == 1)
            ][:8],
        },
        "drift_monitoring": _compute_drift_summary(live_rows, dataset_dir / "real_benchmark.jsonl"),
    }
