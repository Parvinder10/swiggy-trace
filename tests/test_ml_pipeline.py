"""Tests for ML leakage checks, persisted artifacts, and ablation sanity."""

import pytest

from swiggy_trace.config import ML_ARTIFACTS_DIR, SYNTHETIC_REPO_PATH
from swiggy_trace.features import FEATURE_COLUMNS, assert_no_feature_leakage
from swiggy_trace.ml_pipeline import load_or_train_ml_bundle


def test_feature_leakage_guard_catches_post_execution_fields():
    assert assert_no_feature_leakage(FEATURE_COLUMNS) is True
    with pytest.raises(ValueError, match="leakage"):
        assert_no_feature_leakage([*FEATURE_COLUMNS, "actual_fail_exit_code"])


def test_ml_bundle_and_evaluation_report_integrity():
    bundle, report = load_or_train_ml_bundle(SYNTHETIC_REPO_PATH, ML_ARTIFACTS_DIR)
    assert set(bundle["models"].keys()) == {
        "logistic_regression",
        "random_forest",
        "hist_gradient_boosting",
    }
    assert report["is_synthetic"] is True
    assert all(report["leakage_checks"].values())
    assert report["dataset_summary"]["total_pairs"] == 24 * 31

    cv_rf = report["group_kfold_cv_metrics"]["random_forest"]
    abl_no_graph = report["ablation_experiments"]["without_dependency_graph"]
    abl_diff_only = report["ablation_experiments"]["diff_size_only"]

    # Graph features must meaningfully outperform diff-size-only and no-graph ablation
    assert cv_rf["pr_auc"] > abl_no_graph["pr_auc"]
    assert cv_rf["pr_auc"] > abl_diff_only["pr_auc"]
    assert len(report["calibration_bins_rf_holdout"]) == 5
