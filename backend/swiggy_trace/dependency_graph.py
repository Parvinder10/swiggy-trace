"""Traceable AST-backed dependency graph and impact-path resolver."""

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from swiggy_trace.ast_analyzer import ParsedRepoAST
from swiggy_trace.models import DependencyGraphPayload, GraphEdge, GraphNode, SymbolInfo


@dataclass
class TraceGraph:
    nodes: Dict[str, GraphNode]
    edges: List[GraphEdge]
    # Forward usage: caller -> set of callees
    usage_adj: Dict[str, Set[str]]
    # Reverse impact: target -> set of callers/dependents
    impact_adj: Dict[str, Set[str]]
    edge_lookup: Dict[Tuple[str, str], GraphEdge]


def _resolve_callee_symbol(
    callee_name: str,
    caller_file: str,
    caller_module: str,
    parsed_ast: ParsedRepoAST,
) -> Optional[str]:
    """Resolve an AST call/reference name to a concrete SymbolInfo ID using imports and local scope."""
    # 1. Check same-module functions, constants, or methods
    same_mod_prefix = f"{caller_module}."
    for sym_id, sym in parsed_ast.symbols.items():
        if sym_id.startswith(same_mod_prefix):
            short = sym_id[len(same_mod_prefix) :]
            if short == callee_name or short.endswith(f".{callee_name}"):
                return sym_id

    # 2. Check explicit imports in caller_file
    for imp in parsed_ast.file_imports.get(caller_file, []):
        if imp.local_name == callee_name and imp.target_symbol:
            candidate = f"{imp.target_module}.{imp.target_symbol}"
            if candidate in parsed_ast.symbols:
                return candidate
        if imp.local_name == callee_name and imp.target_module in parsed_ast.symbols:
            return imp.target_module

    # 3. Check methods on imported classes in caller_file (e.g. gateway.authorize_and_capture)
    imported_modules = {imp.target_module for imp in parsed_ast.file_imports.get(caller_file, [])}
    candidates = [
        sym_id
        for sym_id, sym in parsed_ast.symbols.items()
        if any(sym_id.startswith(f"{mod}.") for mod in imported_modules)
        and (sym.name == callee_name or sym.name.endswith(f".{callee_name}"))
    ]
    if len(candidates) == 1:
        return candidates[0]
    return None


def build_dependency_graph(
    parsed_ast: ParsedRepoAST,
    changed_symbol_ids: Set[str],
    changed_files: Set[str],
) -> TraceGraph:
    """Build a traceable symbol & test dependency graph from AST symbols, imports, and call sites."""
    nodes: Dict[str, GraphNode] = {}
    edges: List[GraphEdge] = []
    usage_adj: Dict[str, Set[str]] = defaultdict(set)
    impact_adj: Dict[str, Set[str]] = defaultdict(set)
    edge_lookup: Dict[Tuple[str, str], GraphEdge] = {}

    for sym_id, sym in parsed_ast.symbols.items():
        if sym.kind == "module":
            continue
        node_type = "test" if sym.is_test else "symbol"
        is_changed = sym_id in changed_symbol_ids or sym.file_path in changed_files
        nodes[sym_id] = GraphNode(
            id=sym_id,
            label=sym.name,
            node_type=node_type,
            service=sym.service,
            file_path=sym.file_path,
            start_line=sym.start_line,
            end_line=sym.end_line,
            changed=is_changed,
        )

    def _add_edge(edge: GraphEdge) -> None:
        key = (edge.source, edge.target)
        if key not in edge_lookup:
            edge_lookup[key] = edge
            edges.append(edge)
            usage_adj[edge.source].add(edge.target)
            impact_adj[edge.target].add(edge.source)

    # Add CALLS / TESTS / CROSS_SERVICE edges from AST call sites
    for cs in parsed_ast.call_sites:
        caller_sym = parsed_ast.symbols.get(cs.caller_symbol_id)
        if not caller_sym or caller_sym.kind == "module":
            continue
        caller_mod = cs.caller_symbol_id.rsplit(".", 1)[0]
        if caller_sym.kind == "method":
            # ClassName.method -> strip class and method
            caller_mod = ".".join(cs.caller_symbol_id.split(".")[:-2])
        target_id = _resolve_callee_symbol(cs.callee_name, cs.file_path, caller_mod, parsed_ast)
        if not target_id or target_id == cs.caller_symbol_id or target_id not in nodes:
            continue

        target_sym = parsed_ast.symbols[target_id]
        if caller_sym.is_test:
            etype = "TESTS"
        elif caller_sym.service != target_sym.service:
            etype = "CROSS_SERVICE"
        else:
            etype = "CALLS"

        _add_edge(
            GraphEdge(
                source=cs.caller_symbol_id,
                target=target_id,
                edge_type=etype,
                file_path=cs.file_path,
                line_number=cs.line_number,
                evidence=f"{caller_sym.name} references {target_sym.name} at {cs.file_path}:L{cs.line_number}",
            )
        )

    # Link test functions to imported module symbols when test calls a class constructor or helper
    for sym_id, sym in parsed_ast.symbols.items():
        if not sym.is_test:
            continue
        for imp in parsed_ast.file_imports.get(sym.file_path, []):
            if imp.target_symbol:
                target_id = f"{imp.target_module}.{imp.target_symbol}"
                if target_id in nodes and sym.file_path != nodes[target_id].file_path:
                    # Only connect if the test symbol actually mentions the imported name in its calls
                    if imp.local_name in sym.calls:
                        _add_edge(
                            GraphEdge(
                                source=sym_id,
                                target=target_id,
                                edge_type="TESTS",
                                file_path=sym.file_path,
                                line_number=imp.line_number,
                                evidence=f"{sym.name} imports and invokes {target_id} ({sym.file_path}:L{imp.line_number})",
                            )
                        )

    return TraceGraph(
        nodes=nodes,
        edges=edges,
        usage_adj=usage_adj,
        impact_adj=impact_adj,
        edge_lookup=edge_lookup,
    )


def trace_impact_paths(
    graph: TraceGraph,
    changed_symbol_ids: Set[str],
    target_node_id: str,
    max_paths: int = 3,
) -> Tuple[int, List[List[str]]]:
    """Find shortest impact distance & concrete paths from changed symbols to a target node."""
    if not changed_symbol_ids or target_node_id not in graph.nodes:
        return 99, []
    if target_node_id in changed_symbol_ids:
        return 0, [[target_node_id]]

    # Multi-source BFS along reverse impact edges (changed -> caller -> ... -> test)
    queue: deque[List[str]] = deque()
    for cid in sorted(changed_symbol_ids):
        if cid in graph.nodes:
            queue.append([cid])

    best_depth: Optional[int] = None
    found_paths: List[List[str]] = []
    visited_depth: Dict[str, int] = {cid: 0 for cid in changed_symbol_ids if cid in graph.nodes}

    while queue:
        path = queue.popleft()
        curr = path[-1]
        depth = len(path) - 1
        if best_depth is not None and depth >= best_depth:
            continue

        for dependent in sorted(graph.impact_adj.get(curr, set())):
            new_path = path + [dependent]
            new_depth = depth + 1
            if dependent == target_node_id:
                if best_depth is None:
                    best_depth = new_depth
                if new_depth == best_depth and len(found_paths) < max_paths:
                    found_paths.append(new_path)
                continue
            prev_best = visited_depth.get(dependent)
            if prev_best is None or new_depth <= prev_best:
                visited_depth[dependent] = new_depth
                if new_depth < 8:
                    queue.append(new_path)

    if best_depth is None:
        return 99, []
    return best_depth, found_paths


def precompute_reachability_map(
    graph: TraceGraph, changed_symbol_ids: Set[str], max_depth: int = 8
) -> Dict[str, Dict[str, int]]:
    """Precompute shortest BFS hop distance from each changed symbol to all reachable nodes."""
    reach_map: Dict[str, Dict[str, int]] = {}
    for cid in sorted(changed_symbol_ids):
        if cid not in graph.nodes:
            continue
        dists: Dict[str, int] = {cid: 0}
        queue: deque[str] = deque([cid])
        while queue:
            curr = queue.popleft()
            d = dists[curr]
            if d >= max_depth:
                continue
            for dep in graph.impact_adj.get(curr, set()):
                if dep not in dists:
                    dists[dep] = d + 1
                    queue.append(dep)
        reach_map[cid] = dists
    return reach_map


def compute_graph_structural_metrics(
    graph: TraceGraph,
    changed_symbol_ids: Set[str],
    test_symbol_id: str,
    reachability_map: Optional[Dict[str, Dict[str, int]]] = None,
) -> Dict[str, float | int]:
    """Compute node degree, fan-out, affected subgraph size, and centrality proxy."""
    valid_changed = [cid for cid in changed_symbol_ids if cid in graph.nodes]
    in_degree = sum(len(graph.usage_adj.get(cid, set())) for cid in valid_changed)
    fan_out = sum(len(graph.impact_adj.get(cid, set())) for cid in valid_changed)
    test_usage_degree = len(graph.usage_adj.get(test_symbol_id, set()))

    if reachability_map is None:
        reachability_map = precompute_reachability_map(graph, set(valid_changed))
    affected_nodes: Set[str] = set()
    for cid in valid_changed:
        affected_nodes.update(reachability_map.get(cid, {}).keys())
    subgraph_size = len(affected_nodes)

    total_nodes = max(1, len(graph.nodes))
    # Centrality combines normalized affected subgraph reach and fan-out density
    centrality = round(
        min(1.0, 0.65 * (subgraph_size / total_nodes) + 0.35 * min(1.0, fan_out / 12.0)),
        4,
    )
    return {
        "changed_symbol_in_degree": in_degree,
        "changed_symbol_fan_out": fan_out,
        "test_usage_degree": test_usage_degree,
        "affected_subgraph_size": subgraph_size,
        "centrality_score": centrality,
    }


def serialize_impact_subgraph(
    graph: TraceGraph,
    changed_symbol_ids: Set[str],
    affected_test_scores: Dict[str, float],
    parse_warnings: List[str],
) -> DependencyGraphPayload:
    """Serialize relevant nodes/edges around the changed symbols and impacted tests for UI & API."""
    relevant_ids: Set[str] = set()
    affected_services: Set[str] = set()

    for cid in changed_symbol_ids:
        if cid in graph.nodes:
            relevant_ids.add(cid)
            affected_services.add(graph.nodes[cid].service)

    # Include all impacted dependents reachable from changed symbols + direct callees
    queue = deque([cid for cid in changed_symbol_ids if cid in graph.nodes])
    seen = set(queue)
    while queue:
        curr = queue.popleft()
        for dep in graph.impact_adj.get(curr, set()):
            relevant_ids.add(dep)
            affected_services.add(graph.nodes[dep].service)
            if dep not in seen:
                seen.add(dep)
                queue.append(dep)
        for callee in graph.usage_adj.get(curr, set()):
            relevant_ids.add(callee)

    # Always include all test nodes so disconnected tests are visible in graph inspection if needed
    for nid, node in graph.nodes.items():
        if node.node_type == "test":
            relevant_ids.add(nid)

    out_nodes: List[GraphNode] = []
    for nid in sorted(relevant_ids):
        node = graph.nodes[nid].model_copy()
        if nid in affected_test_scores:
            node.risk_score = round(affected_test_scores[nid], 4)
        out_nodes.append(node)

    out_edges = [
        e for e in graph.edges if e.source in relevant_ids and e.target in relevant_ids
    ]

    return DependencyGraphPayload(
        nodes=out_nodes,
        edges=out_edges,
        changed_node_ids=sorted(cid for cid in changed_symbol_ids if cid in graph.nodes),
        affected_services=sorted(affected_services),
        parse_warnings=parse_warnings,
    )
