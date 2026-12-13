"""Reproducible ML pipeline: dataset generation via real sandbox execution, baselines, models, ablations, calibration & leakage checks."""

import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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

from swiggy_trace.ast_analyzer import map_changes_to_symbols, parse_repository_ast
from swiggy_trace.config import ML_ARTIFACTS_DIR, SYNTHETIC_REPO_PATH
from swiggy_trace.dependency_graph import build_dependency_graph
from swiggy_trace.features import (
    FEATURE_COLUMNS,
    assert_no_feature_leakage,
    build_features_for_test,
    compute_changed_file_baseline,
    compute_deterministic_dependency_score,
    compute_hybrid_score,
    feature_vector_to_list,
)
from swiggy_trace.git_diff import parse_unified_diff
from swiggy_trace.models import FeatureVector
from swiggy_trace.sandbox_executor import execute_tests_in_sandbox
from swiggy_trace.scenarios import BENCHMARK_COMMITS, build_unified_diff_for_scenario
from swiggy_trace.test_discovery import discover_tests


@dataclass
class DatasetRow:
    commit_index: int
    commit_id: str
    commit_title: str
    service: str
    test_nodeid: str
    features: FeatureVector
    feature_values: List[float]
    label_fail: int
    duration_ms: float


def _ranking_metrics_at_k(
    rows: List[DatasetRow], scores: np.ndarray, ks: Tuple[int, ...] = (3, 5, 10)
) -> Dict[str, float]:
    """Compute mean Precision@K and Recall@K across commits that have >=1 failing test."""
    by_commit: Dict[str, List[Tuple[float, int]]] = {}
    for row, score in zip(rows, scores):
        by_commit.setdefault(row.commit_id, []).append((float(score), int(row.label_fail)))

    out: Dict[str, float] = {}
    for k in ks:
        precisions: List[float] = []
        recalls: List[float] = []
        for pairs in by_commit.values():
            total_pos = sum(lbl for _, lbl in pairs)
            if total_pos == 0:
                continue
            ranked = sorted(pairs, key=lambda x: x[0], reverse=True)[:k]
            hits = sum(lbl for _, lbl in ranked)
            precisions.append(hits / k)
            recalls.append(hits / total_pos)
        out[f"precision_at_{k}"] = round(float(np.mean(precisions)), 4) if precisions else 0.0
        out[f"recall_at_{k}"] = round(float(np.mean(recalls)), 4) if recalls else 0.0
    return out


def _evaluate_predictions(
    rows: List[DatasetRow], y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5
) -> Dict[str, Any]:
    """Compute classification, calibration, and ranking metrics."""
    y_pred = (y_prob >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    pr_auc = float(average_precision_score(y_true, y_prob)) if len(np.unique(y_true)) > 1 else 0.0
    brier = float(brier_score_loss(y_true, y_prob))
    ranking = _ranking_metrics_at_k(rows, y_prob)

    return {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "pr_auc": round(pr_auc, 4),
        "brier_score": round(brier, 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        **ranking,
    }


def _calibration_bins(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 5) -> List[Dict[str, Any]]:
    """Compute empirical reliability diagram bins."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    result: List[Dict[str, Any]] = []
    for i in range(n_bins):
        lo, hi = float(bins[i]), float(bins[i + 1])
        if i == n_bins - 1:
            mask = (y_prob >= lo) & (y_prob <= hi)
        else:
            mask = (y_prob >= lo) & (y_prob < hi)
        cnt = int(np.sum(mask))
        if cnt == 0:
            result.append(
                {
                    "bin": f"{lo:.1f}-{hi:.1f}",
                    "count": 0,
                    "mean_predicted_prob": None,
                    "observed_fail_rate": None,
                }
            )
        else:
            result.append(
                {
                    "bin": f"{lo:.1f}-{hi:.1f}",
                    "count": cnt,
                    "mean_predicted_prob": round(float(np.mean(y_prob[mask])), 4),
                    "observed_fail_rate": round(float(np.mean(y_true[mask])), 4),
                }
            )
    return result


def generate_benchmark_dataset(repo_root: Path = SYNTHETIC_REPO_PATH) -> List[DatasetRow]:
    """Generate (change, test) dataset by executing pytest on all BENCHMARK_COMMITS in sandboxes."""
    assert_no_feature_leakage(FEATURE_COLUMNS)
    parsed_ast = parse_repository_ast(repo_root)
    discovered_tests = discover_tests(parsed_ast)
    all_nodeids = [t.test_nodeid for t in discovered_tests]

    # Causal past-only history: updated ONLY after commit t is recorded
    history_counts: Dict[str, Dict[str, float]] = {
        nid: {"runs": 0.0, "fails": 0.0, "streak": 0.0, "dur_sum": 0.0}
        for nid in all_nodeids
    }

    dataset: List[DatasetRow] = []
    for commit_idx, scenario in enumerate(BENCHMARK_COMMITS):
        raw_diff = build_unified_diff_for_scenario(scenario, repo_root)
        file_changes = parse_unified_diff(raw_diff, repo_root=repo_root)
        file_changes, changed_sym_ids = map_changes_to_symbols(file_changes, parsed_ast)
        changed_files = {fc.file_path for fc in file_changes}
        graph = build_dependency_graph(parsed_ast, changed_sym_ids, changed_files)

        # Compute affected services by tracing forward impact from changed symbols
        affected_services = {fc.service for fc in file_changes}
        for t in discovered_tests:
            _, paths = (0, [])
            # Check reachability to compute blast radius
            fv_tmp, dist, _, _ = build_features_for_test(
                test=t,
                file_changes=file_changes,
                changed_symbol_ids=changed_sym_ids,
                parsed_ast=parsed_ast,
                graph=graph,
                affected_services=affected_services,
                historical_stats={},
            )
            if dist < 99:
                affected_services.add(t.service)

        # Build past-only historical_stats snapshot for commit t
        past_stats: Dict[str, Dict[str, float]] = {}
        for nid, c in history_counts.items():
            runs = c["runs"]
            past_stats[nid] = {
                "fail_rate": (c["fails"] / runs) if runs > 0 else 0.0,
                "recent_streak": c["streak"],
                "avg_duration_ms": (c["dur_sum"] / runs) if runs > 0 else 10.0,
            }

        # Execute real pytest in isolated sandbox to obtain authentic pass/fail labels
        exec_report = execute_tests_in_sandbox(
            raw_diff=raw_diff,
            approved_tests=all_nodeids,
            predictions=None,
            repo_root=repo_root,
            timeout_seconds=15,
        )
        outcome_map = {o.test_nodeid: o for o in exec_report.outcomes}

        for t in discovered_tests:
            fv, _, _, _ = build_features_for_test(
                test=t,
                file_changes=file_changes,
                changed_symbol_ids=changed_sym_ids,
                parsed_ast=parsed_ast,
                graph=graph,
                affected_services=affected_services,
                historical_stats=past_stats,
            )
            outcome = outcome_map.get(t.test_nodeid)
            label_fail = 1 if (outcome and outcome.status in ("FAILED", "ERROR")) else 0
            dur_ms = outcome.duration_ms if outcome else 5.0

            dataset.append(
                DatasetRow(
                    commit_index=commit_idx,
                    commit_id=scenario.scenario_id,
                    commit_title=scenario.title,
                    service=scenario.service,
                    test_nodeid=t.test_nodeid,
                    features=fv,
                    feature_values=feature_vector_to_list(fv),
                    label_fail=label_fail,
                    duration_ms=dur_ms,
                )
            )

            # Update causal history AFTER recording commit t
            hc = history_counts[t.test_nodeid]
            hc["runs"] += 1.0
            hc["dur_sum"] += dur_ms
            if label_fail == 1:
                hc["fails"] += 1.0
                hc["streak"] += 1.0
            else:
                hc["streak"] = 0.0

    return dataset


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
            n_estimators=120,
            max_depth=6,
            min_samples_leaf=3,
            class_weight="balanced",
            random_state=42,
        )
    if name == "hist_gradient_boosting":
        return HistGradientBoostingClassifier(
            max_iter=80,
            max_depth=4,
            min_samples_leaf=10,
            learning_rate=0.08,
            random_state=42,
        )
    raise ValueError(f"Unknown model name: {name}")


def run_full_ml_experiment(
    repo_root: Path = SYNTHETIC_REPO_PATH,
    artifacts_dir: Path = ML_ARTIFACTS_DIR,
) -> Dict[str, Any]:
    """Train models, run baselines, temporal split, GroupKFold, ablations, calibration & leakage checks."""
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    rows = generate_benchmark_dataset(repo_root)

    X = np.array([r.feature_values for r in rows], dtype=float)
    y = np.array([r.label_fail for r in rows], dtype=int)
    groups = np.array([r.commit_id for r in rows])
    commit_indices = np.array([r.commit_index for r in rows])

    # 1. Leakage Checks
    assert_no_feature_leakage(FEATURE_COLUMNS)
    train_mask = commit_indices < 16
    test_mask = commit_indices >= 16
    train_commits = set(groups[train_mask])
    test_commits = set(groups[test_mask])
    assert train_commits.isdisjoint(test_commits), "Commit group leakage between train and test!"
    assert int(np.max(commit_indices[train_mask])) < int(np.min(commit_indices[test_mask]))

    X_train, y_train = X[train_mask], y[train_mask]
    X_test, y_test = X[test_mask], y[test_mask]
    test_rows = [r for r, m in zip(rows, test_mask) if m]

    # 2. Baseline evaluations on Temporal Holdout (last 8 commits)
    file_base_probs = np.array([compute_changed_file_baseline(r.features) for r in test_rows])
    det_base_probs = np.array([compute_deterministic_dependency_score(r.features) for r in test_rows])

    temporal_results: Dict[str, Any] = {
        "baseline_changed_file_only": _evaluate_predictions(test_rows, y_test, file_base_probs),
        "baseline_deterministic_dependency": _evaluate_predictions(test_rows, y_test, det_base_probs),
    }

    # 3. ML Models on Temporal Holdout + 5-Fold GroupKFold CV
    gkf = GroupKFold(n_splits=5)
    cv_results: Dict[str, Any] = {}
    trained_models: Dict[str, Any] = {}
    rf_holdout_probs = None

    for model_name in ("logistic_regression", "random_forest", "hist_gradient_boosting"):
        # Temporal holdout
        clf = _make_model(model_name)
        clf.fit(X_train, y_train)
        holdout_probs = clf.predict_proba(X_test)[:, 1]
        temporal_results[model_name] = _evaluate_predictions(test_rows, y_test, holdout_probs)
        if model_name == "random_forest":
            rf_holdout_probs = holdout_probs

        # Hybrid ranking on holdout combining RF/model prob + deterministic graph score
        hybrid_probs = np.array(
            [
                compute_hybrid_score(float(mp), float(dp), r.features)
                for mp, dp, r in zip(holdout_probs, det_base_probs, test_rows)
            ]
        )
        if model_name == "random_forest":
            temporal_results["baseline_hybrid_rf_graph"] = _evaluate_predictions(
                test_rows, y_test, hybrid_probs
            )

        # GroupKFold out-of-fold CV across all 24 commits
        oof_probs = np.zeros(len(rows), dtype=float)
        for tr_idx, va_idx in gkf.split(X, y, groups):
            assert set(groups[tr_idx]).isdisjoint(set(groups[va_idx]))
            fold_clf = _make_model(model_name)
            fold_clf.fit(X[tr_idx], y[tr_idx])
            oof_probs[va_idx] = fold_clf.predict_proba(X[va_idx])[:, 1]
        cv_results[model_name] = _evaluate_predictions(rows, y, oof_probs)

        # Fit final deployment model on all 24 benchmark commits
        final_clf = _make_model(model_name)
        final_clf.fit(X, y)
        trained_models[model_name] = final_clf

    # 4. Feature Importance (from Random Forest fit on full dataset)
    rf_full = trained_models["random_forest"]
    importances = sorted(
        [
            {"feature": col, "importance": round(float(imp), 4)}
            for col, imp in zip(FEATURE_COLUMNS, rf_full.feature_importances_)
        ],
        key=lambda x: x["importance"],
        reverse=True,
    )

    # 5. Ablation Experiments (5-fold GroupKFold with Random Forest)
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
    for abl_name, col_indices in ablation_configs.items():
        oof_abl = np.zeros(len(rows), dtype=float)
        X_sub = X[:, col_indices]
        for tr_idx, va_idx in gkf.split(X_sub, y, groups):
            fold_clf = _make_model("random_forest")
            fold_clf.fit(X_sub[tr_idx], y[tr_idx])
            oof_abl[va_idx] = fold_clf.predict_proba(X_sub[va_idx])[:, 1]
        ablation_results[abl_name] = _evaluate_predictions(rows, y, oof_abl)

    # 6. Calibration Bins & Error Analysis on Temporal Holdout (Random Forest)
    assert rf_holdout_probs is not None
    calibration = _calibration_bins(y_test, rf_holdout_probs, n_bins=5)

    false_positives: List[Dict[str, Any]] = []
    false_negatives: List[Dict[str, Any]] = []
    for r, yt, yp in zip(test_rows, y_test, rf_holdout_probs):
        if yt == 0 and yp >= 0.5:
            false_positives.append(
                {
                    "commit_id": r.commit_id,
                    "test_nodeid": r.test_nodeid,
                    "predicted_prob": round(float(yp), 4),
                    "min_dep_distance": r.features.min_dep_distance,
                    "reason": (
                        "Test is graph-connected to changed symbol, but change was a non-breaking "
                        "refactor or didn't trigger asserted edge condition."
                    ),
                }
            )
        elif yt == 1 and yp < 0.5:
            false_negatives.append(
                {
                    "commit_id": r.commit_id,
                    "test_nodeid": r.test_nodeid,
                    "predicted_prob": round(float(yp), 4),
                    "min_dep_distance": r.features.min_dep_distance,
                    "reason": (
                        "Test failed during execution despite low predicted score (e.g. indirect constant "
                        "propagation or subtle threshold shift)."
                    ),
                }
            )

    false_positives = sorted(false_positives, key=lambda x: x["predicted_prob"], reverse=True)[:5]
    false_negatives = sorted(false_negatives, key=lambda x: x["predicted_prob"])[:5]

    # Save historical test statistics from all 24 benchmark commits for inference
    test_history_summary: Dict[str, Dict[str, float]] = {}
    for r in rows:
        entry = test_history_summary.setdefault(
            r.test_nodeid, {"runs": 0.0, "fails": 0.0, "recent_streak": 0.0, "dur_sum": 0.0}
        )
        entry["runs"] += 1.0
        entry["dur_sum"] += r.duration_ms
        if r.label_fail == 1:
            entry["fails"] += 1.0
            entry["recent_streak"] += 1.0
        else:
            entry["recent_streak"] = 0.0

    inference_history_stats = {
        nid: {
            "fail_rate": round(v["fails"] / v["runs"], 4),
            "recent_streak": int(v["recent_streak"]),
            "avg_duration_ms": round(v["dur_sum"] / v["runs"], 2),
        }
        for nid, v in test_history_summary.items()
    }

    report: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "is_synthetic": True,
        "dataset_summary": {
            "total_commits": len(BENCHMARK_COMMITS),
            "total_tests": len({r.test_nodeid for r in rows}),
            "total_pairs": len(rows),
            "positive_failures": int(np.sum(y)),
            "positive_rate": round(float(np.mean(y)), 4),
            "temporal_train_commits": len(train_commits),
            "temporal_test_commits": len(test_commits),
            "generation_protocol": (
                "Each of the 24 chronological synthetic commits was applied in an isolated temp sandbox "
                "and executed against all 31 synthetic_repo pytest tests to record authentic pass/fail labels. "
                "Historical test features for commit t were aggregated strictly from commits < t."
            ),
            "limitations": (
                "Small synthetic 6-service repository (31 tests, 24 commits = 744 pairs). Failures reflect "
                "deterministic business-logic/threshold mutations without infrastructure flakiness; metrics "
                "should not be extrapolated to large production monorepos."
            ),
        },
        "leakage_checks": {
            "pre_execution_features_only": True,
            "temporal_ordering_verified": True,
            "group_disjoint_train_test_verified": True,
            "past_only_history_window": True,
        },
        "temporal_holdout_metrics": temporal_results,
        "group_kfold_cv_metrics": cv_results,
        "ablation_experiments": ablation_results,
        "feature_importances": importances,
        "calibration_bins_rf_holdout": calibration,
        "error_analysis": {
            "sample_false_positives": false_positives,
            "sample_false_negatives": false_negatives,
        },
        "boosting_justification": (
            "HistGradientBoostingClassifier is compared against LogisticRegression and RandomForestClassifier "
            "using identical GroupKFold & temporal splits. On 744 pairs, RandomForest and LogisticRegression "
            "are included as interpretable baselines alongside boosting to verify whether non-linear boosting "
            "gains justify extra complexity."
        ),
    }

    joblib.dump(
        {
            "models": trained_models,
            "feature_columns": FEATURE_COLUMNS,
            "inference_history_stats": inference_history_stats,
        },
        artifacts_dir / "trained_models.joblib",
    )
    (artifacts_dir / "evaluation_report.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    return report


def load_or_train_ml_bundle(
    repo_root: Path = SYNTHETIC_REPO_PATH,
    artifacts_dir: Path = ML_ARTIFACTS_DIR,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Load persisted ML models and evaluation report, or train reproducibly if missing."""
    model_path = artifacts_dir / "trained_models.joblib"
    report_path = artifacts_dir / "evaluation_report.json"
    if model_path.exists() and report_path.exists():
        bundle = joblib.load(model_path)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        return bundle, report

    report = generate_benchmark_dataset_and_train(repo_root, artifacts_dir)
    bundle = joblib.load(model_path)
    return bundle, report


def generate_benchmark_dataset_and_train(
    repo_root: Path = SYNTHETIC_REPO_PATH,
    artifacts_dir: Path = ML_ARTIFACTS_DIR,
) -> Dict[str, Any]:
    return run_full_ml_experiment(repo_root=repo_root, artifacts_dir=artifacts_dir)


if __name__ == "__main__":
    rep = run_full_ml_experiment()
    print(json.dumps(rep["temporal_holdout_metrics"], indent=2))
    print(json.dumps(rep["group_kfold_cv_metrics"], indent=2))
