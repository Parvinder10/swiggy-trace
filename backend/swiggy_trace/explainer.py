"""Evidence-grounded explanation layer (deterministic & strictly bounded)."""

from typing import List, Optional

from swiggy_trace.models import EvidenceSnippet, FeatureVector, TestRiskPrediction


def build_grounded_explanation(
    test_nodeid: str,
    service: str,
    ml_prob: float,
    det_score: float,
    hybrid_score: float,
    min_dep_distance: int,
    dependency_paths: List[List[str]],
    fv: FeatureVector,
    evidence: List[EvidenceSnippet],
) -> tuple[str, List[str], Optional[str]]:
    """
    Generate an evidence-grounded explanation strictly from retrieved AST, graph, and diff facts.
    Never invents dependencies or overrides deterministic evidence.
    """
    reasons: List[str] = []
    citations = [e.citation for e in evidence]
    citation_str = ", ".join(citations[:3]) if citations else "no direct source citations available"

    if fv.diff_is_comment_or_docstring_only:
        reasons.append(
            "Diff touches only comments or docstrings; deterministic execution risk is minimal."
        )

    if min_dep_distance < 99 and dependency_paths:
        chain = " -> ".join(sym.split(".")[-1] for sym in dependency_paths[0])
        reasons.append(
            f"Traceable AST dependency path (distance {min_dep_distance}): {chain}."
        )
    elif fv.is_same_service:
        reasons.append(
            f"Test belongs to the modified '{service}' service, though no direct AST call path was resolved."
        )
    else:
        reasons.append(
            "No static AST import or call path links the changed symbols to this test (disconnected)."
        )

    if fv.diff_touches_constants:
        reasons.append(
            "Change modifies a module-level constant or threshold, which often alters downstream assertions."
        )
    if fv.diff_touches_signature_or_return:
        reasons.append(
            "Change alters a function/class signature or return statement."
        )
    if fv.test_historical_fail_rate > 0.0:
        reasons.append(
            f"Prior benchmark runs show {fv.test_historical_fail_rate * 100:.1f}% historical failure rate for this test."
        )
    if any(e.injection_flagged for e in evidence):
        reasons.append(
            "Security note: retrieved snippet contains prompt-injection-like text and was quarantined as untrusted source."
        )

    uncertainty_note: Optional[str] = None
    if min_dep_distance >= 99 and fv.is_same_service == 0:
        uncertainty_note = (
            "Disconnected in static AST graph. Dynamic dispatch, runtime config, or reflection is not statically visible."
        )
    elif not evidence:
        uncertainty_note = "Missing verbatim snippet evidence; verify source file manually before skipping."
    elif abs(ml_prob - det_score) >= 0.40:
        uncertainty_note = (
            f"Model divergence: ML probability ({ml_prob:.2f}) differs from deterministic graph score ({det_score:.2f})."
        )

    if min_dep_distance < 99:
        summary = (
            f"Hybrid risk {hybrid_score:.2f} (ML {ml_prob:.2f} | Graph {det_score:.2f}): "
            f"impacted at AST hop distance {min_dep_distance} with evidence [{citation_str}]."
        )
    else:
        summary = (
            f"Hybrid risk {hybrid_score:.2f} (ML {ml_prob:.2f} | Graph {det_score:.2f}): "
            f"no static AST path from changed symbols; context [{citation_str}]."
        )

    return summary, reasons, uncertainty_note
