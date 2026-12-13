"""Test discovery and static test-to-symbol mapping."""

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from swiggy_trace.ast_analyzer import ParsedRepoAST


@dataclass
class DiscoveredTest:
    test_nodeid: str
    symbol_id: str
    test_name: str
    file_path: str
    service: str
    start_line: int
    end_line: int
    is_integration: bool


def discover_tests(parsed_ast: ParsedRepoAST) -> List[DiscoveredTest]:
    """Discover all pytest test functions from parsed AST symbols."""
    tests: List[DiscoveredTest] = []
    for sym_id, sym in sorted(parsed_ast.symbols.items()):
        if not sym.is_test or sym.kind not in ("function", "method"):
            continue
        if sym.kind == "method" and "." in sym.name:
            cls_name, fn_name = sym.name.split(".", 1)
            nodeid = f"{sym.file_path}::{cls_name}::{fn_name}"
        else:
            nodeid = f"{sym.file_path}::{sym.name}"
        is_integration = "integration" in Path(sym.file_path).stem
        tests.append(
            DiscoveredTest(
                test_nodeid=nodeid,
                symbol_id=sym_id,
                test_name=sym.name,
                file_path=sym.file_path,
                service=sym.service,
                start_line=sym.start_line,
                end_line=sym.end_line,
                is_integration=is_integration,
            )
        )
    return tests


def build_test_lookup(tests: List[DiscoveredTest]) -> Dict[str, DiscoveredTest]:
    """Map test nodeid -> DiscoveredTest."""
    return {t.test_nodeid: t for t in tests}
