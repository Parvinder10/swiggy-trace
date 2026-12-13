"""Leakage-safe ML experiments, baselines, ablations, and Phase 8 Decision Gate on real OSS data."""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from swiggy_trace.config import ML_ARTIFACTS_DIR
from swiggy_trace.features import (
    FEATURE_COLUMNS,
    assert_no_feature_leakage,
    compute_changed_file_baseline,
    compute_deterministic_dependency_score,
    compute_historical_baseline,
    compute_hybrid_score,
)
from swiggy_trace.models import FeatureVector
from swiggy_trace.real_repo_registry import REAL_DATASET_DIR


@dataclass
class RealRow:
    repo_id: str
    commit_index: int
    commit_sha: str
    committed_at: str
    commit_subject: str
    test_nodeid: str
    features: FeatureVector
    feature_values: List[float]
    label_fail: int


def load_real_rows(jsonl_path: Path = REAL_DATASET_DIR / "real_benchmark.jsonl") -> List[RealRow]:
    """Load strictly real_oss records from real_benchmark.jsonl."""
    if not jsonl_path.exists():
        raise FileNotFoundError(f"Real dataset not found at {jsonl_path}")
    rows: List[RealRow] = []
    for line in jsonl_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if rec.get("dataset_source") != "real_oss":
            raise ValueError(f"Non-real record found in real_benchmark.jsonl: {rec.get('dataset_source')}")
        fv = FeatureVector(**rec["features"])
        rows.append(
            RealRow(
                repo_id=rec["repo_id"],
                commit_index=int(rec["commit_index"]),
                commit_sha=rec["commit_sha"],
                committed_at=rec["committed_at"],
                commit_subject=rec["commit_subject"],
                test_nodeid=rec["test_nodeid"],
                features=fv,
                feature_values=[float(getattr(fv, col)) for col in FEATURE_COLUMNS],
                label_fail=int(rec["label_fail"]),
            )
        )
    return rows


def _ranking_metrics(
    rows: List[RealRow], scores: np.ndarray, ks: Tuple[int, ...] = (3, 5, 10)
) -> Dict[str, float]:
    by_commit: Dict[str, List[Tuple[float, int]]] = {}
    for r, sc in zip(rows, scores):
        key = f"{r.repo_id}:{r.commit_sha}"
        by_commit.setdefault(key, []).append((float(sc), int(r.label_fail)))

    out: Dict[str, float] = {}
    for k in ks:
        precs: List[float] = []
        recs: List[float] = []
        for pairs in by_commit.values():
            pos = sum(lbl for _, lbl in pairs)
            if pos == 0:
                continue
            top_k = sorted(pairs, key=lambda x: x[0], reverse=True)[:k]
            hits = sum(lbl for _, lbl in top_k)
            precs.append(hits / k)
            recs.append(hits / pos)
        out[f"precision_at_{k}"] = round(float(np.mean(precs)), 4) if precs else 0.0
        out[f"recall_at_{k}"] = round(float(np.mean(recs)), 4) if recs else 0.0
    return out


def _eval_block(
    rows: List[RealRow], y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5
) -> Dict[str, Any]:
    y_pred = (y_prob >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    pr_auc = float(average_precision_score(y_true, y_prob)) if len(np.unique(y_true)) > 1 else 0.0
    brier = float(brier_score_loss(y_true, y_prob))
    ranking = _ranking_metrics(rows, y_prob)
    return {
        "total_pairs": int(len(y_true)),
        "total_positives": int(np.sum(y_true)),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "pr_auc": round(pr_auc, 4),
        "brier_score": round(brier, 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "false_negatives": int(fn),
        **ranking,
    }


def _calibration_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 5) -> List[Dict[str, Any]]:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    out: List[Dict[str, Any]] = []
    for i in range(n_bins):
        lo, hi = float(bins[i]), float(bins[i + 1])
        mask = (y_prob >= lo) & (y_prob <= hi if i == n_bins - 1 else y_prob < hi)
        cnt = int(np.sum(mask))
        out.append(
            {
                "bin": f"{lo:.1f}-{hi:.1f}",
                "count": cnt,
                "mean_predicted_prob": round(float(np.mean(y_prob[mask])), 4) if cnt else None,
                "observed_fail_rate": round(float(np.mean(y_true[mask])), 4) if cnt else None,
            }
        )
    return out


def _make_model(name: str):
    if name == "logistic_regression":
        return Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    LogisticRegression(
                        class_weight="balanced",
                        max_iter=1000,
                        random_state=42,
                    ),
                ),
            ]
        )
    if name == "random_forest":
        return RandomForestClassifier(
            n_estimators=150,
            max_depth=6,
            min_samples_leaf=4,
            class_weight="balanced",
            random_state=42,
        )
    if name == "hist_gradient_boosting":
        return HistGradientBoostingClassifier(
            max_iter=80,
            max_depth=4,
            min_samples_leaf=15,
            learning_rate=0.06,
            random_state=42,
        )
    raise ValueError(f"Unknown model name: {name}")


def _evaluate_suite_on_oof(
    rows: List[RealRow],
    X: np.ndarray,
    y: np.ndarray,
    splits: List[Tuple[np.ndarray, np.ndarray]],
    groups: np.ndarray,
) -> Tuple[Dict[str, Any], Dict[str, np.ndarray]]:
    """Run all 5 baselines/model families on a given list of (train_idx, test_idx) splits."""
    # Baselines evaluated on union of test indices
    test_mask = np.zeros(len(rows), dtype=bool)
    for _, te_idx in splits:
        test_mask[te_idx] = True

    eval_rows = [r for r, m in zip(rows, test_mask) if m]
    y_eval = y[test_mask]

    file_scores = np.array([compute_changed_file_baseline(r.features) for r in eval_rows])
    det_scores = np.array([compute_deterministic_dependency_score(r.features) for r in eval_rows])
    hist_scores = np.array([compute_historical_baseline(r.features) for r in eval_rows])

    results: Dict[str, Any] = {
        "baseline_changed_file_only": _eval_block(eval_rows, y_eval, file_scores),
        "baseline_deterministic_dependency": _eval_block(eval_rows, y_eval, det_scores),
        "baseline_historical_behavior": _eval_block(eval_rows, y_eval, hist_scores),
    }

    oof_store: Dict[str, np.ndarray] = {}
    for model_name in ("logistic_regression", "random_forest", "hist_gradient_boosting"):
        oof = np.full(len(rows), np.nan, dtype=float)
        for tr_idx, va_idx in splits:
            assert set(groups[tr_idx]).isdisjoint(set(groups[va_idx])), "Group leakage detected!"
            if len(np.unique(y[tr_idx])) < 2:
                oof[va_idx] = float(np.mean(y[tr_idx]))
                continue
            clf = _make_model(model_name)
            clf.fit(X[tr_idx], y[tr_idx])
            oof[va_idx] = clf.predict_proba(X[va_idx])[:, 1]
        probs_eval = oof[test_mask]
        oof_store[model_name] = probs_eval
        results[f"ml_{model_name}"] = _eval_block(eval_rows, y_eval, probs_eval)

    # Hybrid graph-based ranking combining deterministic graph + RF probability
    rf_probs = oof_store["random_forest"]
    hybrid_scores = np.array(
        [
            compute_hybrid_score(float(mp), float(dp), r.features)
            for mp, dp, r in zip(rf_probs, det_scores, eval_rows)
        ]
    )
    results["hybrid_graph_ranking"] = _eval_block(eval_rows, y_eval, hybrid_scores)
    oof_store["hybrid_graph_ranking"] = hybrid_scores
    return results, oof_store


def run_real_experiments(
    dataset_path: Path = REAL_DATASET_DIR / "real_benchmark.jsonl",
    provenance_path: Path = REAL_DATASET_DIR / "dataset_provenance.json",
    artifacts_dir: Path = ML_ARTIFACTS_DIR,
) -> Dict[str, Any]:
    """Run temporal, leave-one-repo-out, and GroupKFold experiments strictly on real OSS data."""
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    assert_no_feature_leakage(FEATURE_COLUMNS)
    rows = load_real_rows(dataset_path)
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))

    X = np.array([r.feature_values for r in rows], dtype=float)
    y = np.array([r.label_fail for r in rows], dtype=int)
    commit_groups = np.array([f"{r.repo_id}:{r.commit_sha}" for r in rows])
    repo_groups = np.array([r.repo_id for r in rows])

    # Split 1: Temporal Holdout within each repository (earliest 65% commits train, latest 35% test)
    repo_max_idx: Dict[str, int] = {}
    for r in rows:
        repo_max_idx[r.repo_id] = max(repo_max_idx.get(r.repo_id, 0), r.commit_index)
    train_idx_temp: List[int] = []
    test_idx_temp: List[int] = []
    for i, r in enumerate(rows):
        cutoff = int((repo_max_idx[r.repo_id] + 1) * 0.65)
        if r.commit_index < cutoff:
            train_idx_temp.append(i)
        else:
            test_idx_temp.append(i)
    temporal_splits = [(np.array(train_idx_temp), np.array(test_idx_temp))]
    temporal_results, temporal_oofs = _evaluate_suite_on_oof(rows, X, y, temporal_splits, commit_groups)

    # Verify strict temporal ordering per repo
    for rid in sorted(repo_max_idx.keys()):
        tr_dates = [rows[i].committed_at for i in train_idx_temp if rows[i].repo_id == rid]
        te_dates = [rows[i].committed_at for i in test_idx_temp if rows[i].repo_id == rid]
        if tr_dates and te_dates:
            assert max(tr_dates) <= min(te_dates), f"Temporal inversion in {rid}"

    # Split 2: Cross-Repository Leave-One-Repo-Out (train on 2 real repos, test on unseen 3rd repo)
    unique_repos = sorted(set(repo_groups.tolist()))
    loro_splits: List[Tuple[np.ndarray, np.ndarray]] = []
    for held_out_repo in unique_repos:
        tr = np.where(repo_groups != held_out_repo)[0]
        te = np.where(repo_groups == held_out_repo)[0]
        loro_splits.append((tr, te))
    loro_results, loro_oofs = _evaluate_suite_on_oof(rows, X, y, loro_splits, commit_groups)

    # Split 3: 5-Fold GroupKFold by commit_sha across all 77 real commits
    gkf = GroupKFold(n_splits=5)
    gkf_splits = list(gkf.split(X, y, commit_groups))
    gkf_results, gkf_oofs = _evaluate_suite_on_oof(rows, X, y, gkf_splits, commit_groups)

    # Ablation Experiments on GroupKFold (Random Forest)
    ablation_configs = {
        "all_features": list(range(len(FEATURE_COLUMNS))),
        "without_dependency_graph": [
            i
            for i, col in enumerate(FEATURE_COLUMNS)
            if col
            not in {
                "min_dep_distance",
                "num_paths_to_changed_symbols",
                "direct_symbol_hit",
                "affected_symbol_overlap_ratio",
            }
        ],
        "without_historical_behavior": [
            i
            for i, col in enumerate(FEATURE_COLUMNS)
            if col
            not in {
                "test_historical_fail_rate",
                "test_recent_fail_streak",
                "test_avg_duration_ms",
            }
        ],
        "diff_size_only": [
            i
            for i, col in enumerate(FEATURE_COLUMNS)
            if col
            in {
                "change_lines_added",
                "change_lines_deleted",
                "change_files_count",
                "change_symbols_count",
            }
        ],
    }
    ablation_results: Dict[str, Any] = {}
    for abl_name, cols in ablation_configs.items():
        oof = np.zeros(len(rows), dtype=float)
        X_sub = X[:, cols]
        for tr_idx, va_idx in gkf_splits:
            clf = _make_model("random_forest")
            clf.fit(X_sub[tr_idx], y[tr_idx])
            oof[va_idx] = clf.predict_proba(X_sub[va_idx])[:, 1]
        ablation_results[abl_name] = _eval_block(rows, y, oof)

    # Calibration & Error Analysis on Leave-One-Repo-Out RF
    loro_rf_probs = loro_oofs["random_forest"]
    calibration_loro = _calibration_bins(y, loro_rf_probs, n_bins=5)

    false_negatives: List[Dict[str, Any]] = []
    false_positives: List[Dict[str, Any]] = []
    for r, yt, yp in zip(rows, y, loro_rf_probs):
        if yt == 1 and yp < 0.5:
            false_negatives.append(
                {
                    "repo_id": r.repo_id,
                    "commit_sha": r.commit_sha[:8],
                    "subject": r.commit_subject,
                    "test_nodeid": r.test_nodeid,
                    "predicted_prob": round(float(yp), 4),
                    "min_dep_distance": r.features.min_dep_distance,
                    "is_same_service": r.features.is_same_service,
                }
            )
        elif yt == 0 and yp >= 0.5:
            false_positives.append(
                {
                    "repo_id": r.repo_id,
                    "commit_sha": r.commit_sha[:8],
                    "subject": r.commit_subject,
                    "test_nodeid": r.test_nodeid,
                    "predicted_prob": round(float(yp), 4),
                    "min_dep_distance": r.features.min_dep_distance,
                }
            )

    false_negatives = sorted(false_negatives, key=lambda x: x["predicted_prob"])[:8]
    false_positives = sorted(false_positives, key=lambda x: x["predicted_prob"], reverse=True)[:8]

    # Fit final models on all real OSS pairs (saved separately from synthetic models!)
    real_models = {}
    for m_name in ("logistic_regression", "random_forest", "hist_gradient_boosting"):
        clf = _make_model(m_name)
        clf.fit(X, y)
        real_models[m_name] = clf

    rf_importances = sorted(
        [
            {"feature": col, "importance": round(float(imp), 4)}
            for col, imp in zip(FEATURE_COLUMNS, real_models["random_forest"].feature_importances_)
        ],
        key=lambda x: x["importance"],
        reverse=True,
    )

    # Phase 8 Decision Gate
    total_pos = int(np.sum(y))
    loro_det_prauc = loro_results["baseline_deterministic_dependency"]["pr_auc"]
    loro_rf_prauc = loro_results["ml_random_forest"]["pr_auc"]
    loro_lr_prauc = loro_results["ml_logistic_regression"]["pr_auc"]
    loro_rf_r5 = loro_results["ml_random_forest"]["recall_at_5"]
    best_ml_loro_prauc = max(loro_rf_prauc, loro_lr_prauc)

    sufficient_pos_samples = total_pos >= 30
    ml_beats_det_cross_repo = best_ml_loro_prauc > loro_det_prauc and loro_rf_r5 >= 0.45

    if sufficient_pos_samples and ml_beats_det_cross_repo:
        ml_status = "VALIDATED_REAL_DATA"
        primary_core = "hybrid_graph_ranking"
        gate_rationale = (
            f"Confirmed {total_pos} real change-attributed failures across {len(unique_repos)} repositories; "
            f"ML models exceed deterministic baseline on leave-one-repo-out PR-AUC "
            f"({best_ml_loro_prauc:.4f} vs {loro_det_prauc:.4f})."
        )
    else:
        ml_status = "EXPERIMENTAL_RETAIN_DETERMINISTIC_CORE"
        primary_core = "deterministic_dependency"
        reasons = []
        if not sufficient_pos_samples:
            reasons.append(
                f"Only {total_pos} confirmed change-attributed failures were observed across {len(rows)} real pairs "
                "(target threshold >= 30+ independent failure events for reliable supervised calibration)."
            )
        if not ml_beats_det_cross_repo:
            reasons.append(
                f"Cross-repo Leave-One-Repo-Out ML PR-AUC ({best_ml_loro_prauc:.4f}) did not robustly exceed "
                f"deterministic dependency ranking ({loro_det_prauc:.4f}) or Recall@5 ({loro_rf_r5:.4f})."
            )
        gate_rationale = " ".join(reasons) + (
            " Therefore, deterministic AST dependency analysis remains the reliable core, and supervised ML "
            "scores are explicitly labeled EXPERIMENTAL."
        )

    report: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_source": "real_oss",
        "mixed_with_synthetic": False,
        "dataset_summary": provenance["dataset_statistics"],
        "repositories": [
            {
                "repo_id": rr["repo_id"],
                "display_name": rr["display_name"],
                "license": rr["license"],
                "processed_commits": rr["processed_commits"],
                "label_counts": rr["label_counts"],
            }
            for rr in provenance["repositories"]
        ],
        "leakage_checks": {
            "pre_execution_features_only": True,
            "temporal_ordering_verified": True,
            "group_disjoint_commits_verified": True,
            "cross_repo_disjoint_verified": True,
            "zero_synthetic_contamination": True,
        },
        "decision_gate": {
            "ml_validation_status": ml_status,
            "primary_recommended_core": primary_core,
            "sufficient_real_positive_samples": sufficient_pos_samples,
            "ml_beats_deterministic_cross_repo": ml_beats_det_cross_repo,
            "rationale": gate_rationale,
            "additional_data_required": [
                "Larger corpus of failure-inducing historical commits (>=100 confirmed failures across >=10 diverse repositories).",
                "Dynamic test-coverage mappings (e.g. pytest-cov per-test lines) to resolve dynamic hooks/callbacks/decorators missed by static AST.",
                "CI build logs containing historical test flakiness rates and runtime environment metadata.",
            ],
        },
        "temporal_holdout_metrics": temporal_results,
        "leave_one_repo_out_metrics": loro_results,
        "group_kfold_cv_metrics": gkf_results,
        "ablation_experiments_gkf": ablation_results,
        "feature_importances_rf": rf_importances,
        "calibration_bins_loro_rf": calibration_loro,
        "error_analysis_loro_rf": {
            "sample_false_negatives": false_negatives,
            "sample_false_positives": false_positives,
        },
    }

    joblib.dump(
        {
            "models": real_models,
            "feature_columns": FEATURE_COLUMNS,
            "dataset_source": "real_oss",
            "ml_validation_status": ml_status,
        },
        artifacts_dir / "real_trained_models.joblib",
    )
    (artifacts_dir / "real_evaluation_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    rep = run_real_experiments()
    print("=== DECISION GATE ===")
    print(json.dumps(rep["decision_gate"], indent=2))
    print("=== LEAVE-ONE-REPO-OUT ===")
    print(json.dumps(rep["leave_one_repo_out_metrics"], indent=2))
    print("=== GROUP KFOLD CV ===")
    print(json.dumps(rep["group_kfold_cv_metrics"], indent=2))
    print("=== ABLATIONS (GKF) ===")
    print(json.dumps(rep["ablation_experiments_gkf"], indent=2))
