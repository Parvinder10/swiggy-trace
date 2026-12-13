"""Pre-execution feature engineering for (change, test) risk prediction."""

from typing import Dict, List, Set, Tuple

from swiggy_trace.ast_analyzer import ParsedRepoAST
from swiggy_trace.dependency_graph import (
    TraceGraph,
    precompute_reachability_map,
    trace_impact_paths,
)
from swiggy_trace.models import FeatureVector, FileChange
from swiggy_trace.test_discovery import DiscoveredTest

FEATURE_COLUMNS: List[str] = [
    "change_lines_added",
    "change_lines_deleted",
    "change_files_count",
    "change_symbols_count",
    "cross_service_blast_radius",
    "is_same_service",
    "direct_file_hit",
    "direct_symbol_hit",
    "min_dep_distance",
    "num_paths_to_changed_symbols",
    "affected_symbol_overlap_ratio",
    "test_historical_fail_rate",
    "test_recent_fail_streak",
    "test_avg_duration_ms",
    "test_is_integration",
    "is_pricing_or_payment_critical",
    "diff_touches_signature_or_return",
    "diff_touches_constants",
    "diff_is_comment_or_docstring_only",
]

FORBIDDEN_POST_EXEC_TOKENS = (
    "exit_code",
    "actual_fail",
    "stdout",
    "stderr",
    "outcome",
    "future_",
    "post_exec",
)


def assert_no_feature_leakage(feature_names: List[str]) -> bool:
    """Verify all feature names are strictly pre-execution signals."""
    for name in feature_names:
        lower = name.lower()
        if any(tok in lower for tok in FORBIDDEN_POST_EXEC_TOKENS):
            raise ValueError(f"Potential target/post-execution leakage detected in feature: {name}")
    return True


def feature_vector_to_list(fv: FeatureVector) -> List[float]:
    """Convert FeatureVector to ordered numeric list matching FEATURE_COLUMNS."""
    return [float(getattr(fv, col)) for col in FEATURE_COLUMNS]


def build_features_for_test(
    test: DiscoveredTest,
    file_changes: List[FileChange],
    changed_symbol_ids: Set[str],
    parsed_ast: ParsedRepoAST,
    graph: TraceGraph,
    affected_services: Set[str],
    historical_stats: Dict[str, Dict[str, float]],
    reachability_map: Dict[str, Dict[str, int]] | None = None,
    include_paths: bool = True,
) -> Tuple[FeatureVector, int, List[List[str]], List[str]]:
    """Compute pre-execution features for a single (change, test) pair."""
    total_added = sum(fc.lines_added for fc in file_changes)
    total_deleted = sum(fc.lines_deleted for fc in file_changes)
    changed_files = {fc.file_path for fc in file_changes}
    changed_services = {fc.service for fc in file_changes}

    if reachability_map is None:
        reachability_map = precompute_reachability_map(graph, changed_symbol_ids)

    direct_changed_syms: List[str] = []
    min_dist = 99
    for cid in sorted(changed_symbol_ids):
        d = reachability_map.get(cid, {}).get(test.symbol_id, 99)
        if d < 99:
            direct_changed_syms.append(cid)
            if d < min_dist:
                min_dist = d

    if include_paths and min_dist < 99:
        _, dep_paths = trace_impact_paths(graph, changed_symbol_ids, test.symbol_id)
    else:
        dep_paths = []
    direct_symbol_hit = int(min_dist <= 2)
    direct_file_hit = int(test.file_path in changed_files or any(
        (test.symbol_id, cs) in graph.edge_lookup for cs in changed_symbol_ids
    ))
    is_same_service = int(test.service in changed_services)

    overlap_ratio = (
        round(len(direct_changed_syms) / max(1, len(changed_symbol_ids)), 4)
        if changed_symbol_ids
        else 0.0
    )

    stats = historical_stats.get(test.test_nodeid, {})
    hist_fail_rate = float(stats.get("fail_rate", 0.05))
    hist_streak = int(stats.get("recent_streak", 0))
    avg_dur = float(stats.get("avg_duration_ms", 12.0))

    touches_sig_or_ret = int(any(fc.diff_touches_signature_or_return for fc in file_changes))
    touches_const = int(any(fc.diff_touches_constants for fc in file_changes))
    comment_only = int(
        bool(file_changes) and all(fc.diff_is_comment_or_docstring_only for fc in file_changes)
    )
    critical_service = int(
        bool(changed_services & {"pricing", "payments", "orders"})
        or test.service in {"pricing", "payments", "orders", "integration"}
    )

    fv = FeatureVector(
        change_lines_added=total_added,
        change_lines_deleted=total_deleted,
        change_files_count=len(file_changes),
        change_symbols_count=len(changed_symbol_ids),
        cross_service_blast_radius=len(affected_services),
        is_same_service=is_same_service,
        direct_file_hit=direct_file_hit,
        direct_symbol_hit=direct_symbol_hit,
        min_dep_distance=min_dist,
        num_paths_to_changed_symbols=len(dep_paths),
        affected_symbol_overlap_ratio=overlap_ratio,
        test_historical_fail_rate=round(hist_fail_rate, 4),
        test_recent_fail_streak=hist_streak,
        test_avg_duration_ms=round(avg_dur, 2),
        test_is_integration=int(test.is_integration),
        is_pricing_or_payment_critical=critical_service,
        diff_touches_signature_or_return=touches_sig_or_ret,
        diff_touches_constants=touches_const,
        diff_is_comment_or_docstring_only=comment_only,
    )
    return fv, min_dist, dep_paths, direct_changed_syms


def compute_changed_file_baseline(fv: FeatureVector) -> float:
    """Baseline 1: Naive file/service match only."""
    if fv.direct_file_hit:
        return 0.85
    if fv.is_same_service:
        return 0.65
    return 0.05


def compute_historical_baseline(fv: FeatureVector) -> float:
    """Baseline 3: Past-only historical test failure rate & streak."""
    base = min(0.95, fv.test_historical_fail_rate * 2.5 + 0.15 * min(3, fv.test_recent_fail_streak))
    return round(max(0.01, base), 4)


def compute_deterministic_dependency_score(fv: FeatureVector) -> float:
    """Baseline 2: Pure deterministic AST graph distance + change signal score."""
    if fv.diff_is_comment_or_docstring_only:
        return 0.03
    if fv.min_dep_distance >= 99:
        return 0.04 if not fv.is_same_service else 0.18

    # Closer distance yields higher impact score
    dist_component = max(0.15, 0.72 - 0.14 * max(0, fv.min_dep_distance - 1))
    bonus = 0.0
    if fv.diff_touches_constants:
        bonus += 0.10
    if fv.diff_touches_signature_or_return:
        bonus += 0.10
    if fv.affected_symbol_overlap_ratio >= 0.5:
        bonus += 0.08
    if fv.test_is_integration and fv.min_dep_distance <= 4:
        bonus += 0.06
    return round(min(0.98, dist_component + bonus), 4)


def compute_hybrid_score(ml_prob: float, det_score: float, fv: FeatureVector) -> float:
    """Baseline 3 / Hybrid: Weighted combination of ML probability, graph determinism, and history."""
    if fv.min_dep_distance >= 99 and fv.is_same_service == 0:
        # Guardrail: disconnected tests outside changed service stay low unless strong ML evidence
        return round(min(0.35, 0.5 * ml_prob + 0.5 * det_score), 4)
    blended = 0.60 * ml_prob + 0.30 * det_score + 0.10 * min(1.0, fv.test_historical_fail_rate * 2.0)
    return round(min(0.99, max(0.01, blended)), 4)
