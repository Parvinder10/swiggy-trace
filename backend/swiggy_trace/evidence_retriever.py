"""Evidence retrieval from actual repository source and test files."""

from pathlib import Path
from typing import List, Set

from swiggy_trace.ast_analyzer import ParsedRepoAST
from swiggy_trace.dependency_graph import TraceGraph
from swiggy_trace.models import EvidenceSnippet
from swiggy_trace.security import detect_prompt_injection, redact_secrets, validate_repo_relative_path


def read_line_slice(
    repo_root: Path, rel_path: str, start_line: int, end_line: int, max_lines: int = 24
) -> tuple[str, int, int]:
    """Read verbatim lines [start_line, end_line] from a validated repository path."""
    if not validate_repo_relative_path(rel_path, repo_root):
        return "[UNSAFE PATH BLOCKED]", start_line, start_line
    target = repo_root / rel_path
    if not target.exists():
        return f"[FILE NOT FOUND: {rel_path}]", start_line, start_line
    all_lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    s = max(1, start_line)
    e = min(len(all_lines), end_line, s + max_lines - 1)
    numbered = [f"{idx:4d} | {all_lines[idx - 1]}" for idx in range(s, e + 1)]
    return "\n".join(numbered), s, e


def _make_snippet(
    repo_root: Path,
    rel_path: str,
    start_line: int,
    end_line: int,
    role: str,
) -> EvidenceSnippet:
    raw, s, e = read_line_slice(repo_root, rel_path, start_line, end_line)
    masked, secret_findings = redact_secrets(raw)
    inj = detect_prompt_injection(raw)
    return EvidenceSnippet(
        citation=f"{rel_path}:L{s}-L{e}",
        file_path=rel_path,
        start_line=s,
        end_line=e,
        role=role,  # type: ignore[arg-type]
        content=masked,
        redacted=bool(secret_findings),
        injection_flagged=bool(inj),
    )


def retrieve_evidence_for_test(
    repo_root: Path,
    parsed_ast: ParsedRepoAST,
    graph: TraceGraph,
    test_symbol_id: str,
    dependency_paths: List[List[str]],
    changed_symbol_ids: Set[str],
    max_snippets: int = 5,
) -> List[EvidenceSnippet]:
    """Retrieve grounded source, callsite, and test assertion snippets for a candidate test."""
    snippets: List[EvidenceSnippet] = []
    seen_citations: Set[str] = set()

    def _add(snip: EvidenceSnippet) -> None:
        if snip.citation not in seen_citations and len(snippets) < max_snippets:
            seen_citations.add(snip.citation)
            snippets.append(snip)

    # 1. Test function source itself
    test_sym = parsed_ast.symbols.get(test_symbol_id)
    if test_sym:
        _add(
            _make_snippet(
                repo_root,
                test_sym.file_path,
                test_sym.start_line,
                test_sym.end_line,
                "test_assertion",
            )
        )

    # 2. Dependency path edges and changed symbols
    for path in dependency_paths[:2]:
        changed_id = path[0]
        csym = parsed_ast.symbols.get(changed_id)
        if csym:
            _add(
                _make_snippet(
                    repo_root,
                    csym.file_path,
                    csym.start_line,
                    csym.end_line,
                    "constant_or_rule" if csym.kind == "constant" else "diff_target",
                )
            )
        # Edge callsites along path (path[i+1] calls path[i])
        for idx in range(len(path) - 1):
            callee = path[idx]
            caller = path[idx + 1]
            edge = graph.edge_lookup.get((caller, callee))
            if edge:
                _add(
                    _make_snippet(
                        repo_root,
                        edge.file_path,
                        max(1, edge.line_number - 2),
                        edge.line_number + 3,
                        "dependency_callsite",
                    )
                )

    # 3. If test was disconnected, still show primary changed symbol snippet as context
    if not dependency_paths and changed_symbol_ids:
        first_changed = sorted(changed_symbol_ids)[0]
        csym = parsed_ast.symbols.get(first_changed)
        if csym:
            _add(
                _make_snippet(
                    repo_root,
                    csym.file_path,
                    csym.start_line,
                    csym.end_line,
                    "diff_target",
                )
            )

    return snippets
