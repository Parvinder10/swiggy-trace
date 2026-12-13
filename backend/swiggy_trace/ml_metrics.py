"""Shared ML classifiers, calibration bins, and ranking metrics used by synthetic & real pipelines."""

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def make_classifier(name: str, *, real_data: bool = False):
    """Instantiate a reproducible classifier for SWIGGY TRACE experiments."""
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
            n_estimators=150 if real_data else 120,
            max_depth=6,
            min_samples_leaf=4 if real_data else 3,
            class_weight="balanced",
            random_state=42,
        )
    if name == "hist_gradient_boosting":
        return HistGradientBoostingClassifier(
            max_iter=80,
            max_depth=4,
            min_samples_leaf=15 if real_data else 10,
            learning_rate=0.06 if real_data else 0.08,
            class_weight="balanced" if real_data else None,
            random_state=42,
        )
    raise ValueError(f"Unknown model name: {name}")


def compute_calibration_bins(
    y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 5
) -> List[Dict[str, Any]]:
    """Compute empirical reliability diagram bins."""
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


def compute_ranking_metrics_at_k(
    group_keys: Sequence[str],
    labels: Sequence[int],
    scores: np.ndarray,
    ks: Tuple[int, ...] = (3, 5, 10),
) -> Dict[str, float]:
    """Compute mean Precision@K and Recall@K across commit groups that have >=1 positive."""
    by_commit: Dict[str, List[Tuple[float, int]]] = {}
    for key, lbl, sc in zip(group_keys, labels, scores):
        by_commit.setdefault(key, []).append((float(sc), int(lbl)))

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
