"""Integration tests for AST parsing, dependency graph tracing, and evidence retrieval."""

from swiggy_trace.ast_analyzer import map_changes_to_symbols, parse_repository_ast
from swiggy_trace.config import SYNTHETIC_REPO_PATH
from swiggy_trace.dependency_graph import build_dependency_graph, trace_impact_paths
from swiggy_trace.evidence_retriever import retrieve_evidence_for_test
from swiggy_trace.git_diff import parse_unified_diff
from swiggy_trace.scenarios import get_scenario_by_id
from swiggy_trace.test_discovery import discover_tests


def test_ast_and_cross_service_trace_for_surge_threshold():
    parsed_ast = parse_repository_ast(SYNTHETIC_REPO_PATH)
    tests = discover_tests(parsed_ast)
    assert len(tests) == 31

    scenario = get_scenario_by_id("restaurants-surge-threshold", SYNTHETIC_REPO_PATH)
    assert scenario is not None

    file_changes = parse_unified_diff(scenario["raw_diff"], repo_root=SYNTHETIC_REPO_PATH)
    file_changes, changed_sym_ids = map_changes_to_symbols(file_changes, parsed_ast)
    assert "services.restaurants.catalog.SURGE_LOAD_THRESHOLD" in changed_sym_ids
    assert "services.restaurants.catalog.estimate_prep_time_minutes" in changed_sym_ids

    graph = build_dependency_graph(
        parsed_ast, changed_sym_ids, {fc.file_path for fc in file_changes}
    )

    # Check multi-hop cross-service path to pricing & integration checkout tests
    pricing_test = next(t for t in tests if t.test_name == "test_surge_fee_triggered_by_load_or_rain")
    dist_pricing, paths_pricing = trace_impact_paths(graph, changed_sym_ids, pricing_test.symbol_id)
    assert dist_pricing <= 3
    assert len(paths_pricing) >= 1

    checkout_test = next(t for t in tests if t.test_name == "test_full_checkout_surge_eta_and_settlement_fee")
    dist_checkout, paths_checkout = trace_impact_paths(graph, changed_sym_ids, checkout_test.symbol_id)
    assert dist_checkout <= 4
    assert len(paths_checkout) >= 1

    # Disconnected notifications test should stay disconnected (distance 99)
    notif_test = next(t for t in tests if t.test_name == "test_format_rupees")
    dist_notif, paths_notif = trace_impact_paths(graph, changed_sym_ids, notif_test.symbol_id)
    assert dist_notif == 99
    assert paths_notif == []

    # Evidence retrieval returns verbatim line-cited snippets
    evidence = retrieve_evidence_for_test(
        SYNTHETIC_REPO_PATH,
        parsed_ast,
        graph,
        pricing_test.symbol_id,
        paths_pricing,
        changed_sym_ids,
    )
    assert len(evidence) >= 2
    assert any("test_pricing.py:L" in ev.citation for ev in evidence)
    assert any("catalog.py:L" in ev.citation or "calculator.py:L" in ev.citation for ev in evidence)
