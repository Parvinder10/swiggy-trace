"""SHAP-based local feature attribution for SWIGGY TRACE risk predictions."""

from typing import Any, List, Optional, Tuple

import numpy as np
import shap

from swiggy_trace.features import FEATURE_COLUMNS
from swiggy_trace.models import FeatureAttribution


def compute_batch_shap_attributions(
    model: Any,
    X_pred: np.ndarray,
    top_k: int = 5,
) -> Tuple[List[List[FeatureAttribution]], List[Optional[float]], str]:
    """
    Compute per-row SHAP feature attributions using TreeExplainer or LinearExplainer.
    Returns (attributions_per_row, base_values_per_row, method_label).
    """
    n_rows = int(X_pred.shape[0]) if X_pred.ndim == 2 else 0
    if model is None or n_rows == 0:
        return ([[] for _ in range(n_rows)], [None for _ in range(n_rows)], "unavailable")

    shap_matrix: Optional[np.ndarray] = None
    base_val: Optional[float] = None
    method = "unavailable"

    try:
        # Handle sklearn Pipeline(StandardScaler, LogisticRegression)
        if hasattr(model, "named_steps") and "clf" in model.named_steps:
            scaler = model.named_steps.get("scaler")
            clf = model.named_steps["clf"]
            X_scaled = scaler.transform(X_pred) if scaler is not None else X_pred
            explainer = shap.LinearExplainer(clf, X_scaled)
            vals = explainer.shap_values(X_scaled)
            shap_matrix = np.asarray(vals, dtype=float)
            ev = explainer.expected_value
            base_val = float(ev[0] if isinstance(ev, (list, np.ndarray)) else ev)
            method = "shap.LinearExplainer"
        else:
            explainer = shap.TreeExplainer(model)
            vals = explainer.shap_values(X_pred)
            arr = np.asarray(vals, dtype=float)
            if arr.ndim == 3:
                # Binary classifier returning (n_rows, n_features, 2) -> class 1 (failure)
                shap_matrix = arr[:, :, 1]
            elif isinstance(vals, list) and len(vals) == 2:
                shap_matrix = np.asarray(vals[1], dtype=float)
            else:
                shap_matrix = arr
            ev = explainer.expected_value
            if isinstance(ev, (list, np.ndarray)):
                base_val = float(ev[1] if len(ev) > 1 else ev[0])
            else:
                base_val = float(ev)
            method = "shap.TreeExplainer"
    except Exception:
        return ([[] for _ in range(n_rows)], [None for _ in range(n_rows)], "shap_fallback_unavailable")

    out_rows: List[List[FeatureAttribution]] = []
    base_rows: List[Optional[float]] = []
    for row_idx in range(n_rows):
        row_shap = shap_matrix[row_idx]
        row_vals = X_pred[row_idx]
        ranked_indices = sorted(
            range(len(FEATURE_COLUMNS)),
            key=lambda j: abs(float(row_shap[j])),
            reverse=True,
        )[:top_k]
        attrs: List[FeatureAttribution] = []
        for j in ranked_indices:
            sv = round(float(row_shap[j]), 4)
            direction = (
                "increases_risk"
                if sv > 0.0005
                else ("decreases_risk" if sv < -0.0005 else "neutral")
            )
            attrs.append(
                FeatureAttribution(
                    feature=FEATURE_COLUMNS[j],
                    value=round(float(row_vals[j]), 4),
                    shap_value=sv,
                    direction=direction,  # type: ignore[arg-type]
                )
            )
        out_rows.append(attrs)
        base_rows.append(round(base_val, 4) if base_val is not None else None)

    return out_rows, base_rows, method
